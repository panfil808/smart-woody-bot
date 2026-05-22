"""
Management command: draw_graph

Генерирует PNG-изображение LangGraph-графа через Mermaid.ink API
и сохраняет его в файл.

Использование:
    python manage.py draw_graph
    python manage.py draw_graph --output my_graph.png
"""

from pathlib import Path

from django.core.management.base import BaseCommand

from apps.graph.graph import compile_graph


class Command(BaseCommand):
    help = "Генерирует PNG-изображение графа LangGraph через Mermaid.ink"

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            type=str,
            default="graph.png",
            help="Путь для сохранения PNG (по умолчанию: graph.png)",
        )

    def handle(self, *args, **options):
        output_path = Path(options["output"])

        self.stdout.write("Компилирую граф...")
        graph = compile_graph()

        self.stdout.write("Генерирую PNG через Mermaid.ink...")
        png_bytes = graph.get_graph().draw_mermaid_png()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(png_bytes)

        self.stdout.write(self.style.SUCCESS(f"Изображение сохранено: {output_path}"))
