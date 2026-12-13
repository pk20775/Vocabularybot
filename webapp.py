"""Telegram Mini App для Wortschatz: Flask API и статический интерфейс."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import json
import logging
import secrets
import threading
import time
import webbrowser
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl

from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import config
import srs
import study
import translate
from data.words import EXTRA_LABELS, LEVEL_NAMES, LEVELS, POS_LABELS
from db import Database, DuplicateWordError

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MINIAPP_DIR = STATIC_DIR / "miniapp"
WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.message = message
        self.status = status


class SessionStore:
    """Короткоживущие учебные сессии в памяти процесса."""

    def __init__(self, ttl_seconds: int):
        self.ttl = ttl_seconds
        self.items: dict[str, dict] = {}
        self.lock = threading.Lock()

    def put(self, data: dict, user_id: int) -> str:
        sid = secrets.token_urlsafe(24)
        data["_user_id"] = user_id
        with self.lock:
            self.items[sid] = {"data": data, "ts": time.time()}
        return sid

    def get(self, sid: str | None, user_id: int) -> dict | None:
        if not sid:
            return None
        with self.lock:
            entry = self.items.get(sid)
            if not entry:
                return None
            if time.time() - entry["ts"] > self.ttl:
                self.items.pop(sid, None)
                return None
            if entry["data"].get("_user_id") != user_id:
                return None
            entry["ts"] = time.time()
            return entry["data"]

    def delete(self, sid: str | None) -> None:
        if not sid:
            return
        with self.lock:
            self.items.pop(sid, None)

    def clear_user(self, user_id: int) -> None:
        with self.lock:
            for sid, entry in list(self.items.items()):
                if entry["data"].get("_user_id") == user_id:
                    self.items.pop(sid, None)


def validate_init_data(init_data: str, bot_token: str) -> dict | None:
    """Проверяет подпись Telegram WebApp initData."""
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    except ValueError:
        return None
    received_hash = pairs.pop("hash", "")
    if not received_hash:
        return None
    data_check_string = "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs))
    secret_key = hmac.new(
        b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    calculated = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        return None
    try:
        user = json.loads(pairs.get("user", "{}"))
    except (TypeError, ValueError):
        return None
    if not isinstance(user, dict) or not user.get("id"):
        return None
    return user


GUEST_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
MINIAPP_FILES = {"app.js", "style.css", "config.js", "favicon.svg"}


def guest_user(key: str) -> dict | None:
    """Гость из браузера: стабильный отрицательный id из случайного ключа.

    У Telegram id всегда положительные, поэтому с ними пересечения нет.
    Сам ключ в базе не хранится — только его хеш.
    """
    if not GUEST_KEY_RE.match(key or ""):
        return None
    digest = hashlib.sha256(("wortschatz-guest:" + key).encode("utf-8")).digest()
    return {
        "id": -(int.from_bytes(digest[:7], "big") + 1000),
        "first_name": "Гость",
        "username": "guest",
    }


def _is_local_request() -> bool:
    host = request.host.split(":", 1)[0].strip("[]")
    forwarded = (
        request.headers.get("X-Forwarded-For")
        or request.headers.get("CF-Connecting-IP")
        or request.headers.get("X-Real-IP")
    )
    return not forwarded and host in {"127.0.0.1", "localhost", "::1"}


def _public_user(user: dict) -> dict:
    return {
        "id": int(user["user_id"]),
        "first_name": user.get("first_name") or "друг",
        "username": user.get("username") or "",
        "streak": int(user["streak"]),
        "best_streak": int(user["best_streak"]),
        "xp": int(user["xp"]),
        "daily_goal": int(user["daily_goal"]),
        "new_limit": int(user["new_limit"]),
        "direction": user["direction"],
        "reminder_time": user["reminder_time"],
    }


def _word_payload(word: dict, status: str | None = None) -> dict:
    payload = {
        "id": int(word["id"]),
        "de": word["de"],
        "ru": word["ru"],
        "level": word["level"],
        "pos": word.get("pos") or "other",
        "pos_label": POS_LABELS.get(word.get("pos") or "other", ""),
        "extra": word.get("extra") or "",
        "extra_label": EXTRA_LABELS.get(word.get("pos") or "", ""),
        "example_de": word.get("example_de") or "",
        "custom": int(word.get("owner_id") or 0) != 0,
    }
    if status:
        payload["status"] = status
    return payload


def _word_status(word: dict, now: int) -> str:
    if not int(word.get("seen") or 0):
        return "new"
    due_at = word.get("due_at")
    if due_at is not None and int(due_at) <= now:
        return "due"
    if int(word.get("box") or 0) >= srs.MAX_BOX:
        return "mastered"
    return "learning"


def _card_payload(card: dict) -> dict:
    word = card["word"]
    payload = _word_payload(word)
    payload.update(
        {
            "direction": card["direction"],
            "box": int(word.get("box") or 0),
            "is_new": bool(word.get("is_new")),
        }
    )
    return payload


def _week_payload(week: list[dict]) -> list[dict]:
    today = date.today()
    return [
        {
            "day": entry["day"].isoformat(),
            "label": WEEKDAYS[entry["day"].weekday()],
            "reviews": int(entry["reviews"]),
            "correct": int(entry["correct"]),
            "is_today": entry["day"] == today,
        }
        for entry in week
    ]


def _next_due(db: Database, user_id: int) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for level in LEVELS:
        ts = db.get_next_due(user_id, level)
        if ts:
            result[level] = {"ts": ts, "label": srs.format_due(ts)}
    return result


def _new_today(db: Database, user: dict, overview: dict[str, dict]) -> tuple[int, int]:
    today = db.get_today_stats(user["user_id"])
    left = max(0, int(user["new_limit"]) - int(today["new_words"]))
    available = sum(int(item.get("new_available", 0)) for item in overview.values())
    return min(available, left), left


def _bootstrap(db: Database, user: dict) -> dict:
    overview = db.get_level_overview(user["user_id"])
    today = db.get_today_stats(user["user_id"])
    overall = db.get_overall_stats(user["user_id"])
    week = db.get_week_activity(user["user_id"])
    due_total = db.get_due_total(user["user_id"])
    new_today, new_left = _new_today(db, user, overview)
    accuracy = db.get_accuracy(user["user_id"])
    words = db.get_dictionary_words(user["user_id"])
    word_of_day = None
    if words:
        word = words[date.today().toordinal() % len(words)]
        word_of_day = _word_payload(word, _word_status(word, int(time.time())))
    return {
        "user": _public_user(user),
        "today": today,
        "overview": overview,
        "overall": overall,
        "week": _week_payload(week),
        "accuracy": accuracy,
        "due_total": due_total,
        "new_today": new_today,
        "new_left": new_left,
        "next_due": _next_due(db, user["user_id"]),
        "custom_count": db.count_custom_words(user["user_id"]),
        "total_words": overall["total"],
        "word_of_day": word_of_day,
        "level_names": LEVEL_NAMES,
        "server_time": int(time.time()),
    }


def _learn_empty(db: Database, user: dict, level: str) -> dict:
    overview = db.get_level_overview(user["user_id"])
    item = overview.get(level, {})
    today = db.get_today_stats(user["user_id"])
    new_left = max(0, int(user["new_limit"]) - int(today["new_words"]))
    next_ts = db.get_next_due(user["user_id"], level)
    if item.get("total", 0) == 0:
        reason = "На этом уровне пока нет слов."
    elif item.get("new_available", 0) and new_left == 0:
        reason = "Лимит новых слов на сегодня исчерпан."
    elif item.get("due", 0):
        reason = "Все слова на сегодня уже повторены."
    elif item.get("new_available", 0):
        reason = "Новые слова есть, но лимит на сегодня израсходован."
    else:
        reason = "Все слова уровня уже начаты. Новые появятся по расписанию."
    return {
        "empty": True,
        "level": level,
        "reason": reason,
        "due": int(item.get("due", 0)),
        "new_available": int(item.get("new_available", 0)),
        "new_left": new_left,
        "next_due": (
            {"ts": next_ts, "label": srs.format_due(next_ts)} if next_ts else None
        ),
    }


def _quiz_question(session: dict) -> dict:
    question = session["questions"][session["idx"]]
    word = question["word"]
    return {
        "index": int(session["idx"]),
        "total": len(session["questions"]),
        "level": session["level"],
        "direction": question["direction"],
        "prompt": word["de"] if question["direction"] == "de_ru" else word["ru"],
        "pos_label": POS_LABELS.get(word.get("pos") or "other", ""),
        "options": question["options"],
        "score": int(session["score"]),
        "xp": int(session["xp"]),
    }


def _learn_summary(session: dict, user: dict, due_now: int) -> dict:
    total = len(session["cards"])
    return {
        "level": session["level"],
        "total": total,
        "good": int(session["good"]),
        "hard": int(session["hard"]),
        "again": int(session["again"]),
        "xp": int(session["xp"]),
        "streak": int(user["streak"]),
        "due_now": int(due_now),
        "percent": round(int(session["good"]) / total * 100) if total else 0,
    }


def _quiz_summary(session: dict, user: dict) -> dict:
    total = len(session["questions"])
    score = int(session["score"])
    return {
        "level": session["level"],
        "total": total,
        "score": score,
        "percent": round(score / total * 100) if total else 0,
        "xp": int(session["xp"]),
        "streak": int(user["streak"]),
    }


def translate_word_sync(text: str) -> str:
    """Синхронная обёртка для Flask-маршрута."""
    return asyncio.run(translate.translate_german(text))


def create_app(
    db_path: str | Path | None = None,
    *,
    dev_mode: bool | None = None,
    dev_user_id: int | None = None,
    dev_user_name: str | None = None,
    bot_token: str | None = None,
    testing: bool = False,
    guest_mode: bool | None = None,
    cors_origins: tuple[str, ...] | list[str] | None = None,
) -> Flask:
    app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
    app.config.update(
        DB_PATH=str(db_path or config.DB_PATH),
        DEV_MODE=config.WEBAPP_DEV if dev_mode is None else bool(dev_mode),
        DEV_USER_ID=config.WEBAPP_DEV_USER_ID if dev_user_id is None else int(dev_user_id),
        DEV_USER_NAME=(
            config.WEBAPP_DEV_USER_NAME if dev_user_name is None else str(dev_user_name)
        ),
        BOT_TOKEN=config.BOT_TOKEN if bot_token is None else bot_token,
        SESSION_HOURS=config.WEBAPP_SESSION_HOURS,
        GUEST_MODE=config.WEBAPP_GUEST if guest_mode is None else bool(guest_mode),
        CORS_ORIGINS=tuple(
            config.WEBAPP_CORS_ORIGINS if cors_origins is None else cors_origins
        ),
    )
    app.json.ensure_ascii = False
    app.config["TESTING"] = testing

    startup_db = Database(app.config["DB_PATH"], seed=True)
    startup_db.close()
    sessions = SessionStore(app.config["SESSION_HOURS"] * 3600)

    @app.before_request
    def prepare_api():
        if not request.path.startswith("/api/"):
            return
        if request.method == "OPTIONS":
            return  # CORS preflight: ответ соберёт after_request
        g.db = Database(app.config["DB_PATH"], seed=False)
        init_data = request.headers.get("X-Telegram-Init-Data", "").strip()
        if init_data:
            token = app.config["BOT_TOKEN"].strip()
            if not token:
                raise ApiError(503, "Для проверки Telegram нужен BOT_TOKEN.")
            tg_user = validate_init_data(init_data, token)
            if not tg_user:
                raise ApiError(401, "Не удалось проверить данные Telegram. Открой приложение заново.")
        elif app.config["GUEST_MODE"] and request.headers.get("X-Guest-Key"):
            tg_user = guest_user(request.headers.get("X-Guest-Key", "").strip())
            if not tg_user:
                raise ApiError(401, "Некорректный гостевой ключ.")
        elif app.config["DEV_MODE"] and _is_local_request():
            tg_user = {
                "id": app.config["DEV_USER_ID"],
                "first_name": app.config["DEV_USER_NAME"],
                "username": "dev",
            }
        else:
            raise ApiError(401, "Открой приложение через Telegram.")
        g.tg_user = tg_user
        g.user = g.db.get_or_create_user(
            int(tg_user["id"]),
            str(tg_user.get("username") or ""),
            str(tg_user.get("first_name") or "друг"),
        )

    @app.teardown_request
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.after_request
    def add_cors(response):
        origin = request.headers.get("Origin", "").rstrip("/")
        if origin and origin in app.config["CORS_ORIGINS"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, X-Telegram-Init-Data, X-Session-Id, X-Guest-Key"
            )
            response.headers["Access-Control-Expose-Headers"] = "X-Session-Id"
            response.headers["Access-Control-Max-Age"] = "600"
            response.headers.add("Vary", "Origin")
        return response

    @app.after_request
    def set_sid_cookie(response):
        sid = g.get("new_sid")
        if sid:
            response.headers["X-Session-Id"] = sid
            response.set_cookie(
                "ws_sid",
                sid,
                max_age=app.config["SESSION_HOURS"] * 3600,
                httponly=True,
                samesite="Lax",
                secure=request.is_secure,
            )
        return response

    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return jsonify({"error": exc.message}), exc.status

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": exc.description}), exc.code
        return exc

    @app.errorhandler(Exception)
    def handle_unexpected(exc: Exception):
        logger.exception("Необработанная ошибка Mini App")
        if request.path.startswith("/api/"):
            return jsonify({"error": "Внутренняя ошибка сервера."}), 500
        raise exc

    def sid(create: bool = False) -> str | None:
        value = request.headers.get("X-Session-Id") or request.cookies.get("ws_sid")
        if not value and create:
            value = secrets.token_urlsafe(24)
            g.new_sid = value
        return value

    def current_session() -> dict:
        session = sessions.get(sid(), g.user["user_id"])
        if not session:
            raise ApiError(409, "Сессия устарела. Начни заново.")
        return session

    @app.get("/")
    def index():
        return send_from_directory(MINIAPP_DIR, "index.html")

    @app.get("/<name>")
    def miniapp_file(name: str):
        # Те же файлы, что и на GitHub Pages: относительные пути в index.html
        if name not in MINIAPP_FILES:
            raise ApiError(404, "Не найдено.")
        return send_from_directory(MINIAPP_DIR, name)

    @app.get("/healthz")
    def healthz():
        return jsonify({"ok": True, "time": int(time.time())})

    @app.get("/api/bootstrap")
    def bootstrap():
        return jsonify(_bootstrap(g.db, g.user))

    @app.get("/api/dictionary")
    def dictionary():
        now = int(time.time())
        words = [
            _word_payload(word, _word_status(word, now))
            for word in g.db.get_dictionary_words(g.user["user_id"])
        ]
        return jsonify(
            {
                "words": words,
                "total": len(words),
                "custom_count": sum(1 for word in words if word["custom"]),
            }
        )

    @app.post("/api/learn/start")
    def learn_start():
        payload = request.get_json(silent=True) or {}
        level = str(payload.get("level", "")).upper()
        if level not in LEVELS:
            raise ApiError(400, "Неизвестный уровень.")
        session = study.build_learn_session(g.db, g.user, level)
        if not session:
            return jsonify(_learn_empty(g.db, g.user, level))
        session_id = sessions.put(session, g.user["user_id"])
        g.new_sid = session_id
        return jsonify(
            {
                "session_id": session_id,
                "level": level,
                "total": len(session["cards"]),
                "index": 0,
                "xp": 0,
                "card": _card_payload(session["cards"][0]),
            }
        )

    @app.post("/api/learn/rate")
    def learn_rate():
        payload = request.get_json(silent=True) or {}
        try:
            rating = int(payload.get("rating"))
        except (TypeError, ValueError):
            raise ApiError(400, "Некорректная оценка.")
        if rating not in (0, 1, 2):
            raise ApiError(400, "Некорректная оценка.")
        session = current_session()
        if session.get("type") != "learn":
            raise ApiError(409, "Сейчас идёт другая сессия.")
        if session["idx"] >= len(session["cards"]):
            raise ApiError(409, "Сессия уже завершена.")
        card = session["cards"][session["idx"]]
        result = g.db.record_learning(g.user["user_id"], card["word"]["id"], rating)
        session["xp"] += int(result["xp_gain"])
        if rating == 2:
            session["good"] += 1
        elif rating == 1:
            session["hard"] += 1
        else:
            session["again"] += 1
        session["idx"] += 1

        if session["idx"] < len(session["cards"]):
            return jsonify(
                {
                    "done": False,
                    "xp_gain": int(result["xp_gain"]),
                    "xp": int(session["xp"]),
                    "index": int(session["idx"]),
                    "total": len(session["cards"]),
                    "card": _card_payload(session["cards"][session["idx"]]),
                }
            )

        sessions.delete(sid())
        fresh_user = g.db.get_user(g.user["user_id"]) or g.user
        due_now = g.db.get_due_total(g.user["user_id"])
        return jsonify(
            {
                "done": True,
                "xp_gain": int(result["xp_gain"]),
                "summary": _learn_summary(session, fresh_user, due_now),
            }
        )

    @app.post("/api/quiz/start")
    def quiz_start():
        payload = request.get_json(silent=True) or {}
        level = str(payload.get("level", "")).upper()
        if level not in LEVELS:
            raise ApiError(400, "Неизвестный уровень.")
        session = study.build_quiz_session(g.db, g.user, level)
        if not session:
            raise ApiError(422, "Для теста нужно хотя бы 4 слова на уровне.")
        session_id = sessions.put(session, g.user["user_id"])
        g.new_sid = session_id
        return jsonify({"session_id": session_id, "question": _quiz_question(session)})

    @app.post("/api/quiz/answer")
    def quiz_answer():
        payload = request.get_json(silent=True) or {}
        try:
            option = int(payload.get("option"))
        except (TypeError, ValueError):
            raise ApiError(400, "Некорректный вариант.")
        session = current_session()
        if session.get("type") != "quiz":
            raise ApiError(409, "Сейчас идёт другая сессия.")
        if session.get("answered"):
            raise ApiError(409, "Ответ уже принят.")
        question = session["questions"][session["idx"]]
        if option < 0 or option >= len(question["options"]):
            raise ApiError(400, "Некорректный вариант.")
        is_correct = option == question["correct"]
        xp_gain = g.db.record_quiz(
            g.user["user_id"], question["word"]["id"], is_correct
        )
        if is_correct:
            session["score"] += 1
        session["xp"] += int(xp_gain)
        session["answered"] = True
        session["chosen"] = option
        session["last_correct"] = is_correct
        last = session["idx"] + 1 >= len(session["questions"])
        return jsonify(
            {
                "correct": is_correct,
                "chosen": option,
                "correct_index": int(question["correct"]),
                "chosen_answer": question["options"][option],
                "correct_answer": question["options"][question["correct"]],
                "xp_gain": int(xp_gain),
                "score": int(session["score"]),
                "xp": int(session["xp"]),
                "index": int(session["idx"]),
                "total": len(session["questions"]),
                "last": last,
                "word": _word_payload(question["word"]),
            }
        )

    @app.post("/api/quiz/next")
    def quiz_next():
        session = current_session()
        if session.get("type") != "quiz":
            raise ApiError(409, "Сейчас идёт другая сессия.")
        if not session.get("answered"):
            raise ApiError(409, "Сначала ответь на вопрос.")
        session["idx"] += 1
        session["answered"] = False
        session["chosen"] = None
        session["last_correct"] = None
        if session["idx"] >= len(session["questions"]):
            sessions.delete(sid())
            fresh_user = g.db.get_user(g.user["user_id"]) or g.user
            return jsonify({"done": True, "summary": _quiz_summary(session, fresh_user)})
        return jsonify({"done": False, "question": _quiz_question(session)})

    @app.post("/api/session/clear")
    def session_clear():
        sessions.delete(sid())
        return jsonify({"ok": True})

    @app.post("/api/translate")
    def translate_word():
        payload = request.get_json(silent=True) or {}
        raw = str(payload.get("text", ""))[:80]
        de = translate.prepare_word(raw)
        if not de:
            raise ApiError(400, "Не похоже на немецкое слово.")
        duplicate = g.db.find_word(g.user["user_id"], de)
        if duplicate:
            return jsonify(
                {
                    "de": de,
                    "duplicate": _word_payload(duplicate),
                    "pos": duplicate.get("pos") or translate.guess_pos(de),
                }
            )
        article, base = translate.split_article(de)
        query = base if article else de
        pos = translate.guess_pos(de)
        try:
            ru = translate_word_sync(query)
        except translate.TranslationError:
            return jsonify(
                {
                    "de": de,
                    "ru": "",
                    "pos": pos,
                    "error": "Не удалось получить перевод. Введи его вручную.",
                }
            )
        return jsonify({"de": de, "ru": ru, "pos": pos, "article": article or ""})

    @app.post("/api/words")
    def add_word():
        payload = request.get_json(silent=True) or {}
        de = translate.prepare_word(str(payload.get("de", "")))
        if not de:
            raise ApiError(400, "Не похоже на немецкое слово.")
        ru = str(payload.get("ru", "")).strip()
        if not ru or len(ru) > 200:
            raise ApiError(400, "Перевод должен быть от 1 до 200 символов.")
        level = str(payload.get("level", "")).upper()
        if level not in LEVELS:
            raise ApiError(400, "Выбери уровень A1–C1.")
        duplicate = g.db.find_word(g.user["user_id"], de)
        if duplicate:
            return (
                jsonify(
                    {
                        "error": "Такое слово уже есть.",
                        "duplicate": _word_payload(duplicate),
                    }
                ),
                409,
            )
        pos = str(payload.get("pos") or translate.guess_pos(de))
        if pos not in POS_LABELS:
            pos = "other"
        extra = str(payload.get("extra", ""))[:200].strip()
        example = str(payload.get("example_de", ""))[:300].strip()
        try:
            word = g.db.add_custom_word(
                g.user["user_id"], level, de, ru, pos=pos, extra=extra, example_de=example
            )
        except DuplicateWordError:
            duplicate = g.db.find_word(g.user["user_id"], de)
            return (
                jsonify(
                    {
                        "error": "Такое слово уже есть.",
                        "duplicate": _word_payload(duplicate) if duplicate else None,
                    }
                ),
                409,
            )
        return jsonify(
            {
                "word": _word_payload(word),
                "custom_count": g.db.count_custom_words(g.user["user_id"]),
            }
        ), 201

    @app.delete("/api/words/<int:word_id>")
    def delete_word(word_id: int):
        deleted = g.db.delete_custom_word(g.user["user_id"], word_id)
        if not deleted:
            raise ApiError(404, "Слово не найдено.")
        return jsonify(
            {
                "ok": True,
                "custom_count": g.db.count_custom_words(g.user["user_id"]),
            }
        )

    @app.post("/api/settings")
    def update_settings():
        payload = request.get_json(silent=True) or {}
        updates: dict[str, object] = {}
        if "daily_goal" in payload:
            try:
                goal = int(payload["daily_goal"])
            except (TypeError, ValueError):
                raise ApiError(400, "Некорректная цель.")
            if goal not in {10, 20, 30, 50}:
                raise ApiError(400, "Некорректная цель.")
            updates["daily_goal"] = goal
        if "new_limit" in payload:
            try:
                limit = int(payload["new_limit"])
            except (TypeError, ValueError):
                raise ApiError(400, "Некорректный лимит.")
            if limit not in {3, 5, 10}:
                raise ApiError(400, "Некорректный лимит.")
            updates["new_limit"] = limit
        if "direction" in payload:
            direction = str(payload["direction"])
            if direction not in {"de_ru", "ru_de", "mix"}:
                raise ApiError(400, "Некорректное направление.")
            updates["direction"] = direction
        if "reminder_time" in payload:
            raw = payload["reminder_time"]
            if raw in (None, "", "off"):
                updates["reminder_time"] = None
            else:
                value = str(raw)
                try:
                    hours, minutes = value.split(":", 1)
                    valid = (
                        len(hours) == 2
                        and len(minutes) == 2
                        and 0 <= int(hours) <= 23
                        and 0 <= int(minutes) <= 59
                    )
                except (ValueError, TypeError):
                    valid = False
                if not valid:
                    raise ApiError(400, "Некорректное время напоминания.")
                updates["reminder_time"] = value
        for field, value in updates.items():
            g.db.update_setting(g.user["user_id"], field, value)
        fresh = g.db.get_user(g.user["user_id"]) or g.user
        return jsonify({"ok": True, "user": _public_user(fresh)})

    @app.post("/api/reset")
    def reset_progress():
        sessions.clear_user(g.user["user_id"])
        g.db.reset_progress(g.user["user_id"])
        fresh = g.db.get_user(g.user["user_id"]) or g.user
        return jsonify({"ok": True, "bootstrap": _bootstrap(g.db, fresh)})

    return app


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    logging.getLogger("waitress").setLevel(logging.INFO)
    app = create_app()
    local_url = f"http://127.0.0.1:{config.WEBAPP_PORT}/"
    print()
    print("=" * 62)
    print("  Wortschatz Mini App")
    print("=" * 62)
    print(f"  Локально: {local_url}")
    if config.WEBAPP_URL:
        print(f"  Telegram: {config.WEBAPP_URL}")
    else:
        print("  Telegram: укажи HTTPS-адрес в WEBAPP_URL (см. README)")
    print("  Остановить: Ctrl+C")
    print()
    if config.WEBAPP_AUTO_OPEN:
        threading.Timer(0.8, lambda: webbrowser.open(local_url)).start()
    from waitress import serve

    serve(app, host=config.WEBAPP_HOST, port=config.WEBAPP_PORT, threads=8)


if __name__ == "__main__":
    main()
