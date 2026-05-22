"""
Включает расширение pgvector в PostgreSQL.

Должна выполняться перед любой миграцией, добавляющей VectorField.
CREATE EXTENSION IF NOT EXISTS vector — идемпотентна, безопасно запускать повторно.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("appeals", "0002_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE EXTENSION IF NOT EXISTS vector;",
            reverse_sql="DROP EXTENSION IF EXISTS vector;",
        ),
    ]
