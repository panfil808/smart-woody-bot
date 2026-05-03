import asyncio
import logging

import dramatiq
from django.conf import settings

from apps.graph.checkpointer import get_checkpointer
from apps.graph.graph import compile_graph

logger = logging.getLogger(__name__)


async def _run_graph(
    telegram_id: str, text: str, thread_id: str, dialog_state: str
) -> dict:
    """
    Асинхронная часть: инициализирует checkpointer, компилирует граф,
    вызывает ainvoke() и возвращает итоговое состояние.

    При dialog_state == "collecting" граф уже прерван внутри data_collection_node
    через interrupt() и ждёт ответа пользователя — передаём Command(resume=text).
    Иначе — запускаем граф с начала.
    """
    from langgraph.types import Command

    config = {"configurable": {"thread_id": thread_id}}

    async with get_checkpointer() as checkpointer:
        graph = compile_graph(checkpointer=checkpointer)

        if dialog_state == "collecting":
            await graph.aupdate_state(
                config,
                {"user_message": text},
            )
            input_state = Command(resume=text)
        else:
            # Первое сообщение — запускаем граф с начала
            input_state = {
                "telegram_id": telegram_id,
                "user_message": text,
            }

        result = await graph.ainvoke(input_state, config=config)
        logger.info(
            "graph.ainvoke result keys: %s",
            list(result.keys()) if isinstance(result, dict) else type(result),
        )
        if "__interrupt__" in (result or {}):
            logger.info("interrupt value: %s", result["__interrupt__"])

    return result


def _get_or_create_dialog(telegram_id: str):
    """
    Возвращает активный диалог пользователя или создаёт новый.

    Активный диалог — тот, что ещё не завершён (state != done/rejected).
    Если активного нет — создаём новый с уникальным thread_id.
    """
    from apps.bot.models import BotUser, Dialog

    bot_user = BotUser.objects.get(telegram_id=telegram_id)

    dialog = (
        Dialog.objects.filter(bot_user=bot_user)
        .exclude(state__in=[Dialog.State.DONE, Dialog.State.REJECTED])
        .order_by("-created_at")
        .first()
    )

    if dialog is None:
        thread_id = f"tg_{telegram_id}_{_now_ts()}"
        dialog = Dialog.objects.create(
            bot_user=bot_user,
            langgraph_thread_id=thread_id,
            state=Dialog.State.CLASSIFYING,
        )
        logger.info(
            "Создан новый диалог thread_id=%s для telegram_id=%s",
            thread_id,
            telegram_id,
        )

    return dialog


def _now_ts() -> int:
    """Метка времени для генерации уникального thread_id."""
    import time

    return int(time.time() * 1000)


def _save_message(dialog, sender_id: int, sender_type: str, content: str) -> None:
    from apps.bot.models import Message

    Message.objects.create(
        dialog=dialog,
        sender_id=sender_id,
        sender_type=sender_type,
        content=content,
    )


def _update_dialog_after_graph(dialog, result: dict) -> None:
    """Обновляет состояние диалога и при необходимости привязывает Appeal."""
    from apps.appeals.models import Appeal

    new_state = result.get("status", dialog.state)
    dialog.state = new_state

    # Если граф создал обращение — привязываем к диалогу
    if new_state == "done" and dialog.appeal is None:
        appeal = (
            Appeal.objects.filter(bot_user_id=dialog.bot_user_id)
            .order_by("-created_at")
            .first()
        )
        if appeal:
            dialog.appeal = appeal

    dialog.save(update_fields=["state", "appeal", "updated_at"])


async def _send_telegram_message(telegram_id: str, text: str) -> None:
    """Отправляет сообщение пользователю через aiogram Bot."""
    from aiogram import Bot

    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
    try:
        await bot.send_message(chat_id=int(telegram_id), text=text)
    finally:
        await bot.session.close()


@dramatiq.actor(max_retries=3, time_limit=600_000)
def process_message(telegram_id: str, text: str) -> None:
    """
    Dramatiq-задача: обрабатывает входящее сообщение пользователя.

    Порядок:
    1. Получить или создать диалог
    2. Сохранить входящее сообщение в БД
    3. Запустить LangGraph граф (async через asyncio.run)
    4. Обновить состояние диалога
    5. Отправить ответ пользователю
    6. Сохранить ответ бота в БД
    """
    logger.info("process_message: telegram_id=%s text=%.50r", telegram_id, text)

    dialog = _get_or_create_dialog(telegram_id)

    _save_message(
        dialog=dialog,
        sender_id=int(telegram_id),
        sender_type="user",
        content=text,
    )

    try:
        result = asyncio.run(
            _run_graph(telegram_id, text, dialog.langgraph_thread_id, dialog.state)
        )
    except Exception as exc:
        logger.error(
            "Ошибка выполнения графа для telegram_id=%s: %s",
            telegram_id,
            exc,
            exc_info=True,
        )
        response_text = "Произошла внутренняя ошибка. Пожалуйста, попробуйте позже."
        asyncio.run(_send_telegram_message(telegram_id, response_text))
        return

    # interrupt() возвращает {"__interrupt__": (Interrupt(value=question),)}
    # вместо обычного state — извлекаем вопрос из него
    if "__interrupt__" in result:
        interrupts = result["__interrupt__"]
        response_text = interrupts[0].value if interrupts else ""
        # Диалог остаётся в состоянии collecting
        dialog.state = "collecting"
        dialog.save(update_fields=["state", "updated_at"])
    else:
        response_text = result.get("response", "")
        _update_dialog_after_graph(dialog, result)

    if response_text:
        asyncio.run(_send_telegram_message(telegram_id, response_text))
        _save_message(
            dialog=dialog,
            sender_id=0,
            sender_type="bot",
            content=response_text,
        )
