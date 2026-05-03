from django.contrib import admin
from django.db.models import JSONField
from django_json_widget.widgets import JSONEditorWidget

from apps.appeals.models import Appeal, AppealAssignmentHistory, AppealTopic

JSON_WIDGET = {JSONField: {"widget": JSONEditorWidget}}


@admin.register(AppealTopic)
class AppealTopicAdmin(admin.ModelAdmin):
    list_display = ["name", "is_active", "has_auto_integration", "created_at"]
    list_filter = ["is_active", "has_auto_integration"]
    search_fields = ["name"]
    formfield_overrides = JSON_WIDGET


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    list_display = ["id", "bot_user", "topic", "status", "created_at"]
    list_filter = ["status", "topic"]
    search_fields = ["bot_user__telegram_id", "bot_user__full_name"]
    readonly_fields = [
        "bot_user",
        "topic",
        "status",
        "collected_data",
        "classification_confidence",
        "created_at",
        "updated_at",
        "closed_at",
    ]
    formfield_overrides = JSON_WIDGET


@admin.register(AppealAssignmentHistory)
class AppealAssignmentHistoryAdmin(admin.ModelAdmin):
    list_display = ["appeal", "assigned_from", "assigned_to", "assigned_at"]
    readonly_fields = ["appeal", "assigned_from", "assigned_to", "assigned_at"]
