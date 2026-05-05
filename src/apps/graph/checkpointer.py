import logging
from contextlib import asynccontextmanager
from typing import Self

from django.conf import settings
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

logger = logging.getLogger(__name__)


class Checkpointer:
    _instance: AsyncPostgresSaver | None = None

    @staticmethod
    def _build_dsn() -> str:
        db = settings.DATABASES["default"]
        return (
            f"postgresql://{db['USER']}:{db['PASSWORD']}"
            f"@{db['HOST']}:{db['PORT']}/{db['NAME']}"
        )

    @classmethod
    @asynccontextmanager
    async def start(cls) -> None:
        cls._instance = await AsyncPostgresSaver.from_conn_string(cls._build_dsn())
        await cls._instance.setup()
        yield cls._instance

    @classmethod
    async def stop(cls) -> None:
        if cls._instance is not None:
            await cls._instance.conn.close()
            cls._instance = None
            logger.info("Checkpointer закрыт")

    @classmethod
    async def get(cls) -> Self:
        if cls._instance is None:
            await cls.start()
        return cls._instance
