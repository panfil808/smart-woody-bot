"""
Management command: generate_topic_embeddings

Генерирует (или обновляет) векторные представления для всех активных AppealTopic.
Вектор строится из поля `description` темы — того же текста, что используется
в промпте LLM-классификатора.

Использование:
    python manage.py generate_topic_embeddings
    python manage.py generate_topic_embeddings --force   # перегенерировать все, даже с existing
    python manage.py generate_topic_embeddings --topic-id 3  # только одна тема

Когда запускать:
    - После создания новой темы обращения
    - После изменения поля `description` у существующей темы
    - После смены EMBEDDING_PROVIDER / LM_STUDIO_EMBEDDING_MODEL
"""

import asyncio

from django.core.management.base import BaseCommand, CommandError

from apps.appeals.models import AppealTopic
from apps.appeals.repositories import AppealTopicRepository
from apps.graph.embeddings import get_embeddings


class Command(BaseCommand):
    help = "Генерирует embedding для описаний тем обращений и сохраняет в БД"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            default=False,
            help="Перегенерировать embeddings даже для тем, у которых они уже есть",
        )
        parser.add_argument(
            "--topic-id",
            type=int,
            default=None,
            help="Обработать только тему с указанным ID",
        )

    def handle(self, *args, **options):
        asyncio.run(self._handle_async(**options))

    async def _handle_async(self, **options):
        force = options["force"]
        topic_id = options["topic_id"]

        qs = AppealTopic.objects.filter(is_active=True)
        if topic_id is not None:
            qs = qs.filter(pk=topic_id)
        if not force:
            qs = qs.filter(embedding__isnull=True)

        topics = [t async for t in qs.values("id", "name", "description")]

        if not topics:
            self.stdout.write(
                self.style.WARNING(
                    "Нет тем для обработки. "
                    "Используйте --force чтобы перегенерировать существующие embeddings."
                )
            )
            return

        self.stdout.write(f"Найдено тем для обработки: {len(topics)}")

        try:
            embeddings_client = get_embeddings()
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        # Получаем embeddings батчем (эффективнее одного запроса на тему)
        descriptions = [t["description"] for t in topics]
        self.stdout.write("Запрашиваю embeddings...")

        try:
            vectors = await embeddings_client.aembed_documents(descriptions)
        except Exception as exc:
            raise CommandError(f"Ошибка получения embeddings: {exc}") from exc

        if len(vectors) != len(topics):
            raise CommandError(
                f"Получено {len(vectors)} векторов для {len(topics)} тем — неожиданный ответ модели"
            )

        for topic, vector in zip(topics, vectors, strict=True):
            await AppealTopicRepository.update_embedding(topic["id"], vector)
            self.stdout.write(
                self.style.SUCCESS(
                    f"  ✓ [{topic['id']}] {topic['name']} — dim={len(vector)}"
                )
            )

        self.stdout.write(self.style.SUCCESS(f"\nГотово: обновлено {len(topics)} тем."))
