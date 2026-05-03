from django.conf import settings
from langchain_openai import ChatOpenAI


def get_llm() -> ChatOpenAI:
    """
    Возвращает LLM-клиент согласно настройке LLM_PROVIDER.

    Все три провайдера используют OpenAI-совместимый API:
    - qwen / gemma — локальные модели через LM Studio
    - yandex — YandexGPT через Yandex AI Studio
    """
    provider = settings.LLM_PROVIDER

    match provider:
        case "qwen":
            return ChatOpenAI(
                base_url=settings.LM_STUDIO_BASE_URL,
                model=settings.LM_STUDIO_QWEN_MODEL,
                # LM Studio не требует реального ключа
                api_key="lm-studio",
                temperature=0,
            )
        case "gemma":
            return ChatOpenAI(
                base_url=settings.LM_STUDIO_BASE_URL,
                model=settings.LM_STUDIO_GEMMA_MODEL,
                api_key="lm-studio",
                temperature=0,
            )
        case "yandex":
            return ChatOpenAI(
                base_url=settings.YANDEX_API_BASE_URL,
                model=settings.YANDEX_MODEL,
                api_key=settings.YANDEX_API_KEY,
                temperature=0,
            )
        case _:
            raise ValueError(
                f"Неизвестный LLM_PROVIDER: '{provider}'. "
                "Допустимые значения: qwen, gemma, yandex"
            )
