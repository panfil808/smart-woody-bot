import logging

from django.conf import settings
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from apps.appeals.repositories import AppealTopicRepository
from apps.graph.embeddings import get_embeddings
from apps.graph.llm import get_llm
from apps.graph.state import GraphState

logger = logging.getLogger(__name__)

IRRELEVANT_RESPONSE = (
    "Извините, я не могу помочь с этим запросом. "
    "Я обрабатываю только обращения, связанные с транспортными услугами. "
    "Если у вас есть вопрос по доставке или грузу — опишите его, и я помогу."
)

# Промпт для LLM-классификации (fallback)
LLM_SYSTEM_PROMPT = """
Ты — классификатор обращений в транспортную службу.
Твоя задача: определить, к какой теме относится сообщение пользователя.

Доступные темы:
{topics}

Правила:
1. Если сообщение относится к одной из тем — верни topic_id равный id темы.
2. Если сообщение НЕ относится ни к одной теме (спам, случайное сообщение, вопрос не по теме) — верни
topic_id равный None.
"""


class ClassificationResult(BaseModel):
    topic_id: int | None = Field(
        description="ID подходящей темы из списка, либо None если сообщение нерелевантно",
        title="ID темы обращения",
    )


def _make_rejected(state: GraphState) -> GraphState:
    return {
        **state,
        "topic_id": None,
        "classification_confidence": None,
        "classification_method": "llm",
        "status": "rejected",
        "response": IRRELEVANT_RESPONSE,
    }


async def classification_node(state: GraphState) -> GraphState:
    """
    Гибридный классификатор обращений.

    Алгоритм:
    1. Вычисляет embedding сообщения пользователя.
    2. Ищет ближайшую тему по косинусному сходству (pgvector).
       Если similarity >= EMBEDDING_SIMILARITY_THRESHOLD — классифицирует без LLM.
    3. Если embedding не дал уверенного результата (низкий score, нет векторов у тем,
       или embedding-сервис недоступен) — fallback на LLM с structured output.

    Метод классификации ('embedding' или 'llm') и confidence сохраняются
    в GraphState и далее в Appeal.classification_method / classification_confidence.
    """
    topics = await AppealTopicRepository.get_active_topics()

    if not topics:
        logger.warning("Нет активных тем в AppealTopic — все запросы будут отклонены")
        return _make_rejected(state)

    threshold = settings.EMBEDDING_SIMILARITY_THRESHOLD

    # --- Шаг 1: попытка embedding-классификации ---
    topic = None
    classification_method = "llm"
    classification_confidence = None

    try:
        embeddings_client = get_embeddings()
        query_vector = await embeddings_client.aembed_query(state["user_message"])
        closest = await AppealTopicRepository.find_closest_by_embedding(
            query_vector, threshold
        )
        if closest is not None:
            topic = closest
            classification_method = "embedding"
            classification_confidence = closest["similarity"]
            logger.info(
                "Embedding-классификация: telegram_id=%s topic_id=%s similarity=%.3f",
                state["telegram_id"],
                topic["id"],
                classification_confidence,
            )
    except Exception as exc:
        logger.warning(
            "Embedding-классификация недоступна (%s), переключаюсь на LLM", exc
        )

    # --- Шаг 2: LLM-fallback ---
    if topic is None:
        topics_block = "\n".join(
            f"- id={t['id']}, название: {t['name']}, описание: {t['description']}"
            for t in topics
        )
        messages = [
            SystemMessage(content=LLM_SYSTEM_PROMPT.format(topics=topics_block)),
            HumanMessage(content=state["user_message"]),
        ]
        llm = get_llm().with_structured_output(ClassificationResult)
        try:
            result: ClassificationResult = await llm.ainvoke(messages)
            topic_id = result.topic_id
        except Exception as exc:
            logger.error("Ошибка LLM-классификации: %s", exc, exc_info=True)
            return _make_rejected(state)

        if topic_id is None:
            logger.warning("LLM решила, что обращение не подходит ни к одной теме")
            return _make_rejected(state)

        matched = next((t for t in topics if t["id"] == topic_id), None)
        if matched is None:
            logger.error("LLM вернула несуществующий topic_id=%s", topic_id)
            return _make_rejected(state)

        topic = matched
        classification_method = "llm"
        # LLM не возвращает числовой confidence — оставляем None

        logger.info(
            "LLM-классификация: telegram_id=%s topic_id=%s",
            state["telegram_id"],
            topic["id"],
        )

    return {
        **state,
        "topic_id": topic["id"],
        "first_message": state["user_message"],
        "collected_data": {},
        "classification_confidence": classification_confidence,
        "classification_method": classification_method,
        "status": "collecting",
        "response": "",
    }
