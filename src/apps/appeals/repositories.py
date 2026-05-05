import logging

from apps.appeals.models import Appeal, AppealTopic
from apps.bot.models import BotUser  # только для type hint

logger = logging.getLogger(__name__)


class AppealTopicRepository:
    @classmethod
    async def get_active_topics(cls) -> list[dict]:
        return [
            t
            async for t in AppealTopic.objects.filter(is_active=True).values(
                "id", "name", "description", "required_entities"
            )
        ]

    @classmethod
    async def get_topic(cls, topic_id: int) -> dict:
        return await (
            AppealTopic.objects.filter(pk=topic_id)
            .values("name", "required_entities")
            .aget()
        )


class AppealRepository:
    @classmethod
    async def create(
        cls,
        bot_user: BotUser,
        topic_id: int,
        collected_data: dict,
    ) -> int:
        appeal = await Appeal.objects.acreate(
            bot_user=bot_user,
            topic_id=topic_id,
            collected_data=collected_data,
            status=Appeal.Status.COMPLETED,
        )
        logger.info(
            "Создано обращение №%s для telegram_id=%s topic_id=%s",
            appeal.pk,
            bot_user.telegram_id,
            topic_id,
        )
        return appeal.pk

    @classmethod
    async def get_latest_for_user(cls, bot_user_id: str) -> Appeal | None:
        return await (
            Appeal.objects.filter(bot_user_id=bot_user_id)
            .order_by("-created_at")
            .afirst()
        )
