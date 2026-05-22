from django.contrib.auth import get_user_model
from django.db import models
from pgvector.django import VectorField

User = get_user_model()


class AppealTopic(models.Model):
    name = models.CharField(max_length=255, verbose_name="Название")
    description = models.TextField(
        verbose_name="Описание для LLM",
        help_text="Используется в промпте классификации. Опишите когда применяется эта тема.",
    )
    required_entities = models.JSONField(
        default=list,
        verbose_name="Требуемые поля",
        help_text=(
            'Список объектов вида [{"field": "ttn", "description": "Номер транспортной накладной"}]'
        ),
    )
    sap_mcp_route = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="SAP MCP маршрут",
    )
    has_auto_integration = models.BooleanField(
        default=False,
        verbose_name="Автоинтеграция",
    )
    is_active = models.BooleanField(default=True, verbose_name="Активна")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создана")

    # Векторное представление description для семантической классификации.
    # Заполняется командой generate_topic_embeddings.
    # Размерность задаётся в settings.EMBEDDING_DIMENSIONS и должна
    # соответствовать используемой embedding-модели.
    embedding = VectorField(
        null=True,
        blank=True,
        verbose_name="Embedding описания",
    )

    class Meta:
        verbose_name = "Тема обращения"
        verbose_name_plural = "Темы обращений"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Appeal(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "В обработке"
        COMPLETED = "completed", "Завершено"
        REJECTED = "rejected", "Отклонено"

    bot_user = models.ForeignKey(
        "bot.BotUser",
        on_delete=models.PROTECT,
        related_name="appeals",
        verbose_name="Пользователь",
    )
    topic = models.ForeignKey(
        AppealTopic,
        on_delete=models.PROTECT,
        related_name="appeals",
        verbose_name="Тема",
    )
    assigned_to = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_appeals",
        verbose_name="Назначено на",
    )
    collected_data = models.JSONField(
        default=dict,
        verbose_name="Собранные данные",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус",
    )
    classification_confidence = models.FloatField(
        null=True,
        blank=True,
        verbose_name="Уверенность классификации",
    )
    classification_method = models.CharField(
        max_length=20,
        default="llm",
        verbose_name="Метод классификации",
        help_text="embedding — классифицировано по косинусному сходству; llm — через LLM-вызов",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Создано")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Обновлено")
    closed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Закрыто",
    )

    class Meta:
        verbose_name = "Обращение"
        verbose_name_plural = "Обращения"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Обращение #{self.pk} — {self.topic.name}"


class AppealAssignmentHistory(models.Model):
    appeal = models.ForeignKey(
        Appeal,
        on_delete=models.CASCADE,
        related_name="assignment_history",
        verbose_name="Обращение",
    )
    assigned_from = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments_from",
        verbose_name="От кого",
    )
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="assignments_to",
        verbose_name="Кому",
    )
    assigned_at = models.DateTimeField(auto_now_add=True, verbose_name="Назначено")

    class Meta:
        verbose_name = "История назначений"
        verbose_name_plural = "История назначений"
        ordering = ["-assigned_at"]

    def __str__(self) -> str:
        return f"Appeal #{self.appeal.pk}: {self.assigned_from} → {self.assigned_to}"
