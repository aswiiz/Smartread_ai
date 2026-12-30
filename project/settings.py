import os
from pathlib import Path
from urllib.parse import urlparse
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

_env = BASE_DIR / ".env"
if _env.exists():
    for line in _env.read_text(encoding="utf-8-sig").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

def env(name, default=""):
    return os.environ.get(name) or default

def env_bool(name, default=False):
    return env(name, "1" if default else "0").lower() in ("1", "true", "yes")

def env_list(name, default=""):
    return [x.strip() for x in env(name, default).split(",") if x.strip()]

DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY (copy .env.example to .env).")
    SECRET_KEY = "dev-only-insecure-key"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
_render_host = env("RENDER_EXTERNAL_HOSTNAME")
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)

CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    "https://qctf7xwd-8000.inc1.devtunnels.ms",
)
_render_url = env("RENDER_EXTERNAL_URL")
if _render_url and _render_url not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(_render_url)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "channels",
    "app.accounts", "app.reading_sessions", "app.camera", "app.reader",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "project.urls"
ASGI_APPLICATION = "project.asgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "app" / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "app.reader.context.ai",
    ]},
}]
_database_url = env("DATABASE_URL")
if env("DB_NAME"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "NAME": env("DB_NAME"),
        "USER": env("DB_USER"), "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", "localhost"), "PORT": env("DB_PORT", "5432"),
    }}
elif _database_url:
    _parsed_db = urlparse(_database_url)
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _parsed_db.path.lstrip("/"),
        "USER": _parsed_db.username or "",
        "PASSWORD": _parsed_db.password or "",
        "HOST": _parsed_db.hostname or "localhost",
        "PORT": str(_parsed_db.port or 5432),
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {"timeout": 20},
    }}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{n}"} for n in (
        "UserAttributeSimilarityValidator", "MinimumLengthValidator",
        "CommonPasswordValidator", "NumericPasswordValidator")
]
USE_TZ = True
TIME_ZONE = "Asia/Kolkata"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "app" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"  # deliberately not exposed by any URL
CSRF_FAILURE_VIEW = "app.reader.http.csrf_failure"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1_000_000

CAMERA_INDEX = int(env("CAMERA_INDEX", "0"))
CAMERA_WIDTH = int(env("CAMERA_WIDTH", "1280"))
CAMERA_HEIGHT = int(env("CAMERA_HEIGHT", "720"))
AUTO_LANGUAGE = env_bool("AUTO_LANGUAGE", True)  # nobody has to pick a language
BLUR_THRESHOLD = float(env("BLUR_THRESHOLD", "40"))
MJPEG_FPS = 10
MJPEG_MAX_CLIENTS = 4

AI_MODE = env("AI_MODE", "hybrid")
if AI_MODE not in ("mock", "cloud", "local", "hybrid"):
    raise ImproperlyConfigured("AI_MODE must be mock, cloud, local or hybrid")
OCR_LANGUAGES = env_list("OCR_LANGUAGES", "en,ml,hi")
EASYOCR_ENABLED = env_bool("EASYOCR_ENABLED", True)
EASYOCR_DOWNLOAD = env_bool("EASYOCR_DOWNLOAD", False)
TESSERACT_ENABLED = env_bool("TESSERACT_ENABLED", True)
CLOUD_OCR_ENABLED = env_bool("CLOUD_OCR_ENABLED", False)
CLOUD_OCR_FALLBACK = env_bool("CLOUD_OCR_FALLBACK", True)
OCR_CONFIDENCE_THRESHOLD = float(env("OCR_CONFIDENCE_THRESHOLD", "0.75"))
TESSERACT_CMD = env("TESSERACT_CMD", r"C:\Program Files\Tesseract-OCR\tesseract.exe" if os.name == "nt" else "tesseract")
OCR_TIMEOUT = int(env("OCR_TIMEOUT", "60"))
OCR_PROVIDERS = env_list("OCR_PROVIDERS", "gemini,openai,huggingface")
AI_KEYS = {"gemini": env("GEMINI_API_KEY"), "openai": env("OPENAI_API_KEY"),
           "huggingface": env("HF_TOKEN")}
AI_MODELS = {"gemini": env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
             "openai": env("OPENAI_MODEL", "gpt-6-luna"),
             "huggingface": env("HF_MODEL", "Qwen/Qwen3-VL-8B-Instruct")}
AI_TIMEOUT = int(env("AI_TIMEOUT", "45"))

AI_FEEDBACK_ENABLED = env_bool("AI_FEEDBACK_ENABLED", True)
AI_FEEDBACK_PROVIDERS = env_list("AI_FEEDBACK_PROVIDERS", ",".join(OCR_PROVIDERS))
AI_FEEDBACK_TIMEOUT = float(env("AI_FEEDBACK_TIMEOUT", "5"))
AI_FEEDBACK_TTS = env_bool("AI_FEEDBACK_TTS", True)

TTS_PROVIDERS = env_list("TTS_PROVIDERS", "edge-tts,indic,sarvam")  # tried in this order
INDIC_TTS_DIR = Path(env("INDIC_TTS_DIR", str(BASE_DIR / "app" / "models" / "indic")))
INDIC_SPEAKER = env("INDIC_SPEAKER", "female")
SARVAM_API_KEY = env("SARVAM_API_KEY")
SARVAM_MODEL = env("SARVAM_MODEL", "bulbul:v3")
SARVAM_SPEAKER = env("SARVAM_SPEAKER", "priya")
SARVAM_DAILY_CHAR_LIMIT = int(env("SARVAM_DAILY_CHAR_LIMIT", "2000"))
TTS_VOICES = {"en": env("VOICE_EN", "en-IN-NeerjaNeural"),
              "ml": env("VOICE_ML", "ml-IN-SobhanaNeural"),
              "hi": env("VOICE_HI", "hi-IN-SwaraNeural")}
TTS_TIMEOUT = int(env("TTS_TIMEOUT", "120"))
TTS_OFFLINE_FALLBACK = env_bool("TTS_OFFLINE_FALLBACK")
TTS_OFFLINE_VERIFIED_LANGUAGES = env_list("TTS_OFFLINE_VERIFIED_LANGUAGES")
AUDIO_EXPIRY_SECONDS = int(env("AUDIO_EXPIRY_SECONDS", "900"))

UPLOAD_MAX_BYTES = 8 * 1024 * 1024
UPLOAD_MAX_PIXELS = 25_000_000
TEXT_MAX_CHARS = 5000

LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "root": {"handlers": ["console"], "level": "INFO"}}

KEEP_ALIVE_ENABLED = env_bool("KEEP_ALIVE_ENABLED", bool(_render_url))
KEEP_ALIVE_INTERVAL = max(60, int(env("KEEP_ALIVE_INTERVAL", "600")))
KEEP_ALIVE_URL = env("KEEP_ALIVE_URL", f"{_render_url.rstrip('/')}/healthz/" if _render_url else "")
