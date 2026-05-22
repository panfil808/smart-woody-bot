# Убирает колонку sap_ticket_id из appeals_appeal.
#
# История:
# - Колонка была добавлена в БД вручную (до системы миграций).
# - Миграция 0004_add_sap_ticket_id добавила её в Django-state.
# - Данная миграция синхронизирует state с моделью (поле удалено из Appeal)
#   и удаляет колонку из БД.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("appeals", "0004_pgvector_fields"),
    ]

    operations = [
        # Шаг 1: добавляем поле в Django state (оно там отсутствует после
        # отката предыдущей 0005), но пропускаем DDL — колонка уже в БД.
        migrations.SeparateDatabaseAndState(
            database_operations=[],
            state_operations=[
                migrations.AddField(
                    model_name="appeal",
                    name="sap_ticket_id",
                    field=models.CharField(
                        blank=True,
                        max_length=64,
                        null=True,
                        verbose_name="ID заявки в SAP",
                    ),
                ),
            ],
        ),
        # Шаг 2: удаляем поле из state и из БД (DROP COLUMN).
        migrations.RemoveField(
            model_name="appeal",
            name="sap_ticket_id",
        ),
    ]
