from django.db import models


class BotUser(models.Model):
    telegram_id = models.CharField(
        max_length=32,
        primary_key=True,
        verbose_name="Telegram ID",
    )
    full_name = models.CharField(max_length=255, verbose_name="Полное имя")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")

    class Meta:
        verbose_name = "Пользователь бота"
        verbose_name_plural = "Пользователи бота"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.telegram_id})"


class Dialog(models.Model):
    class State(models.TextChoices):
        CLASSIFYING = "classifying", "Классификация"
        COLLECTING = "collecting", "Сбор данных"
        DONE = "done", "Завершён"
        REJECTED = "rejected", "Отклонён"

    bot_user = models.ForeignKey(
        BotUser,
        on_delete=models.CASCADE,
        related_name="dialogs",
        verbose_name="Пользователь",
    )
    appeal = models.OneToOneField(
        "appeals.Appeal",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dialog",
        verbose_name="Обращение",
    )
    langgraph_thread_id = models.CharField(
        max_length=128,
        unique=True,
        verbose_name="LangGraph Thread ID",
    )
    state = models.CharField(
        max_length=20,
        choices=State.choices,
        default=State.CLASSIFYING,
        verbose_name="Состояние",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создан")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлён")

    class Meta:
        verbose_name = "Диалог"
        verbose_name_plural = "Диалоги"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Диалог {self.langgraph_thread_id} [{self.get_state_display()}]"


class Message(models.Model):
    class SenderType(models.TextChoices):
        USER = "user", "Пользователь"
        BOT = "bot", "Бот"

    dialog = models.ForeignKey(
        Dialog,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="Диалог",
    )
    sender_id = models.BigIntegerField(
        verbose_name="ID отправителя",
        help_text="Числовой Telegram ID отправителя",
    )
    sender_type = models.CharField(
        max_length=8,
        choices=SenderType.choices,
        verbose_name="Тип отправителя",
    )
    content = models.TextField(verbose_name="Содержимое")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Отправлено")

    class Meta:
        verbose_name = "Сообщение"
        verbose_name_plural = "Сообщения"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"[{self.sender_type}] {self.content[:60]}"
