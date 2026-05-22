import logging
import time

from apps.bot.models import BotUser, Dialog, Message

logger = logging.getLogger(__name__)


class BotUserRepository:
    @classmethod
    async def get(cls, telegram_id: str) -> BotUser:
        return await BotUser.objects.aget(telegram_id=telegram_id)

    @classmethod
    async def get_or_create(cls, telegram_id: str, full_name: str) -> BotUser:
        bot_user, _ = await BotUser.objects.aupdate_or_create(
            telegram_id=telegram_id,
            defaults={"full_name": full_name},
        )
        return bot_user


class DialogRepository:
    @classmethod
    async def get_active(cls, bot_user: BotUser) -> Dialog | None:
        return await (
            Dialog.objects.filter(bot_user=bot_user)
            .exclude(state__in=[Dialog.State.DONE, Dialog.State.REJECTED])
            .order_by("-created_at")
            .afirst()
        )

    @classmethod
    async def create(cls, bot_user: BotUser) -> Dialog:
        thread_id = f"tg_{bot_user.telegram_id}_{int(time.time() * 1000)}"
        dialog = await Dialog.objects.acreate(
            bot_user=bot_user,
            langgraph_thread_id=thread_id,
            state=Dialog.State.CLASSIFYING,
        )
        logger.info(
            "Создан новый диалог thread_id=%s для telegram_id=%s",
            thread_id,
            bot_user.telegram_id,
        )
        return dialog

    @classmethod
    async def update_state(cls, dialog: Dialog, state: str) -> None:
        dialog.state = state
        await dialog.asave(update_fields=["state", "updated_at"])

    @classmethod
    async def link_appeal(cls, dialog: Dialog, appeal) -> None:
        dialog.appeal = appeal
        await dialog.asave(update_fields=["appeal", "updated_at"])

    @classmethod
    async def has_linked_appeal(cls, dialog: Dialog) -> bool:
        return await Dialog.objects.filter(pk=dialog.pk, appeal__isnull=False).aexists()


class MessageRepository:
    @classmethod
    async def create(
        cls,
        dialog: Dialog,
        sender_id: int,
        sender_type: str,
        content: str,
    ) -> None:
        await Message.objects.acreate(
            dialog=dialog,
            sender_id=sender_id,
            sender_type=sender_type,
            content=content,
        )
