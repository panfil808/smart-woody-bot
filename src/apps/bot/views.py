import json
import logging

from aiogram.types import Update
from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.bot.services import DialogService

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name="dispatch")
class TelegramWebhookView(View):
    @staticmethod
    async def post(request, *args, **kwargs):
        secret = settings.TELEGRAM_WEBHOOK_SECRET
        if secret:
            token_header = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if token_header != secret:
                logger.warning("Webhook: неверный secret token")
                return HttpResponseForbidden()

        try:
            data = json.loads(request.body)
        except json.JSONDecodeError:
            return HttpResponseBadRequest()

        try:
            update = Update.model_validate(data)
        except Exception as exc:
            logger.error("Не удалось распознать Telegram Update: %s", exc)
            return HttpResponseBadRequest()

        if not update.message or not update.message.text:
            return HttpResponse()

        message = update.message
        tg_user = message.from_user

        if tg_user is None:
            return HttpResponse()

        telegram_id = str(tg_user.id)
        full_name = (
            f"{tg_user.first_name or ''} {tg_user.last_name or ''}".strip()
            or tg_user.username
            or telegram_id
        )

        logger.info("BEFORE PROCESSING MESSAGE")
        await DialogService.process_message(telegram_id, full_name, message.text)
        logger.info("AFTER PROCESSING MESSAGE")
        logger.info(
            "Webhook: сообщение от telegram_id=%s обработано",
            telegram_id,
        )

        return HttpResponse()
