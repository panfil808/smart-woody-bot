import logging

from asgiref.sync import sync_to_async
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from apps.graph.llm import get_llm
from apps.graph.state import GraphState

logger = logging.getLogger(__name__)

IRRELEVANT_RESPONSE = (
    "Извините, я не могу помочь с этим запросом. "
    "Я обрабатываю только обращения, связанные с транспортными услугами. "
    "Если у вас есть вопрос по доставке или грузу — опишите его, и я помогу."
)

SYSTEM_PROMPT = """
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


@sync_to_async
def _load_active_topics() -> list[dict]:
    from apps.appeals.models import AppealTopic

    return list(
        AppealTopic.objects.filter(is_active=True).values(
            "id", "name", "description", "required_entities"
        )
    )


async def classification_node(state: GraphState) -> GraphState:
    topics = await _load_active_topics()

    if not topics:
        logger.warning("Нет активных тем в AppealTopic — все запросы будут отклонены")
        return {
            **state,
            "topic_id": None,
            "classification_confidence": None,
            "status": "rejected",
            "response": IRRELEVANT_RESPONSE,
        }

    topics_block = "\n".join(
        f"- id={t['id']}, название: {t['name']}, описание: {t['description']}"
        for t in topics
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT.format(topics=topics_block)),
        HumanMessage(content=state["user_message"]),
    ]

    llm = get_llm().with_structured_output(ClassificationResult)
    try:
        result: ClassificationResult = await llm.ainvoke(messages)
        topic_id = result.topic_id
    except Exception as exc:
        logger.error("Ошибка классификации: %s", exc, exc_info=True)
        return {
            **state,
            "topic_id": None,
            "classification_confidence": None,
            "status": "rejected",
            "response": IRRELEVANT_RESPONSE,
        }

    if topic_id is None:
        return {
            **state,
            "topic_id": None,
            "status": "rejected",
            "response": IRRELEVANT_RESPONSE,
        }

    topic = next((t for t in topics if t["id"] == topic_id), None)
    if topic is None:
        logger.error("LLM вернула несуществующий topic_id=%s", topic_id)
        return {
            **state,
            "topic_id": None,
            "status": "rejected",
            "response": IRRELEVANT_RESPONSE,
        }

    logger.info(
        "Классификация завершена: telegram_id=%s topic_id=%s",
        state["telegram_id"],
        topic_id,
    )

    return {
        **state,
        "topic_id": topic_id,
        "first_message": state["user_message"],
        "collected_data": {},
        "status": "collecting",
        "response": "",
    }
