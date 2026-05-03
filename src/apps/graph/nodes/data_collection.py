import json
import logging

from asgiref.sync import sync_to_async
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt

from apps.graph.llm import get_llm
from apps.graph.state import GraphState

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """
Ты — оператор транспортной службы, оформляющий обращение клиента.

Тема обращения: {topic_name}

Поля для сбора:
{fields}

Уже собранные данные: {collected_data}

Первое сообщение клиента: {first_message}
Последнее сообщение клиента: {user_message}

Правила извлечения данных:
- Анализируй ОБА сообщения — первое и последнее.
- Извлекай значение поля даже если оно выражено косвенно, неформально или в составе фразы.
- Бери значение из текста как есть, не переформулируй и не интерпретируй.
- Поле считается заполненным если в сообщениях есть любое упоминание,
которое можно разумно отнести к нему согласно его описанию.
- Задавай вопрос ТОЛЬКО если поле вообще не упомянуто ни в одном из сообщений.

ВАЖНО: Верни ТОЛЬКО валидный JSON, без каких-либо пояснений, рассуждений и текста до или после.
Первый символ ответа должен быть {{, последний }}.

Если все поля заполнены: {{"done": true, "collected": {{...}}}}
Если есть незаполненные: {{"done": false, "collected": {{...}}, "question": "..."}}
"""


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


def _parse_llm_response(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    return json.loads(raw)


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

    llm = get_llm().bind(response_format={"type": "json_object"})

    messages = [
        SystemMessage(
            content=SYSTEM_PROMPT.format(
                topic_name=topic["name"],
                fields=fields_block,
                first_message=state.get("first_message", state["user_message"]),
                user_message=state["user_message"],
                collected_data=json.dumps(collected_data, ensure_ascii=False),
            )
        ),
        HumanMessage(content=state["user_message"]),
    ]

    try:
        response = await llm.ainvoke(messages)
        result = _parse_llm_response(response.content)
    except Exception as exc:
        logger.error("Ошибка сбора данных: %s", exc, exc_info=True)
        return {
            **state,
            "status": "error",
            "response": "Произошла ошибка. Пожалуйста, попробуйте позже.",
        }

    collected_data = result.get("collected", collected_data)

    if result.get("done"):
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
    question = result.get("question", "Уточните, пожалуйста, недостающие данные.")
    interrupt(question)

    # Сюда код не доходит при первом вызове (interrupt бросает исключение).
    # При resume узел перезапустится сверху с обновлённым user_message.
    return {
        **state,
        "collected_data": collected_data,
        "status": "collecting",
        "response": "",
    }
