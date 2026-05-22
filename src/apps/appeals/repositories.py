import logging

from pgvector.django import CosineDistance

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

    @classmethod
    async def find_closest_by_embedding(
        cls, query_vector: list[float], threshold: float
    ) -> dict | None:
        """
        Ищет ближайшую активную тему по косинусному расстоянию к query_vector.

        Возвращает dict с ключами id, name, description, similarity,
        если cosine_similarity >= threshold, иначе None.

        Cosine distance ∈ [0, 2], similarity = 1 − distance ∈ [−1, 1].
        Для нормализованных векторов similarity практически ∈ [0, 1].
        """
        # Фильтруем только темы с заполненным embedding
        qs = (
            AppealTopic.objects.filter(is_active=True, embedding__isnull=False)
            .annotate(distance=CosineDistance("embedding", query_vector))
            .order_by("distance")
            .values("id", "name", "description", "distance")
        )

        topic = await qs.afirst()
        if topic is None:
            return None

        similarity = 1.0 - topic["distance"]
        if similarity < threshold:
            logger.debug(
                "Embedding similarity %.3f ниже порога %.3f — fallback на LLM",
                similarity,
                threshold,
            )
            return None

        logger.info(
            "Embedding-классификация: topic_id=%s similarity=%.3f",
            topic["id"],
            similarity,
        )
        return {
            "id": topic["id"],
            "name": topic["name"],
            "description": topic["description"],
            "similarity": similarity,
        }

    @classmethod
    async def update_embedding(cls, topic_id: int, vector: list[float]) -> None:
        """Обновляет embedding для конкретной темы."""
        await AppealTopic.objects.filter(pk=topic_id).aupdate(embedding=vector)


class AppealRepository:
    @classmethod
    async def create(
        cls,
        bot_user: BotUser,
        topic_id: int,
        collected_data: dict,
        classification_confidence: float | None = None,
        classification_method: str = "llm",
    ) -> int:
        appeal = await Appeal.objects.acreate(
            bot_user=bot_user,
            topic_id=topic_id,
            collected_data=collected_data,
            status=Appeal.Status.COMPLETED,
            classification_confidence=classification_confidence,
            classification_method=classification_method,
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
