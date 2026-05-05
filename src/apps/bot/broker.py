import os
import sys
from pathlib import Path

# Ensure src/ is on sys.path when broker is loaded directly by taskiq worker
src_dir = Path(__file__).resolve().parent.parent.parent
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from taskiq.middlewares import SimpleRetryMiddleware  # noqa: E402
from taskiq_redis import ListQueueBroker  # noqa: E402

broker = ListQueueBroker(url=settings.REDIS_URL).with_middlewares(
    SimpleRetryMiddleware(),
)

import apps.bot.tasks  # noqa: E402, F401 — registers tasks with the broker
from apps.graph.checkpointer import Checkpointer


@broker.on_event("shutdown")
async def on_shutdown():
    await Checkpointer.stop()
