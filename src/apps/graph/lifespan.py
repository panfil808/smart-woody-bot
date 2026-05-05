import logging
from contextlib import asynccontextmanager

from django.conf import settings
from django_asgi_lifespan.types import LifespanManager
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from apps.graph.graph import compile_graph, set_graph

logger = logging.getLogger(__name__)


def _build_dsn() -> str:
    db = settings.DATABASES["default"]
    return (
        f"postgresql://{db['USER']}:{db['PASSWORD']}"
        f"@{db['HOST']}:{db['PORT']}/{db['NAME']}"
    )


@asynccontextmanager
async def graph_lifespan_manager() -> LifespanManager:
    """
    ASGI lifespan-менеджер для инициализации LangGraph.

    При старте сервера:
      - открывает постоянное соединение с Postgres через AsyncPostgresSaver
      - выполняет setup() (DDL IF NOT EXISTS — идемпотентно)
      - компилирует граф с checkpointer и сохраняет синглтон через set_graph()

    При остановке сервера:
      - сбрасывает синглтон через set_graph(None)
      - закрывает соединение с Postgres (выход из async with)

    Благодаря этому на каждый входящий запрос не выполняется
    TCP handshake, DDL-запросы и пересборка графа.
    """
    logger.info("Lifespan startup: initializing checkpointer and graph...")
    async with AsyncPostgresSaver.from_conn_string(_build_dsn()) as checkpointer:
        await checkpointer.setup()
        graph = compile_graph(checkpointer=checkpointer)
        set_graph(graph)
        logger.info("Lifespan startup: graph ready")
        try:
            yield {}
        finally:
            set_graph(None)
            logger.info("Lifespan shutdown: graph released")
