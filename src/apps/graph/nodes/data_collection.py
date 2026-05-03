import logging

from asgiref.sync import sync_to_async
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from apps.graph.llm import get_llm
from apps.graph.state import GraphState

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
Извлеки данные из сообщений клиента.

Тема: {topic_name}
Поля для сбора:
{fields}

Уже собрано: {collected_data}
Первое сообщение: {first_message}
Последнее сообщение: {user_message}

Правила:
- Извлекай значение даже если оно выражено косвенно или неформально.
- Бери значение из текста дословно, не переформулируй.
- Поле заполнено если есть любое упоминание, которое можно отнести к нему.
- Если какое-то поле не удалось извлечь — задай вопрос только об одном самом важном из них.
"""


class CollectionResult(BaseModel):
    collected: dict = Field(description="Извлечённые данные из сообщений клиента")
    question: str | None = Field(
        default=None,
        description="Вопрос пользователю если какое-то поле не удалось извлечь из сообщений",
    )


@sync_to_async
def _load_topic(topic_id: int) -> dict:
    from apps.appeals.models import AppealTopic

    return (
        AppealTopic.objects.filter(pk=topic_id)
        .values("name", "required_entities")
        .get()
    )


@sync_to_async
def _create_appeal(
    telegram_id: str,
    topic_id: int,
    collected_data: dict,
) -> int:
    from apps.appeals.models import Appeal
    from apps.bot.models import BotUser

    bot_user = BotUser.objects.get(telegram_id=telegram_id)
    appeal = Appeal.objects.create(
        bot_user=bot_user,
        topic_id=topic_id,
        collected_data=collected_data,
        status=Appeal.Status.COMPLETED,
    )
    logger.info(
        "Создано обращение №%s для telegram_id=%s topic_id=%s",
        appeal.pk,
        telegram_id,
        topic_id,
    )
    return appeal.pk


def _build_confirmation(appeal_id: int, collected_data: dict) -> str:
    lines = [
        f"Ваше обращение #{appeal_id} принято. Мы свяжемся с вами в ближайшее время.\n",
        "Итоговые данные:",
    ]
    for key, value in collected_data.items():
        lines.append(f"  • {key}: {value}")
    return "\n".join(lines)


async def data_collection_node(state: GraphState) -> GraphState:
    """
    Узел сбора данных — выполняется один раз за сообщение пользователя.

    LLM анализирует first_message + user_message, извлекает данные.
    Если все поля собраны — создаёт Appeal и завершает граф.
    Если нет — вызывает interrupt(question): граф останавливается,
    вопрос уходит пользователю. При следующем сообщении воркер передаёт
    Command(resume=text) и узел выполняется
    заново уже с актуальным user_message.
    """
    topic = await _load_topic(state["topic_id"])

    fields_block = "\n".join(
        f'- {f["field"]}: {f["description"]}'
        for f in (topic["required_entities"] or [])
    )

    collected_data = dict(state.get("collected_data") or {})

    messages = [
        SystemMessage(
            content=SYSTEM_PROMPT.format(
                topic_name=topic["name"],
                fields=fields_block,
                first_message=state.get("first_message", state["user_message"]),
                user_message=state["user_message"],
                collected_data=str(collected_data) if collected_data else "{}",
            )
        ),
        HumanMessage(content=state["user_message"]),
    ]

    llm = get_llm().with_structured_output(CollectionResult)
    try:
        result: CollectionResult = await llm.ainvoke(messages)
    except Exception as exc:
        logger.error("Ошибка сбора данных: %s", exc, exc_info=True)
        return {
            **state,
            "status": "error",
            "response": "Произошла ошибка. Пожалуйста, попробуйте позже.",
        }

    collected_data = result.collected or collected_data

    required_fields = {f["field"] for f in (topic["required_entities"] or [])}
    all_collected = all(
        collected_data.get(field) not in (None, "", []) for field in required_fields
    )

    if all_collected:
        appeal_id = await _create_appeal(
            telegram_id=state["telegram_id"],
            topic_id=state["topic_id"],
            collected_data=collected_data,
        )
        return {
            **state,
            "collected_data": collected_data,
            "status": "done",
            "response": _build_confirmation(appeal_id, collected_data),
        }

    # Не все поля собраны — прерываемся и ждём ответа пользователя
    missing_fields = [
        f["description"]
        for f in (topic["required_entities"] or [])
        if collected_data.get(f["field"]) in (None, "", [])
    ]
    question = result.question or f"Уточните, пожалуйста: {', '.join(missing_fields)}."
    interrupt(question)

    # Сюда код не доходит при первом вызове (interrupt бросает исключение).
    # При resume узел перезапустится сверху с обновлённым user_message.
    return {
        **state,
        "collected_data": collected_data,
        "status": "collecting",
        "response": "",
    }
