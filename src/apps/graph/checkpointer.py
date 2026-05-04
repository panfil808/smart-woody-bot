from contextlib import asynccontextmanager

from django.conf import settings
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver


def _build_dsn() -> str:
    """Вспомогательная функция, собирающая DSN для psycopg из Django DATABASES["default"]"""
    db = settings.DATABASES["default"]
    return (
        f"postgresql://{db['USER']}:{db['PASSWORD']}"
        f"@{db['HOST']}:{db['PORT']}/{db['NAME']}"
    )


@asynccontextmanager
async def get_checkpointer():
    """
    Асинхронный контекстный менеджер, возвращающий готовый к использованию
    экземпляр AsyncPostgresSaver.

    Использование:
        async with get_checkpointer() as checkpointer:
            graph = compile_graph(checkpointer=checkpointer)
            result = await graph.ainvoke(...)

    setup() вызывается один раз при входе в контекст — идемпотентно,
    создаёт нужные таблицы если их нет.
    """
    async with AsyncPostgresSaver.from_conn_string(_build_dsn()) as checkpointer:
        await checkpointer.setup()
        yield checkpointer
