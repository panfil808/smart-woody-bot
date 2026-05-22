import logging

from aiogram import Bot
from django.conf import settings
from langgraph.types import Command

from apps.appeals.services import AppealService
from apps.bot.models import BotUser, Dialog
from apps.bot.repositories import BotUserRepository, DialogRepository, MessageRepository
from apps.graph.graph import get_graph

logger = logging.getLogger(__name__)


class TelegramService:
    @classmethod
    async def send_message(cls, telegram_id: str, text: str) -> None:
        async with Bot(token=settings.TELEGRAM_BOT_TOKEN) as bot:
            await bot.send_message(chat_id=int(telegram_id), text=text)


class GraphService:
    @classmethod
    async def run(
        cls, telegram_id: str, text: str, thread_id: str, dialog_state: str
    ) -> dict:
        """
        Запускает граф для одного сообщения пользователя.

        Если диалог в состоянии COLLECTING (граф был прерван через interrupt()):
          - обновляет user_message в checkpoint через aupdate_state
          - возобновляет выполнение через Command(resume=text)

        Иначе — новый диалог, передаём начальное состояние напрямую.
        """
        config = {"configurable": {"thread_id": thread_id}}
        graph = get_graph()

        if dialog_state == Dialog.State.COLLECTING:
            await graph.aupdate_state(config, {"user_message": text})
            input_state = Command(resume=text)
        else:
            input_state = {
                "telegram_id": telegram_id,
                "user_message": text,
            }

        return await graph.ainvoke(input_state, config=config)


class BotUserService:
    @classmethod
    async def get_or_create(cls, telegram_id: str, full_name: str) -> BotUser:
        return await BotUserRepository.get_or_create(telegram_id, full_name)


class DialogService:
    @classmethod
    async def get_or_create(cls, telegram_id: str, full_name: str) -> Dialog:
        bot_user = await BotUserService.get_or_create(telegram_id, full_name)
        dialog = await DialogRepository.get_active(bot_user)
        if dialog is None:
            dialog = await DialogRepository.create(bot_user)
        return dialog

    @classmethod
    async def process_message(
        cls,
        telegram_id: str,
        full_name: str,
        text: str,
    ) -> None:
        logger.info("process_message: telegram_id=%s text=%.50r", telegram_id, text)

        dialog = await cls.get_or_create(telegram_id, full_name)

        await MessageRepository.create(
            dialog=dialog,
            sender_id=int(telegram_id),
            sender_type="user",
            content=text,
        )

        try:
            result = await GraphService.run(
                telegram_id=telegram_id,
                text=text,
                thread_id=dialog.langgraph_thread_id,
                dialog_state=dialog.state,
            )
        except Exception as exc:
            logger.error(
                "Ошибка выполнения графа для telegram_id=%s: %s",
                telegram_id,
                exc,
                exc_info=True,
            )
            await TelegramService.send_message(
                telegram_id,
                "Произошла внутренняя ошибка. Пожалуйста, попробуйте позже.",
            )
            return

        if "__interrupt__" in result:
            interrupts = result["__interrupt__"]
            response_text = interrupts[0].value if interrupts else ""
            await DialogRepository.update_state(dialog, Dialog.State.COLLECTING)
        else:
            response_text = result.get("response", "")
            new_state = result.get("status", dialog.state)
            await DialogRepository.update_state(dialog, new_state)

            has_appeal = await DialogRepository.has_linked_appeal(dialog)
            if new_state == Dialog.State.DONE and not has_appeal:
                appeal = await AppealService.get_latest_for_user(telegram_id)
                if appeal:
                    await DialogRepository.link_appeal(dialog, appeal)

        if response_text:
            await TelegramService.send_message(telegram_id, response_text)
            await MessageRepository.create(
                dialog=dialog,
                sender_id=0,
                sender_type="bot",
                content=response_text,
            )
