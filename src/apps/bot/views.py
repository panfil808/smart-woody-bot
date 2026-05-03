import json
import logging

from aiogram.types import Update
from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.bot.models import BotUser
from apps.bot.tasks import process_message

logger = logging.getLogger(__name__)


@method_decorator(csrf_exempt, name="dispatch")
class TelegramWebhookView(View):
    """
    Принимает POST-запросы от Telegram, идентифицирует пользователя,
    кладёт сообщение в очередь Dramatiq и немедленно возвращает 200.
    """

    @staticmethod
    def post(request, *args, **kwargs):
        # Проверка secret_token из заголовка (если настроен)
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

        # Обрабатываем только текстовые сообщения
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

        # Регистрируем пользователя если ещё не зарегистрирован
        BotUser.objects.update_or_create(
            telegram_id=telegram_id,
            defaults={"full_name": full_name},
        )

        # Кладём задачу в очередь — не ждём результата
        process_message.send(telegram_id, message.text)

        logger.info(
            "Webhook: получено сообщение от telegram_id=%s, поставлено в очередь",
            telegram_id,
        )

        return HttpResponse()
