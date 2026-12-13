"""Запуск Telegram-бота и локального сервера Mini App одной командой."""
from __future__ import annotations

import logging
import threading
import webbrowser

import config

logger = logging.getLogger(__name__)


def start_webapp() -> None:
    """Поднимает waitress в фоновом потоке; бот работает даже при ошибке."""
    if not config.WEBAPP_START:
        return
    try:
        from waitress import serve

        from webapp import create_app
    except ImportError as exc:
        logger.warning(
            "Mini App не запущен: %s. Установи зависимости: pip install -r requirements.txt",
            exc,
        )
        return

    app = create_app()
    local_url = f"http://127.0.0.1:{config.WEBAPP_PORT}/"
    print()
    print("=" * 62)
    print("  Wortschatz Mini App")
    print("=" * 62)
    print(f"  Локально: {local_url}")
    if config.webapp_ready():
        print(f"  Telegram: {config.WEBAPP_URL}")
    else:
        print("  Telegram: добавь HTTPS-адрес в WEBAPP_URL (см. README)")
    print("=" * 62)
    print()

    def serve_app() -> None:
        try:
            serve(app, host=config.WEBAPP_HOST, port=config.WEBAPP_PORT, threads=8)
        except Exception as exc:  # noqa: BLE001 — сервер не должен ронять бота
            logger.warning("Сервер Mini App остановлен: %s", exc)

    threading.Thread(target=serve_app, name="wortschatz-webapp", daemon=True).start()

    if config.WEBAPP_AUTO_OPEN:
        threading.Timer(0.9, lambda: webbrowser.open(local_url)).start()


def main() -> int:
    start_webapp()
    import bot

    return bot.main()


if __name__ == "__main__":
    raise SystemExit(main())
