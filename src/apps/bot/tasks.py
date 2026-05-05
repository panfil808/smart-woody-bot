import logging
import time

from aiogram import Bot
from django.conf import settings
from langgraph.types import Command

from apps.appeals.models import Appeal
from apps.bot.broker import broker
from apps.bot.models import BotUser, Dialog, Message
from apps.graph.checkpointer import Checkpointer
from apps.graph.graph import compile_graph

logger = logging.getLogger(__name__)


async def _run_graph(
    telegram_id: str, text: str, thread_id: str, dialog_state: str
) -> dict:
    """
    Запускает или возобновляет LangGraph граф.

    При dialog_state == "collecting" граф прерван через interrupt() —
    передаём Command(resume=text, update={"user_message": text}).
    Иначе запускаем с начала.
    """
    config = {"configurable": {"thread_id": thread_id}}

    async with Checkpointer.get() as checkpointer:
        graph = compile_graph(checkpointer=checkpointer)

        if dialog_state == Dialog.State.COLLECTING:
            await graph.aupdate_state(
                config, {"user_message": text}, as_node="data_collection"
            )
            input_state = Command(resume=text)
        else:
            input_state = {
                "telegram_id": telegram_id,
                "user_message": text,
            }

        return await graph.ainvoke(input_state, config=config)


async def _get_or_create_dialog(telegram_id: str):
    """Возвращает активный диалог или создаёт новый."""
    bot_user, _ = await BotUser.objects.aget_or_create(
        telegram_id=telegram_id,
        defaults={"full_name": telegram_id},
    )

    dialog = await (
        Dialog.objects.filter(bot_user=bot_user)
        .exclude(state__in=[Dialog.State.DONE, Dialog.State.REJECTED])
        .order_by("-created_at")
        .afirst()
    )

    if dialog is None:
        thread_id = f"tg_{telegram_id}_{int(time.time() * 1000)}"
        dialog = await Dialog.objects.acreate(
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


async def _save_message(dialog, sender_id: int, sender_type: str, content: str) -> None:
    await Message.objects.acreate(
        dialog=dialog,
        sender_id=sender_id,
        sender_type=sender_type,
        content=content,
    )


async def _update_dialog_after_graph(dialog, result: dict) -> None:
    new_state = result.get("status", dialog.state)
    dialog.state = new_state

    if new_state == "done" and dialog.appeal is None:
        appeal = await (
            Appeal.objects.filter(bot_user_id=dialog.bot_user_id)
            .order_by("-created_at")
            .afirst()
        )
        if appeal:
            dialog.appeal = appeal

    await dialog.asave(update_fields=["state", "appeal", "updated_at"])


async def _send_telegram_message(telegram_id: str, text: str) -> None:
    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
    try:
        await bot.send_message(chat_id=int(telegram_id), text=text)
    finally:
        await bot.session.close()


@broker.task
async def process_message(telegram_id: str, text: str) -> None:
    """
    TaskIQ-задача: обрабатывает входящее сообщение пользователя.

    1. Получить или создать диалог
    2. Сохранить входящее сообщение
    3. Запустить LangGraph граф
    4. Обновить состояние диалога
    5. Отправить ответ пользователю
    6. Сохранить ответ бота
    """
    logger.info("process_message: telegram_id=%s text=%.50r", telegram_id, text)

    dialog = await _get_or_create_dialog(telegram_id)

    await _save_message(
        dialog=dialog,
        sender_id=int(telegram_id),
        sender_type="user",
        content=text,
    )

    try:
        result = await _run_graph(
            telegram_id, text, dialog.langgraph_thread_id, dialog.state
        )
    except Exception as exc:
        logger.error(
            "Ошибка выполнения графа для telegram_id=%s: %s",
            telegram_id,
            exc,
            exc_info=True,
        )
        await _send_telegram_message(
            telegram_id, "Произошла внутренняя ошибка. Пожалуйста, попробуйте позже."
        )
        return

    if "__interrupt__" in result:
        interrupts = result["__interrupt__"]
        response_text = interrupts[0].value if interrupts else ""
        dialog.state = Dialog.State.COLLECTING
        await dialog.asave(update_fields=["state", "updated_at"])
    else:
        response_text = result.get("response", "")
        await _update_dialog_after_graph(dialog, result)

    if response_text:
        await _send_telegram_message(telegram_id, response_text)
        await _save_message(
            dialog=dialog,
            sender_id=0,
            sender_type="bot",
            content=response_text,
        )
