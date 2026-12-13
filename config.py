"""Загрузка настроек бота из .env и значения по умолчанию."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

DEFAULT_DAILY_GOAL = 20
DEFAULT_NEW_LIMIT = 5
SESSION_SIZE = 10


def load_env(path: Path = ENV_FILE) -> None:
    """Простой парсер .env без внешних зависимостей."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


load_env()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
_db_value = os.getenv("DB_PATH", "").strip()
DB_PATH = Path(_db_value) if _db_value else BASE_DIR / "data" / "bot.sqlite3"
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

LOG_FILE = BASE_DIR / "bot.log"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", ""}


# --- Telegram Mini App ---
WEBAPP_START = _env_flag("WEBAPP_START", True)
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "127.0.0.1").strip() or "127.0.0.1"
WEBAPP_PORT = _env_int("WEBAPP_PORT", _env_int("PORT", 8000))
WEBAPP_AUTO_OPEN = _env_flag("WEBAPP_AUTO_OPEN", True)
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
WEBAPP_DEV = _env_flag("WEBAPP_DEV", True)
WEBAPP_DEV_USER_ID = _env_int("WEBAPP_DEV_USER_ID", -1)
WEBAPP_DEV_USER_NAME = os.getenv("WEBAPP_DEV_USER_NAME", "Гость").strip() or "Гость"
WEBAPP_SESSION_HOURS = max(1, _env_int("WEBAPP_SESSION_HOURS", 6))
# Сайт на GitHub Pages: адреса, которым разрешено ходить в API (через запятую),
# и вход «гостем» для обычного браузера вне Telegram.
WEBAPP_CORS_ORIGINS = tuple(
    item.strip().rstrip("/")
    for item in os.getenv("WEBAPP_CORS_ORIGINS", "").split(",")
    if item.strip()
)
WEBAPP_GUEST = _env_flag("WEBAPP_GUEST", False)


def webapp_ready() -> bool:
    """Telegram открывает Mini App только по HTTPS-адресу."""
    return WEBAPP_URL.startswith("https://")


def save_bot_token(token: str) -> None:
    """Сохраняет токен в .env, не затирая остальные настройки."""
    lines: list[str] = []
    if ENV_FILE.exists():
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()

    replaced = False
    for index, line in enumerate(lines):
        if line.strip().startswith("BOT_TOKEN") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key == "BOT_TOKEN":
                lines[index] = f"BOT_TOKEN={token}"
                replaced = True
                break

    if not replaced:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"BOT_TOKEN={token}")

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
