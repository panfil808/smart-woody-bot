import logging

from apps.appeals.models import Appeal
from apps.appeals.repositories import AppealRepository
from apps.bot.repositories import BotUserRepository

logger = logging.getLogger(__name__)


class AppealService:
    @classmethod
    async def create_from_graph(
        cls,
        telegram_id: str,
        topic_id: int,
        collected_data: dict,
    ) -> int:
        bot_user = await BotUserRepository.get(telegram_id)
        return await AppealRepository.create(bot_user, topic_id, collected_data)

    @classmethod
    async def get_latest_for_user(cls, bot_user_id: str) -> Appeal | None:
        return await AppealRepository.get_latest_for_user(bot_user_id)
