import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.split(" #")[0].strip())


_load_dotenv()


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be configured when DJANGO_DEBUG is disabled.")
    SECRET_KEY = "local-development-only-insecure-key"
if not DEBUG and SECRET_KEY in {"change-me", "dev-insecure-key-change-me", "local-development-only-insecure-key"}:
    raise ImproperlyConfigured("Replace the development DJANGO_SECRET_KEY before disabling DEBUG.")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.cards",
    "apps.decks",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

if os.environ.get("POSTGRES_DB"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"],
        "USER": os.environ.get("POSTGRES_USER", ""),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://127.0.0.1:5173/")

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    # Single-user personal app for now. Replace with real auth when multi-user arrives.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "URL_FORMAT_OVERRIDE": None,  # we use ?format=txt|ydk for exports
}

# --- DuelLab ---
YGOPRODECK_BASE_URL = os.environ.get("YGOPRODECK_BASE_URL", "https://db.ygoprodeck.com/api/v7")
CACHE_DIR = Path(os.environ.get("DUELLAB_CACHE_DIR", BASE_DIR / ".cache"))
CARDINFO_CACHE_TTL_HOURS = float(os.environ.get("CARDINFO_CACHE_TTL_HOURS", "24"))
NEURON_ALLOWED_HOSTS = env_list("NEURON_ALLOWED_HOSTS")
OCR_LANG = os.environ.get("OCR_LANG", "eng")
TESSERACT_CMD = os.environ.get("TESSERACT_CMD", "").strip()
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "8"))
STRATEGY_AI_BASE_URL = os.environ.get("STRATEGY_AI_BASE_URL", "https://api.openai.com/v1").strip()
STRATEGY_AI_API_KEY = os.environ.get("STRATEGY_AI_API_KEY", "").strip()
STRATEGY_AI_MODEL = os.environ.get("STRATEGY_AI_MODEL", "").strip()
STRATEGY_AI_TIMEOUT_SECONDS = int(os.environ.get("STRATEGY_AI_TIMEOUT_SECONDS", "45"))
TACTICAL_BRAVE_SEARCH_API_KEY = os.environ.get("TACTICAL_BRAVE_SEARCH_API_KEY", "").strip()
TACTICAL_YOUTUBE_API_KEY = os.environ.get("TACTICAL_YOUTUBE_API_KEY", "").strip()
TACTICAL_SEARCH_TIMEOUT_SECONDS = int(os.environ.get("TACTICAL_SEARCH_TIMEOUT_SECONDS", "15"))
