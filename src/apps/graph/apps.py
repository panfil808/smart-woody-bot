from django.apps import AppConfig


class GraphConfig(AppConfig):
    name = "apps.graph"
    verbose_name = "Граф"

    def ready(self) -> None:
        from django_asgi_lifespan.register import register_lifespan_manager

        from apps.graph.lifespan import graph_lifespan_manager

        register_lifespan_manager(context_manager=graph_lifespan_manager)
