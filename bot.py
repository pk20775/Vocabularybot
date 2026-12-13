"""Точка входа Telegram-бота для изучения немецких слов."""
from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler

from telegram import MenuButtonWebApp, Update, WebAppInfo
from telegram.error import Conflict, InvalidToken, NetworkError, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

import config
import handlers
from db import Database

logger = logging.getLogger(__name__)

COMMANDS = [
    ("start", "🏠 Главное меню"),
    ("app", "🚀 Mini App"),
    ("menu", "📋 Меню"),
    ("learn", "📚 Учить слова"),
    ("quiz", "🎯 Тест"),
    ("progress", "📊 Прогресс"),
    ("add", "➕ Добавить слово"),
    ("mywords", "📖 Мои слова"),
    ("settings", "⚙️ Настройки"),
    ("help", "ℹ️ Помощь"),
    ("cancel", "↩️ Отменить действие"),
    ("skip", "⏭ Пропустить шаг"),
]


def setup_logging() -> None:
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S"
    )
    console = logging.StreamHandler(stream=sys.stdout)
    console.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    logging.basicConfig(level=logging.INFO, handlers=[console, file_handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("telegram.ext.Application").setLevel(logging.INFO)


def ensure_token() -> str | None:
    token = config.BOT_TOKEN.strip()
    if token:
        return token

    print()
    print("=" * 60)
    print("  Токен бота не найден")
    print("=" * 60)
    print("1. Открой Telegram и найди @BotFather")
    print("2. Отправь ему /newbot и придумай имя")
    print("3. Скопируй токен вида 1234567890:AA...")
    print()
    try:
        token = input("Вставь токен: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nОтменено.")
        return None

    if token.startswith("BOT_TOKEN="):
        token = token.split("=", 1)[1].strip().strip('"').strip("'")

    if not re.fullmatch(r"\d{6,12}:[A-Za-z0-9_-]{20,}", token):
        print("❌ Это не похоже на токен Telegram. Попробуй ещё раз.")
        return None

    config.save_bot_token(token)
    print(f"✅ Токен сохранён в {config.ENV_FILE}")
    print("   Файл .env не попадает в git — токен останется локально.")
    print()
    return token


async def post_init(application: Application) -> None:
    try:
        await application.bot.set_my_commands(COMMANDS)
        await application.bot.set_my_short_description(
            "Немецкие слова по уровням A1–C1: карточки, тесты и свой словарь."
        )
        await application.bot.set_my_description(
            "🇩🇪 Wortschatz — немецкие слова по уровням A1–C1.\n"
            "Карточки с интервальным повторением, тесты, прогресс "
            "и свои слова с автопереводом."
        )
        if config.webapp_ready():
            await application.bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Wortschatz",
                    web_app=WebAppInfo(url=config.WEBAPP_URL),
                )
            )
    except TelegramError as exc:
        logger.warning("Не удалось обновить описание бота: %s", exc)

    if application.job_queue is not None:
        application.job_queue.run_repeating(
            handlers.reminder_job, interval=30, first=10, name="reminders"
        )
    else:
        logger.warning("JobQueue не установлен — напоминания работать не будут.")

    try:
        me = await application.bot.get_me()
        print()
        print(f"🇩🇪 Бот @{me.username} запущен.")
        print("   Открой диалог с ботом и отправь /start.")
        print("   Остановить: Ctrl+C")
        print()
    except TelegramError:
        pass


def build_application(token: str, db: Database) -> Application:
    application = (
        Application.builder()
        .token(token)
        .post_init(post_init)
        .build()
    )
    application.bot_data["db"] = db

    application.add_handler(CommandHandler("start", handlers.cmd_start))
    application.add_handler(CommandHandler("app", handlers.cmd_app))
    application.add_handler(CommandHandler("menu", handlers.cmd_menu))
    application.add_handler(CommandHandler("help", handlers.cmd_help))
    application.add_handler(CommandHandler("cancel", handlers.cmd_cancel))
    application.add_handler(CommandHandler("skip", handlers.cmd_skip))
    application.add_handler(CommandHandler("learn", handlers.cmd_learn))
    application.add_handler(CommandHandler("quiz", handlers.cmd_quiz))
    application.add_handler(CommandHandler("progress", handlers.cmd_progress))
    application.add_handler(CommandHandler("add", handlers.cmd_add))
    application.add_handler(CommandHandler("mywords", handlers.cmd_mywords))
    application.add_handler(CommandHandler("settings", handlers.cmd_settings))

    application.add_handler(CallbackQueryHandler(handlers.on_callback))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.on_text)
    )
    application.add_error_handler(handlers.on_error)
    return application


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

    setup_logging()
    token = ensure_token()
    if not token:
        return 1

    db = Database(config.DB_PATH)
    logger.info("База данных: %s", config.DB_PATH)
    application = build_application(token, db)

    try:
        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
        )
    except InvalidToken:
        print("❌ Telegram отклонил токен. Проверь его в @BotFather и в файле .env.")
        return 1
    except Conflict:
        print("❌ Этот бот уже запущен в другом месте. Останови второй экземпляр.")
        return 1
    except NetworkError as exc:
        print(f"❌ Нет связи с Telegram: {exc}")
        print("   Проверь интернет или настройки прокси.")
        return 1
    except KeyboardInterrupt:
        pass
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
