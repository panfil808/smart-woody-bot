import asyncio

from aiogram import Bot
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Регистрирует Telegram webhook"

    def add_arguments(self, parser):
        parser.add_argument(
            "--url",
            required=True,
            help="Публичный HTTPS URL вида https://woody.loca.lt/telegram/webhook/",
        )

    def handle(self, *args, **options):
        url = options["url"]
        asyncio.run(self._set_webhook(url))

    async def _set_webhook(self, url: str) -> None:
        bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
        try:
            await bot.set_webhook(
                url=url,
                secret_token=settings.TELEGRAM_WEBHOOK_SECRET or None,
            )
            self.stdout.write(self.style.SUCCESS(f"Webhook установлен: {url}"))
        except Exception as exc:
            raise CommandError(f"Не удалось установить webhook: {exc}") from exc
        finally:
            await bot.session.close()
