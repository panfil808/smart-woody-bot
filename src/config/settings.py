import os
from pathlib import Path

from dotenv import load_dotenv

# BASE_DIR = src/, на уровень ниже корня проекта
BASE_DIR = Path(__file__).resolve().parent.parent

# .env лежит в корне проекта, на уровень выше src/
load_dotenv(BASE_DIR.parent / ".env")

# --- Security ---
SECRET_KEY = os.environ["SECRET_KEY"]
DEBUG = os.getenv("DEBUG", "False")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# --- Applications ---
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third-party
    "django_json_widget",
    "django_asgi_lifespan",
    # project
    "apps.bot",
    "apps.appeals",
    "apps.graph",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django_asgi_lifespan.middleware.LifespanStateMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "smartwoody"),
        "USER": os.getenv("POSTGRES_USER", "smartwoody"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "smartwoody"),
        "HOST": os.getenv("POSTGRES_HOST", "localhost"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }
}

# --- Password validation ---
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalization ---
LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Asia/Yekaterinburg"
USE_I18N = True
USE_TZ = True

# --- Static files ---
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Logging ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}][{name}][{levelname:<7}][{process}] {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")

# --- LLM ---
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "")

LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")
LM_STUDIO_QWEN_MODEL = os.getenv("LM_STUDIO_QWEN_MODEL", "qwen/qwen3.5-9b")
LM_STUDIO_GEMMA_MODEL = os.getenv("LM_STUDIO_GEMMA_MODEL", "google/gemma-4-e4b")

YANDEX_API_BASE_URL = os.getenv("YANDEX_API_BASE_URL", "")
YANDEX_API_KEY = os.getenv("YANDEX_API_KEY", "")
YANDEX_MODEL = os.getenv("YANDEX_MODEL", "yandexgpt-lite")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID", "")
YANDEX_CLASSIFICATION_ENDPOINT = os.getenv("YANDEX_CLASSIFICATION_ENDPOINT", "")

# --- Embeddings ---
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "lm_studio")

# Размерность вектора: должна совпадать с реальным output модели.
# nomic-embed-text → 768, text-embedding-3-small → 1536
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))

# Минимальный порог косинусного сходства для embedding-классификации.
# Если max_score < порога — fallback на LLM.
EMBEDDING_SIMILARITY_THRESHOLD = float(
    os.getenv("EMBEDDING_SIMILARITY_THRESHOLD", "0.75")
)

LM_STUDIO_EMBEDDING_MODEL = os.getenv(
    "LM_STUDIO_EMBEDDING_MODEL", "nomic-ai/nomic-embed-text-v1.5"
)

YANDEX_EMBEDDING_MODEL = os.getenv("YANDEX_EMBEDDING_MODEL", "text-search-doc")
