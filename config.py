import logging
import os
import secrets

from dotenv import load_dotenv

load_dotenv()

_logger = logging.getLogger(__name__)

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

_raw_db_path = os.getenv("DATABASE_PATH", os.path.join("database", "resq.db"))
DB_PATH = (
    _raw_db_path
    if os.path.isabs(_raw_db_path)
    else os.path.join(BASE_DIR, _raw_db_path)
)


def _resolve_secret_key(flask_env: str) -> str:
    env_secret = os.getenv("SECRET_KEY", "").strip()
    if env_secret and env_secret != "change-this-to-a-secure-random-secret-key":
        return env_secret
    if flask_env == "production":
        _logger.warning(
            "SECRET_KEY is not configured; generating an ephemeral random key. "
            "Set SECRET_KEY in environment variables for persistent sessions across restarts/workers."
        )
    return secrets.token_hex(32)


def _parse_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _parse_int(value: str, default: int) -> int:
    try:
        parsed = int(value)
        return parsed if parsed > 0 else default
    except (TypeError, ValueError):
        return default


def _normalize_database_url(raw_url: str) -> str:
    cleaned = (raw_url or "").strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://"):]
    return cleaned


_FLASK_ENV = os.getenv("FLASK_ENV", "production").strip().lower()


class Config:
    BASE_DIR = BASE_DIR
    DB_PATH = DB_PATH
    DATABASE = DB_PATH
    DATABASE_URL = _normalize_database_url(os.getenv("DATABASE_URL", ""))

    FLASK_ENV = _FLASK_ENV
    DEBUG = False
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    SECRET_KEY = _resolve_secret_key(_FLASK_ENV)

    # AI Provider (Google Gemini)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    GEMINI_TIMEOUT_MS = _parse_int(os.getenv("GEMINI_TIMEOUT_MS", "25000"), 25000)

    # Weather & External Disaster Feeds
    OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
    WEATHER_PROVIDER = os.getenv("WEATHER_PROVIDER", "auto").strip().lower()
    DISASTER_FEEDS_ENABLED = _parse_bool(os.getenv("DISASTER_FEEDS_ENABLED", "true"), True)

    # Upload & Payload Limits (12 MB default; images strictly capped at 10 MB)
    MAX_CONTENT_LENGTH = _parse_int(os.getenv("MAX_CONTENT_LENGTH", str(12 * 1024 * 1024)), 12 * 1024 * 1024)

    # CORS (empty = same-origin only)
    CORS_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]

    # Security & Middleware Flags
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax").strip() or "Lax"
    SESSION_COOKIE_SECURE = _parse_bool(os.getenv("SESSION_COOKIE_SECURE", "false"), False)
    CSRF_ENABLED = True
    RATELIMIT_ENABLED = True
