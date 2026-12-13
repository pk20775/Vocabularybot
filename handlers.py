"""Обработчики Telegram-бота."""
from __future__ import annotations

import logging
import math
import re
from datetime import datetime
from html import escape as esc

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import ContextTypes

import config
import keyboards as kb
import srs
import study
import translate
import ui
from data.words import LEVELS
from db import Database, DuplicateWordError

logger = logging.getLogger(__name__)
HTML = ParseMode.HTML
PER_PAGE = 6


# ---------------------------------------------------------------- helpers

def get_db(context: ContextTypes.DEFAULT_TYPE) -> Database:
    return context.bot_data["db"]


def current_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> dict:
    tg_user = update.effective_user
    assert tg_user is not None
    return get_db(context).get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)


async def render(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    markup: InlineKeyboardMarkup | None = None,
):
    """Редактирует сообщение с кнопкой, если оно есть, иначе отправляет новое."""
    query = update.callback_query
    if query and query.message:
        try:
            await query.edit_message_text(text, parse_mode=HTML, reply_markup=markup)
            return query.message
        except BadRequest as exc:
            if "not modified" in str(exc).lower():
                return query.message
            logger.warning("Не удалось отредактировать сообщение: %s", exc)
    try:
        return await context.bot.send_message(
            update.effective_chat.id, text, parse_mode=HTML, reply_markup=markup
        )
    except TelegramError as exc:
        logger.warning("Не удалось отправить сообщение: %s", exc)
        return None


async def render_add(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
    markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Редактирует сообщение текущего сценария добавления слова."""
    add = context.user_data.get("add") or {}
    chat_id = update.effective_chat.id
    message_id = add.get("ui_message_id")
    if message_id:
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode=HTML,
                reply_markup=markup,
            )
            return
        except BadRequest as exc:
            if "not modified" in str(exc).lower():
                return
            logger.debug("Не удалось изменить сообщение добавления: %s", exc)
    message = await context.bot.send_message(chat_id, text, parse_mode=HTML, reply_markup=markup)
    add["ui_message_id"] = message.message_id
    context.user_data["add"] = add


def main_menu_parts(db: Database, user: dict) -> tuple[str, InlineKeyboardMarkup]:
    overview = db.get_level_overview(user["user_id"])
    today = db.get_today_stats(user["user_id"])
    return ui.main_menu_text(user, overview, today), kb.main_menu_kb()


async def show_main_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE, prefix: str = ""
) -> None:
    user = current_user(update, context)
    text, markup = main_menu_parts(get_db(context), user)
    if prefix:
        text = f"{prefix}\n\n{text}"
    await render(update, context, text, markup)


# ---------------------------------------------------------------- команды

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    text, markup = main_menu_parts(get_db(context), user)
    await update.message.reply_text(text, parse_mode=HTML, reply_markup=markup)


async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_main_menu(update, context)


async def cmd_app(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    if not update.message:
        return
    if config.webapp_ready():
        text = ui.mini_app_text()
        markup = kb.mini_app_kb()
    else:
        text = ui.mini_app_setup_text()
        markup = kb.menu_only_kb()
    await update.message.reply_text(text, parse_mode=HTML, reply_markup=markup)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    await render(update, context, ui.help_text(), kb.help_kb())


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    await show_main_menu(update, context, prefix="↩️ <b>Действие отменено.</b>")


async def cmd_skip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    add = context.user_data.get("add")
    if add and add.get("state") == "example":
        await finalize_add(update, context)
    else:
        await update.message.reply_text(
            "⏭ <b>Пропускать нечего</b>\n\nСейчас нет шага, который можно пропустить.",
            parse_mode=HTML,
        )


async def show_learn_levels(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    db = get_db(context)
    overview = db.get_level_overview(user["user_id"])
    today = db.get_today_stats(user["user_id"])
    await render(
        update,
        context,
        ui.level_picker_text("learn", overview, today, user),
        kb.level_picker_kb("learn", overview, "learn"),
    )


async def show_quiz_levels(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    db = get_db(context)
    overview = db.get_level_overview(user["user_id"])
    today = db.get_today_stats(user["user_id"])
    await render(
        update,
        context,
        ui.level_picker_text("quiz", overview, today, user),
        kb.level_picker_kb("quiz", overview, "quiz"),
    )


async def cmd_learn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_learn_levels(update, context)


async def cmd_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_quiz_levels(update, context)


async def cmd_progress(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_progress(update, context)


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("session", None)
    if context.args:
        await process_add_word(update, context, " ".join(context.args))
    else:
        await start_add_prompt(update, context)


async def cmd_mywords(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_my_words(update, context, page=0)


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_settings(update, context)


# ---------------------------------------------------------------- обучение

def empty_learn_text(db: Database, user: dict, level: str) -> str:
    overview = db.get_level_overview(user["user_id"])
    item = overview.get(level, {})
    today = db.get_today_stats(user["user_id"])
    new_left = max(0, int(user["new_limit"]) - int(today["new_words"]))
    next_due = db.get_next_due(user["user_id"], level)
    parts = [f"🌿 <b>{level}</b> · пока нечего повторять", ui.RULE, ""]
    if item.get("new_available", 0) and new_left == 0:
        parts.append(
            f"Лимит новых слов на сегодня исчерпан: <b>{user['new_limit']}</b>. "
            "Его можно увеличить в настройках."
        )
    elif item.get("due", 0):
        parts.append("Все слова на сегодня уже повторены.")
    elif item.get("new_available", 0):
        parts.append("Свободные новые слова есть, но лимит на сегодня уже израсходован.")
    else:
        parts.append("Все слова уровня уже начаты. Новые появятся по расписанию.")
    if next_due:
        parts.append(f"\n⏰ Следующее повторение: <b>{esc(srs.format_due(next_due))}</b>")
    parts.append("\n<i>Можно пройти тест или изменить настройки.</i>")
    return "\n".join(parts)


def empty_learn_kb(level: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Пройти тест", callback_data=f"quiz:{level}")],
        [
            InlineKeyboardButton("⚙️ Настройки", callback_data="menu:settings"),
            InlineKeyboardButton("🏠 В меню", callback_data="menu:main"),
        ],
    ])


async def start_learn(update: Update, context: ContextTypes.DEFAULT_TYPE, level: str) -> None:
    if level not in LEVELS:
        return
    context.user_data.pop("add", None)
    user = current_user(update, context)
    db = get_db(context)
    session = study.build_learn_session(db, user, level)
    if not session:
        await render(update, context, empty_learn_text(db, user, level), empty_learn_kb(level))
        return

    context.user_data["session"] = session
    await render(update, context, ui.learn_question_text(session), kb.card_question_kb())


async def handle_card_reveal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = context.user_data.get("session")
    if not session or session.get("type") != "learn":
        await render(update, context, ui.stale_session_text(), kb.stale_kb())
        return
    session["revealed"] = True
    await render(update, context, ui.learn_answer_text(session), kb.card_answer_kb())


async def handle_rate(update: Update, context: ContextTypes.DEFAULT_TYPE, rating: int) -> None:
    session = context.user_data.get("session")
    if not session or session.get("type") != "learn":
        await render(update, context, ui.stale_session_text(), kb.stale_kb())
        return
    if not session.get("revealed"):
        return
    if rating not in (0, 1, 2):
        return

    user = current_user(update, context)
    db = get_db(context)
    card = session["cards"][session["idx"]]
    result = db.record_learning(user["user_id"], card["word"]["id"], rating)
    session["xp"] += result["xp_gain"]
    if rating == 2:
        session["good"] += 1
    elif rating == 1:
        session["hard"] += 1
    else:
        session["again"] += 1

    session["idx"] += 1
    session["revealed"] = False

    if session["idx"] < len(session["cards"]):
        await render(update, context, ui.learn_question_text(session), kb.card_question_kb())
        return

    fresh_user = db.get_user(user["user_id"]) or user
    due_now = db.get_due_total(user["user_id"])
    text = ui.learn_summary_text(session, fresh_user, due_now)
    context.user_data.pop("session", None)
    await render(update, context, text, kb.learn_summary_kb(session["level"]))


# ---------------------------------------------------------------- тест

async def start_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE, level: str) -> None:
    if level not in LEVELS:
        return
    context.user_data.pop("add", None)
    user = current_user(update, context)
    db = get_db(context)
    session = study.build_quiz_session(db, user, level)
    if not session:
        await render(
            update,
            context,
            f"🎯 <b>Для теста мало слов</b>\n{ui.RULE}\n\n"
            "На уровне нужно хотя бы <b>4 слова</b>, чтобы собрать варианты ответов.",
            kb.menu_only_kb(),
        )
        return
    context.user_data["session"] = session
    await render(
        update,
        context,
        ui.quiz_question_text(session),
        kb.quiz_question_kb(session["questions"][0]["options"]),
    )


async def handle_quiz_answer(
    update: Update, context: ContextTypes.DEFAULT_TYPE, option: int
) -> None:
    session = context.user_data.get("session")
    if not session or session.get("type") != "quiz":
        await render(update, context, ui.stale_session_text(), kb.stale_kb())
        return
    if session.get("answered"):
        return
    question = session["questions"][session["idx"]]
    if option < 0 or option >= len(question["options"]):
        return

    is_correct = option == question["correct"]
    session["chosen"] = option
    session["last_correct"] = is_correct
    user = current_user(update, context)
    xp_gain = get_db(context).record_quiz(user["user_id"], question["word"]["id"], is_correct)
    if is_correct:
        session["score"] += 1
    session["xp"] += xp_gain
    session["answered"] = True
    last = session["idx"] + 1 >= len(session["questions"])
    await render(
        update,
        context,
        ui.quiz_answer_text(session, is_correct, xp_gain),
        kb.quiz_answered_kb(last),
    )


async def handle_quiz_next(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = context.user_data.get("session")
    if not session or session.get("type") != "quiz":
        await render(update, context, ui.stale_session_text(), kb.stale_kb())
        return
    if not session.get("answered"):
        return
    session["idx"] += 1
    session["answered"] = False
    if session["idx"] >= len(session["questions"]):
        text = ui.quiz_summary_text(session)
        context.user_data.pop("session", None)
        await render(update, context, text, kb.quiz_summary_kb(session["level"]))
        return
    question = session["questions"][session["idx"]]
    await render(
        update,
        context,
        ui.quiz_question_text(session),
        kb.quiz_question_kb(question["options"]),
    )


# ---------------------------------------------------------------- прогресс

async def show_progress(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    db = get_db(context)
    overview = db.get_level_overview(user["user_id"])
    today = db.get_today_stats(user["user_id"])
    accuracy = db.get_accuracy(user["user_id"])
    week = db.get_week_activity(user["user_id"])
    overall = db.get_overall_stats(user["user_id"])
    await render(
        update,
        context,
        ui.progress_text(user, overview, today, accuracy, week, overall),
        kb.progress_kb(),
    )


# ---------------------------------------------------------------- добавление слов

async def start_add_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop("session", None)
    add = {"state": "word", "ui_message_id": None}
    context.user_data["add"] = add
    message = await render(update, context, ui.add_prompt_text(), kb.add_cancel_kb())
    if message:
        add["ui_message_id"] = message.message_id


async def process_add_word(
    update: Update, context: ContextTypes.DEFAULT_TYPE, raw_text: str
) -> None:
    previous = context.user_data.get("add") or {}
    add = {"state": "word", "ui_message_id": previous.get("ui_message_id")}
    context.user_data["add"] = add

    de = translate.prepare_word(raw_text)
    if not de:
        await render_add(update, context, ui.add_invalid_text(), kb.add_cancel_kb())
        return

    article, base = translate.split_article(de)

    add["de"] = de
    add["pos"] = translate.guess_pos(de)
    add["extra"] = ""

    db = get_db(context)
    user = current_user(update, context)
    duplicate = db.find_word(user["user_id"], de)
    if duplicate:
        await render_add(
            update, context, ui.add_duplicate_text(duplicate), kb.add_duplicate_kb()
        )
        context.user_data.pop("add", None)
        return

    add["state"] = "translating"
    await render_add(update, context, ui.translating_text(), None)

    query_text = base if article else de
    try:
        translation = await translate.translate_german(query_text)
    except translate.TranslationError:
        add["state"] = "correction"
        await render_add(update, context, ui.add_translation_failed_text(), kb.add_cancel_kb())
        return

    add["ru"] = translation
    add["state"] = "confirm"
    await render_add(update, context, ui.add_confirm_text(add), kb.add_confirm_kb())


async def handle_add_correction(
    update: Update, context: ContextTypes.DEFAULT_TYPE, text: str
) -> None:
    add = context.user_data.get("add")
    if not add:
        return
    translation = re.sub(r"\s+", " ", text).strip()
    if not translation or len(translation) > 200:
        await render_add(
            update,
            context,
            "✏️ <b>Перевод не подходит</b>\n\n"
            "Нужно от 1 до 200 символов. Напиши ещё раз:",
            kb.add_cancel_kb(),
        )
        return
    add["ru"] = translation
    add["state"] = "confirm"
    await render_add(update, context, ui.add_confirm_text(add), kb.add_confirm_kb())


async def finalize_add(
    update: Update, context: ContextTypes.DEFAULT_TYPE, example: str = ""
) -> None:
    add = context.user_data.get("add")
    if not add or not add.get("level") or not add.get("ru") or not add.get("de"):
        await render_add(
            update,
            context,
            "⌛️ <b>Данные потерялись</b>\n\nНачни добавление слова заново.",
            kb.add_duplicate_kb(),
        )
        context.user_data.pop("add", None)
        return

    example_text = re.sub(r"\s+", " ", example).strip()[:300]
    db = get_db(context)
    user = current_user(update, context)
    try:
        word = db.add_custom_word(
            user["user_id"],
            add["level"],
            add["de"],
            add["ru"],
            pos=add.get("pos", "other"),
            extra=add.get("extra", ""),
            example_de=example_text,
        )
    except DuplicateWordError:
        duplicate = db.find_word(user["user_id"], add["de"])
        await render_add(
            update,
            context,
            ui.add_duplicate_text(duplicate) if duplicate else "Такое слово уже есть.",
            kb.add_duplicate_kb(),
        )
        context.user_data.pop("add", None)
        return

    message_id = add.get("ui_message_id")
    context.user_data.pop("add", None)

    text = ui.add_saved_text(word)
    if message_id:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=message_id,
                text=text,
                parse_mode=HTML,
                reply_markup=kb.add_success_kb(),
            )
            return
        except BadRequest as exc:
            logger.debug("Не удалось показать итог добавления: %s", exc)

    await context.bot.send_message(
        update.effective_chat.id,
        text,
        parse_mode=HTML,
        reply_markup=kb.add_success_kb(),
    )


async def handle_add_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE, data: str
) -> None:
    add = context.user_data.get("add")

    if data == "add:start":
        await start_add_prompt(update, context)
        return

    if data == "add:cancel":
        context.user_data.pop("add", None)
        await show_main_menu(update, context, prefix="↩️ <b>Добавление отменено.</b>")
        return

    if not add:
        await render(update, context, ui.stale_session_text(), kb.stale_kb())
        return

    state = add.get("state")

    if data == "add:ok":
        if state != "confirm":
            return
        add["state"] = "level"
        await render(update, context, ui.add_level_text(add), kb.add_level_kb())
        return

    if data == "add:back":
        if state != "level":
            return
        add["state"] = "confirm"
        await render(update, context, ui.add_confirm_text(add), kb.add_confirm_kb())
        return

    if data == "add:edit":
        if state != "confirm":
            return
        add["state"] = "correction"
        await render(update, context, ui.add_correction_text(add), kb.add_cancel_kb())
        return

    if data.startswith("add:level:"):
        if state != "level":
            return
        level = data.split(":", 2)[2]
        if level not in LEVELS:
            return
        add["level"] = level
        add["state"] = "example"
        await render(update, context, ui.add_example_text(add), kb.add_example_kb())
        return

    if data == "add:skip":
        if state != "example":
            return
        await finalize_add(update, context)
        return


# ---------------------------------------------------------------- мои слова

def my_words_view(
    db: Database, user: dict, page: int, notice: str = ""
) -> tuple[str, InlineKeyboardMarkup]:
    total = db.count_custom_words(user["user_id"])
    pages = max(1, math.ceil(total / PER_PAGE))
    page = max(0, min(page, pages - 1))
    words = db.get_custom_words(user["user_id"], limit=PER_PAGE, offset=page * PER_PAGE)
    text = ui.my_words_text(words, page, pages, total)
    if notice:
        text += f"\n\n{notice}"
    return text, kb.my_words_kb(words, page, pages, total)


async def show_my_words(
    update: Update, context: ContextTypes.DEFAULT_TYPE, page: int = 0, notice: str = ""
) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    text, markup = my_words_view(get_db(context), user, page, notice)
    await render(update, context, text, markup)


async def handle_mywords_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE, data: str
) -> None:
    db = get_db(context)
    user = current_user(update, context)

    if data == "mywords:cancel":
        await show_my_words(update, context, page=0)
        return

    if data.startswith("mywords:page:"):
        try:
            page = int(data.split(":")[2])
        except (ValueError, IndexError):
            page = 0
        await show_my_words(update, context, page=page)
        return

    if data.startswith("mywords:del:"):
        try:
            word_id = int(data.split(":")[2])
        except (ValueError, IndexError):
            return
        word = db.get_word(word_id, user["user_id"])
        if not word or word["owner_id"] != user["user_id"]:
            await render(
                update,
                context,
                "🔍 <b>Слово не найдено</b>\n\nВозможно, оно уже удалено.",
                kb.menu_only_kb(),
            )
            return
        await render(update, context, ui.delete_confirm_text(word), kb.delete_confirm_kb(word_id))
        return

    if data.startswith("mywords:delok:"):
        try:
            word_id = int(data.split(":")[2])
        except (ValueError, IndexError):
            return
        deleted = db.delete_custom_word(user["user_id"], word_id)
        notice = "✅ <b>Слово удалено.</b>" if deleted else "🔍 <b>Слово не найдено.</b>"
        await show_my_words(update, context, page=0, notice=notice)


# ---------------------------------------------------------------- настройки

async def show_settings(
    update: Update, context: ContextTypes.DEFAULT_TYPE, notice: str = ""
) -> None:
    context.user_data.pop("add", None)
    context.user_data.pop("session", None)
    user = current_user(update, context)
    text = ui.settings_text(user)
    if notice:
        text = f"{notice}\n\n{text}"
    await render(update, context, text, kb.settings_kb(user))


async def handle_settings_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE, data: str
) -> None:
    db = get_db(context)
    user = current_user(update, context)
    parts = data.split(":")

    if data == "settings:reset":
        text = (
            f"⚠️ <b>Сбросить прогресс?</b>\n{ui.RULE}\n\n"
            "Будут удалены история повторений, серия и XP.\n"
            "Добавленные тобой слова и настройки останутся."
        )
        await render(update, context, text, kb.reset_confirm_kb())
        return

    if data == "settings:resetok":
        db.reset_progress(user["user_id"])
        context.user_data.pop("session", None)
        await show_settings(update, context, notice="✅ <b>Прогресс сброшен.</b>")
        return

    if data.startswith("settings:rem:"):
        value = data[len("settings:rem:"):]
        if value == "off":
            db.update_setting(user["user_id"], "reminder_time", None)
        elif re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            db.update_setting(user["user_id"], "reminder_time", value)
        await show_settings(update, context)
        return

    if len(parts) != 3:
        return
    _, field, value = parts

    if field == "goal" and value.isdigit() and int(value) in {10, 20, 30, 50}:
        db.update_setting(user["user_id"], "daily_goal", int(value))
    elif field == "new" and value.isdigit() and int(value) in {3, 5, 10}:
        db.update_setting(user["user_id"], "new_limit", int(value))
    elif field == "dir" and value in {"de_ru", "ru_de", "mix"}:
        db.update_setting(user["user_id"], "direction", value)

    await show_settings(update, context)


# ---------------------------------------------------------------- текст и callback

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message or not message.text:
        return
    text = message.text.strip()
    add = context.user_data.get("add")

    if add:
        state = add.get("state")
        if state == "word":
            await process_add_word(update, context, text)
        elif state == "correction":
            await handle_add_correction(update, context, text)
        elif state == "example":
            if len(text) > 300:
                await render_add(
                    update,
                    context,
                    "💬 <b>Слишком длинный пример</b>\n\n"
                    "Нужно до 300 символов. Попробуй короче.",
                    kb.add_example_kb(),
                )
                return
            await finalize_add(update, context, example=text)
        elif state == "translating":
            await message.reply_text(
                "⏳ Секунду, ищу перевод…", parse_mode=HTML
            )
        else:
            await message.reply_text(
                "👇 Выбери вариант кнопкой выше или нажми /cancel.",
                parse_mode=HTML,
            )
        return

    if translate.looks_like_german_word(text):
        await process_add_word(update, context, text)
        return

    await message.reply_text(
        "🤔 <b>Не понял</b>\n\n"
        "Нажми /menu, отправь команду или немецкое слово для добавления.",
        parse_mode=HTML,
        reply_markup=kb.main_menu_kb(),
    )


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    try:
        await query.answer()
    except TelegramError:
        pass

    data = query.data or ""
    if data == "noop" or not data:
        return

    try:
        if data == "menu:main":
            context.user_data.pop("session", None)
            context.user_data.pop("add", None)
            await show_main_menu(update, context)
        elif data == "menu:learn":
            await show_learn_levels(update, context)
        elif data == "menu:quiz":
            await show_quiz_levels(update, context)
        elif data == "menu:progress":
            await show_progress(update, context)
        elif data == "menu:add":
            await start_add_prompt(update, context)
        elif data == "menu:mywords":
            await show_my_words(update, context, page=0)
        elif data == "menu:settings":
            await show_settings(update, context)
        elif data == "menu:help":
            context.user_data.pop("add", None)
            context.user_data.pop("session", None)
            await render(update, context, ui.help_text(), kb.help_kb())
        elif data.startswith("learn:"):
            await start_learn(update, context, data.split(":", 1)[1])
        elif data.startswith("quizans:"):
            try:
                option = int(data.split(":", 1)[1])
            except ValueError:
                return
            await handle_quiz_answer(update, context, option)
        elif data == "quiz:next":
            await handle_quiz_next(update, context)
        elif data.startswith("quiz:"):
            await start_quiz(update, context, data.split(":", 1)[1])
        elif data == "card:reveal":
            await handle_card_reveal(update, context)
        elif data.startswith("rate:"):
            try:
                rating = int(data.split(":", 1)[1])
            except ValueError:
                return
            await handle_rate(update, context, rating)
        elif data.startswith("add:"):
            await handle_add_callback(update, context, data)
        elif data.startswith("mywords:"):
            await handle_mywords_callback(update, context, data)
        elif data.startswith("settings:"):
            await handle_settings_callback(update, context, data)
    except Exception:
        logger.exception("Ошибка в обработчике callback: %s", data)
        try:
            await query.message.reply_text(
                "⚠️ <b>Что-то пошло не так</b>\n\n"
                "Попробуй ещё раз или нажми /start.",
                parse_mode=HTML,
            )
        except TelegramError:
            pass


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Необработанная ошибка", exc_info=context.error)
    if isinstance(context.error, (Forbidden, BadRequest)):
        return
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "⚠️ <b>Произошла ошибка</b>\n\n"
                "Попробуй повторить действие или нажми /start.",
                parse_mode=HTML,
            )
        except TelegramError:
            pass


# ---------------------------------------------------------------- напоминания

async def reminder_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    db: Database = context.bot_data["db"]
    now = datetime.now()
    hhmm = now.strftime("%H:%M")
    day = now.strftime("%Y-%m-%d")
    for user in db.users_for_reminder(hhmm, day):
        db.mark_reminder_sent(user["user_id"], day)
        due = db.get_due_total(user["user_id"])
        today = db.get_today_stats(user["user_id"])
        new_left = max(0, int(user["new_limit"]) - int(today["new_words"]))
        new_available = min(db.get_new_available(user["user_id"]), new_left)
        if due == 0 and new_available == 0:
            continue
        try:
            await context.bot.send_message(
                user["user_id"],
                ui.reminder_text(user, due, new_available, today["reviews"]),
                parse_mode=HTML,
                reply_markup=kb.reminder_kb(),
            )
        except Forbidden:
            logger.info("Пользователь %s заблокировал бота", user["user_id"])
        except TelegramError as exc:
            logger.warning("Не удалось отправить напоминание: %s", exc)
