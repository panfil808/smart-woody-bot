from django.contrib import admin

from apps.bot.models import BotUser, Dialog, Message


@admin.register(BotUser)
class BotUserAdmin(admin.ModelAdmin):
    list_display = ["telegram_id", "full_name", "is_active", "created_at"]
    search_fields = ["telegram_id", "full_name"]
    list_filter = ["is_active"]


@admin.register(Dialog)
class DialogAdmin(admin.ModelAdmin):
    list_display = ["id", "bot_user", "state", "langgraph_thread_id", "created_at"]
    list_filter = ["state"]
    search_fields = ["bot_user__telegram_id", "langgraph_thread_id"]
    readonly_fields = [
        "bot_user",
        "appeal",
        "langgraph_thread_id",
        "state",
        "created_at",
        "updated_at",
    ]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["id", "dialog", "sender_type", "content_preview", "created_at"]
    list_filter = ["sender_type"]
    readonly_fields = ["dialog", "sender_id", "sender_type", "content", "created_at"]

    @admin.display(description="Сообщение")
    def content_preview(self, obj):
        return obj.content[:80]
