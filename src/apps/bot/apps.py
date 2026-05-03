from django.apps import AppConfig


class BotConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.bot"
    verbose_name = "Бот"

    def ready(self) -> None:
        # Импорт актора при старте Django — необходим для регистрации в Dramatiq
        import apps.bot.tasks  # noqa: F401
