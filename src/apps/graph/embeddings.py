from django.conf import settings
from langchain_openai import OpenAIEmbeddings


def get_embeddings() -> OpenAIEmbeddings:
    """
    Возвращает клиент embedding-модели согласно настройке EMBEDDING_PROVIDER.

    Поддерживаемые провайдеры:
    - lm_studio — локальная модель через LM Studio (OpenAI-compatible API).
      Размерность определяется конкретной моделью; указывается в LM_STUDIO_EMBEDDING_DIMENSIONS.
    - yandex — YandexGPT Embeddings через Yandex AI Studio.

    Используется в:
    - management command generate_topic_embeddings (первичное заполнение векторов)
    - classification_node (embedding-классификация перед вызовом LLM)
    - management command run_classification_benchmark (бенчмарк стратегий классификации)
    """
    provider = settings.EMBEDDING_PROVIDER

    match provider:
        case "lm_studio":
            return OpenAIEmbeddings(
                base_url=settings.LM_STUDIO_BASE_URL,
                model=settings.LM_STUDIO_EMBEDDING_MODEL,
                api_key="lm-studio",
                # LM Studio не поддерживает проверку длины контекста
                check_embedding_ctx_length=False,
            )
        case "yandex":
            return OpenAIEmbeddings(
                base_url=settings.YANDEX_API_BASE_URL,
                model=settings.YANDEX_EMBEDDING_MODEL,
                api_key=settings.YANDEX_API_KEY,
            )
        case _:
            raise ValueError(
                f"Неизвестный EMBEDDING_PROVIDER: '{provider}'. "
                "Допустимые значения: lm_studio, yandex"
            )
