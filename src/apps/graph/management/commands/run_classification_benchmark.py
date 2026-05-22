"""
Management command: run_classification_benchmark

Сравнивает три стратегии LLM-промптов для классификации обращений:
  - zero_shot     — только описание тем, без примеров
  - few_shot      — с демонстрационными примерами
  - chain_of_thought — с пошаговым рассуждением (CoT)

Дополнительно запускает embedding-классификацию через pgvector для сравнения.

Формат датасета (JSON):
[
  {"text": "Где мой груз?", "expected_topic_id": 2},
  {"text": "Хочу вернуть товар", "expected_topic_id": 1},
  {"text": "Привет как дела", "expected_topic_id": null}
]

Использование:
    python manage.py run_classification_benchmark --dataset path/to/dataset.json
    python manage.py run_classification_benchmark --dataset dataset.json --output results.json
    python manage.py run_classification_benchmark --dataset dataset.json --strategies zero_shot few_shot
    python manage.py run_classification_benchmark --dataset dataset.json --no-embedding
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from apps.appeals.repositories import AppealTopicRepository
from apps.graph.benchmark.prompts import STRATEGIES
from apps.graph.embeddings import get_embeddings
from apps.graph.llm import get_llm

logger = logging.getLogger(__name__)


class ClassificationResult(BaseModel):
    topic_id: int | None = Field(
        description="ID темы из списка, либо None если сообщение нерелевантно"
    )


class Command(BaseCommand):
    help = "Бенчмарк стратегий LLM-классификации: zero-shot, few-shot, chain-of-thought, embedding"

    @staticmethod
    def _resolve_llm_model_name() -> str:
        provider = settings.LLM_PROVIDER
        match provider:
            case "qwen":
                return settings.LM_STUDIO_QWEN_MODEL
            case "gemma":
                return settings.LM_STUDIO_GEMMA_MODEL
            case "yandex":
                return settings.YANDEX_MODEL
            case _:
                return "unknown"

    @staticmethod
    def _resolve_embedding_model_name() -> str:
        provider = settings.EMBEDDING_PROVIDER
        match provider:
            case "lm_studio":
                return settings.LM_STUDIO_EMBEDDING_MODEL
            case "yandex":
                return settings.YANDEX_EMBEDDING_MODEL
            case _:
                return "unknown"

    @staticmethod
    def _slugify(value: str) -> str:
        cleaned = [ch if ch.isalnum() else "_" for ch in value.lower()]
        slug = "".join(cleaned).strip("_")
        while "__" in slug:
            slug = slug.replace("__", "_")
        return slug or "unknown"

    def _build_default_output_path(
        self, dataset_path: Path, strategies: list[str]
    ) -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        llm_provider = self._slugify(settings.LLM_PROVIDER or "unknown")
        llm_model = self._slugify(self._resolve_llm_model_name())
        strategies_part = self._slugify("-".join(strategies))
        dataset_part = self._slugify(dataset_path.stem)

        filename = f"benchmark_{timestamp}_{llm_provider}_{llm_model}_{strategies_part}_{dataset_part}.json"
        return Path("benchmark_results") / filename

    def add_arguments(self, parser):
        parser.add_argument(
            "--dataset",
            required=True,
            type=str,
            help="Путь к JSON-файлу с датасетом",
        )
        parser.add_argument(
            "--output",
            type=str,
            default=None,
            help="Путь для сохранения подробных результатов в JSON (опционально)",
        )
        parser.add_argument(
            "--strategies",
            nargs="+",
            choices=list(STRATEGIES.keys()),
            default=list(STRATEGIES.keys()),
            help="Стратегии для тестирования (по умолчанию — все три)",
        )
        parser.add_argument(
            "--no-embedding",
            action="store_true",
            default=False,
            help="Не запускать embedding-классификацию",
        )
        parser.add_argument(
            "--threshold",
            type=float,
            default=None,
            help="Порог косинусного сходства для embedding (по умолчанию из settings)",
        )

    def handle(self, *args, **options):
        asyncio.run(self._handle_async(**options))

    async def _handle_async(self, **options):
        # --- Загрузка датасета ---
        dataset_path = Path(options["dataset"])
        if not dataset_path.exists():
            raise CommandError(f"Файл датасета не найден: {dataset_path}")

        with open(dataset_path, encoding="utf-8") as f:
            dataset = json.load(f)

        if not isinstance(dataset, list) or not dataset:
            raise CommandError("Датасет должен быть непустым JSON-массивом")

        self.stdout.write(f"Датасет: {len(dataset)} примеров из {dataset_path}\n")

        # --- Загрузка тем из БД ---
        topics = await AppealTopicRepository.get_active_topics()
        if not topics:
            raise CommandError("Нет активных тем в AppealTopic")

        topics_block = "\n".join(
            f"- id={t['id']}, название: {t['name']}, описание: {t['description']}"
            for t in topics
        )
        valid_topic_ids = {t["id"] for t in topics}

        selected_strategies = options["strategies"]

        output_path = (
            Path(options["output"])
            if options["output"]
            else self._build_default_output_path(dataset_path, selected_strategies)
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        all_results: dict[str, dict] = {}

        threshold_value = options["threshold"]
        threshold = (
            threshold_value
            if threshold_value is not None
            else settings.EMBEDDING_SIMILARITY_THRESHOLD
        )

        run_meta = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "dataset_path": str(dataset_path),
            "dataset_size": len(dataset),
            "strategies": selected_strategies,
            "llm_provider": settings.LLM_PROVIDER,
            "llm_model": self._resolve_llm_model_name(),
            "embedding_enabled": not options["no_embedding"],
            "embedding_provider": settings.EMBEDDING_PROVIDER,
            "embedding_model": self._resolve_embedding_model_name(),
            "embedding_threshold": threshold,
        }

        # --- LLM-стратегии ---
        llm = get_llm().with_structured_output(ClassificationResult)

        for strategy_name in selected_strategies:
            self.stdout.write(f"Запускаю стратегию: {strategy_name}...")
            prompt_template = STRATEGIES[strategy_name]
            system_prompt = prompt_template.format(topics=topics_block)

            results = []
            correct = 0
            total_latency_ms = 0.0

            for item in dataset:
                text = item["text"]
                expected = item.get("expected_topic_id")

                messages = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=text),
                ]

                t0 = time.perf_counter()
                try:
                    result: ClassificationResult = await llm.ainvoke(messages)
                    predicted = result.topic_id
                    # Валидируем: если модель вернула несуществующий ID — считаем None
                    if predicted not in valid_topic_ids:
                        predicted = None
                except Exception as exc:
                    logger.warning("Ошибка LLM для примера '%s': %s", text[:50], exc)
                    predicted = None
                latency_ms = (time.perf_counter() - t0) * 1000
                total_latency_ms += latency_ms

                is_correct = predicted == expected
                if is_correct:
                    correct += 1

                results.append(
                    {
                        "text": text,
                        "expected": expected,
                        "predicted": predicted,
                        "correct": is_correct,
                        "latency_ms": round(latency_ms, 1),
                    }
                )

            n = len(dataset)
            accuracy = correct / n if n > 0 else 0.0
            avg_latency = total_latency_ms / n if n > 0 else 0.0

            all_results[strategy_name] = {
                "accuracy": accuracy,
                "correct": correct,
                "total": n,
                "avg_latency_ms": round(avg_latency, 1),
                "details": results,
            }

            self.stdout.write(
                f"  accuracy={accuracy:.1%}  avg_latency={avg_latency:.0f}ms\n"
            )

        # --- Embedding-классификация ---
        if not options["no_embedding"]:
            self.stdout.write("Запускаю стратегию: embedding...")

            try:
                embeddings_client = get_embeddings()
            except ValueError as exc:
                self.stdout.write(self.style.WARNING(f"  Пропуск embedding: {exc}\n"))
            else:
                results = []
                correct = 0
                total_latency_ms = 0.0

                for item in dataset:
                    text = item["text"]
                    expected = item.get("expected_topic_id")

                    t0 = time.perf_counter()
                    try:
                        query_vector = await embeddings_client.aembed_query(text)
                        closest = await AppealTopicRepository.find_closest_by_embedding(
                            query_vector, threshold
                        )
                        predicted = closest["id"] if closest else None
                        confidence = closest["similarity"] if closest else None
                    except Exception as exc:
                        logger.warning(
                            "Ошибка embedding для примера '%s': %s", text[:50], exc
                        )
                        predicted = None
                        confidence = None
                    latency_ms = (time.perf_counter() - t0) * 1000
                    total_latency_ms += latency_ms

                    is_correct = predicted == expected
                    if is_correct:
                        correct += 1

                    results.append(
                        {
                            "text": text,
                            "expected": expected,
                            "predicted": predicted,
                            "confidence": round(confidence, 4) if confidence else None,
                            "correct": is_correct,
                            "latency_ms": round(latency_ms, 1),
                        }
                    )

                n = len(dataset)
                accuracy = correct / n if n > 0 else 0.0
                avg_latency = total_latency_ms / n if n > 0 else 0.0

                all_results["embedding"] = {
                    "accuracy": accuracy,
                    "correct": correct,
                    "total": n,
                    "avg_latency_ms": round(avg_latency, 1),
                    "threshold": threshold,
                    "details": results,
                }

                self.stdout.write(
                    f"  accuracy={accuracy:.1%}  avg_latency={avg_latency:.0f}ms  threshold={threshold}\n"
                )

        # --- Сводная таблица ---
        self.stdout.write("\n" + "=" * 60)
        self.stdout.write(
            f"{'Стратегия':<22} {'Accuracy':>10} {'Correct':>10} {'Avg ms':>10}"
        )
        self.stdout.write("-" * 60)
        for name, res in all_results.items():
            self.stdout.write(
                f"{name:<22} {res['accuracy']:>9.1%} {res['correct']:>4}/{res['total']:<5} {res['avg_latency_ms']:>9.0f}"
            )
        self.stdout.write("=" * 60 + "\n")

        # --- Confusion-style breakdown по темам ---
        self.stdout.write("Разбивка по темам (expected → predicted):")
        topic_map = {t["id"]: t["name"] for t in topics}
        topic_map[None] = "None (нерелевантно)"

        for name, res in all_results.items():
            errors = [r for r in res["details"] if not r["correct"]]
            if not errors:
                self.stdout.write(f"  [{name}] Все примеры классифицированы верно.")
                continue
            self.stdout.write(f"  [{name}] Ошибки ({len(errors)}):")
            for e in errors:
                exp_name = topic_map.get(e["expected"], str(e["expected"]))
                pred_name = topic_map.get(e["predicted"], str(e["predicted"]))
                self.stdout.write(f"    \"{e['text'][:60]}\"")
                self.stdout.write(f"      ожидалось: {exp_name}")
                self.stdout.write(f"      получено:  {pred_name}")

        # --- Сохранение результатов ---
        payload = {
            "meta": run_meta,
            "results": all_results,
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

        self.stdout.write(self.style.SUCCESS(f"\nРезультаты сохранены в {output_path}"))
