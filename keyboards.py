"""Инлайн-клавиатуры бота."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

import config
from data.words import LEVELS

Button = InlineKeyboardButton
Markup = InlineKeyboardMarkup


def _b(text: str, data: str) -> Button:
    return InlineKeyboardButton(text, callback_data=data)


def app_button_row() -> list[list[Button]]:
    if not config.webapp_ready():
        return []
    return [
        [
            Button(
                "🚀 Открыть Mini App",
                web_app=WebAppInfo(url=config.WEBAPP_URL),
            )
        ]
    ]


def main_menu_kb() -> Markup:
    return Markup([
        *app_button_row(),
        [_b("📚 Учить слова", "menu:learn"), _b("🎯 Тест", "menu:quiz")],
        [_b("📊 Прогресс", "menu:progress"), _b("➕ Добавить слово", "menu:add")],
        [_b("📖 Мои слова", "menu:mywords"), _b("⚙️ Настройки", "menu:settings")],
        [_b("ℹ️ Помощь", "menu:help")],
    ])


def mini_app_kb() -> Markup:
    rows = app_button_row()
    rows.append([_b("🏠 В меню", "menu:main")])
    return Markup(rows)


def menu_only_kb() -> Markup:
    return Markup([[_b("🏠 В меню", "menu:main")]])


def level_picker_kb(prefix: str, overview: dict[str, dict[str, int]], mode: str) -> Markup:
    rows: list[list[Button]] = []
    for level in LEVELS:
        item = overview.get(level, {})
        if mode == "learn":
            due = int(item.get("due", 0))
            new = int(item.get("new_available", 0))
            if due:
                label = f"{level} · 🔁 {due} к повторению"
            elif new:
                label = f"{level} · ✨ {new} новых"
            else:
                label = f"{level} · ✅ всё повторено"
        else:
            total = int(item.get("total", 0))
            label = f"{level} · {total} слов"
        rows.append([_b(label, f"{prefix}:{level}")])
    rows.append([_b("🏠 В меню", "menu:main")])
    return Markup(rows)


def card_question_kb() -> Markup:
    return Markup([
        [_b("👀 Показать ответ", "card:reveal")],
        [_b("🏠 В меню", "menu:main")],
    ])


def card_answer_kb() -> Markup:
    return Markup([
        [_b("❌ Не знал", "rate:0"), _b("🤔 Трудно", "rate:1"), _b("✅ Знаю", "rate:2")],
        [_b("🏠 В меню", "menu:main")],
    ])


def learn_summary_kb(level: str) -> Markup:
    return Markup([
        [_b("🔁 Ещё сессия", f"learn:{level}"), _b("🎯 Тест", f"quiz:{level}")],
        [_b("📊 Прогресс", "menu:progress"), _b("🏠 В меню", "menu:main")],
    ])


def quiz_question_kb(options: list[str]) -> Markup:
    rows = [
        [_b(f"{index + 1}. {option}", f"quizans:{index}")]
        for index, option in enumerate(options)
    ]
    rows.append([_b("🏠 В меню", "menu:main")])
    return Markup(rows)


def quiz_answered_kb(last: bool) -> Markup:
    label = "🏁 Итоги" if last else "➡️ Дальше"
    return Markup([
        [_b(label, "quiz:next")],
        [_b("🏠 В меню", "menu:main")],
    ])


def quiz_summary_kb(level: str) -> Markup:
    return Markup([
        [_b("🎯 Ещё тест", f"quiz:{level}"), _b("📚 Учить", f"learn:{level}")],
        [_b("📊 Прогресс", "menu:progress"), _b("🏠 В меню", "menu:main")],
    ])


def settings_kb(user: dict) -> Markup:
    def mark(selected: bool, text: str) -> str:
        return f"{text} ✓" if selected else text

    goals = [
        _b(mark(user["daily_goal"] == value, f"🎯 {value}"), f"settings:goal:{value}")
        for value in (10, 20, 30, 50)
    ]
    new_limits = [
        _b(mark(user["new_limit"] == value, f"✨ {value}"), f"settings:new:{value}")
        for value in (3, 5, 10)
    ]
    directions = [
        _b(mark(user["direction"] == "de_ru", "DE → RU"), "settings:dir:de_ru"),
        _b(mark(user["direction"] == "ru_de", "RU → DE"), "settings:dir:ru_de"),
        _b(mark(user["direction"] == "mix", "🔀 Микс"), "settings:dir:mix"),
    ]
    reminders = [
        _b(mark(user["reminder_time"] == "09:00", "⏰ 09:00"), "settings:rem:09:00"),
        _b(mark(user["reminder_time"] == "12:00", "⏰ 12:00"), "settings:rem:12:00"),
        _b(mark(user["reminder_time"] == "18:00", "⏰ 18:00"), "settings:rem:18:00"),
        _b(mark(user["reminder_time"] == "20:00", "⏰ 20:00"), "settings:rem:20:00"),
    ]
    off = _b(mark(not user["reminder_time"], "🔕 Выключено"), "settings:rem:off")

    return Markup([
        goals,
        new_limits,
        directions,
        reminders,
        [off],
        [_b("🗑 Сбросить прогресс", "settings:reset")],
        [_b("🏠 В меню", "menu:main")],
    ])


def reset_confirm_kb() -> Markup:
    return Markup([
        [_b("⚠️ Да, сбросить", "settings:resetok")],
        [_b("⬅️ Отмена", "menu:settings")],
    ])


def add_cancel_kb() -> Markup:
    return Markup([[_b("❌ Отмена", "add:cancel")]])


def add_confirm_kb() -> Markup:
    return Markup([
        [_b("✅ Всё верно", "add:ok"), _b("✏️ Изменить перевод", "add:edit")],
        [_b("❌ Отмена", "add:cancel")],
    ])


def add_level_kb() -> Markup:
    rows = [[_b(f"{level}", f"add:level:{level}") for level in LEVELS]]
    rows.append([_b("⬅️ Назад", "add:back"), _b("❌ Отмена", "add:cancel")])
    return Markup(rows)


def add_example_kb() -> Markup:
    return Markup([
        [_b("⏭ Пропустить", "add:skip")],
        [_b("❌ Отмена", "add:cancel")],
    ])


def add_success_kb() -> Markup:
    return Markup([
        [_b("➕ Добавить ещё", "add:start"), _b("📖 Мои слова", "menu:mywords")],
        [_b("🏠 В меню", "menu:main")],
    ])


def add_duplicate_kb() -> Markup:
    return Markup([
        [_b("➕ Другое слово", "add:start"), _b("🏠 В меню", "menu:main")],
    ])


def my_words_kb(
    words: list[dict], page: int, pages: int, custom_count: int
) -> Markup:
    rows: list[list[Button]] = []
    for word in words:
        label = f"🗑 {word['de']} — {word['ru']}"
        if len(label) > 42:
            label = label[:39] + "…"
        rows.append([_b(label, f"mywords:del:{word['id']}")])

    nav: list[Button] = []
    if page > 0:
        nav.append(_b("⬅️", f"mywords:page:{page - 1}"))
    if pages > 1:
        nav.append(_b(f"{page + 1} / {pages}", "noop"))
    if page + 1 < pages:
        nav.append(_b("➡️", f"mywords:page:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([_b("➕ Добавить слово", "menu:add")])
    rows.append([_b("🏠 В меню", "menu:main")])
    return Markup(rows)


def delete_confirm_kb(word_id: int) -> Markup:
    return Markup([
        [_b("🗑 Удалить", f"mywords:delok:{word_id}")],
        [_b("⬅️ Отмена", "mywords:cancel")],
    ])


def progress_kb(level: str | None = None) -> Markup:
    rows: list[list[Button]] = []
    if level:
        rows.append([_b("📚 Продолжить учить", f"learn:{level}")])
    else:
        rows.append([_b("📚 Учить слова", "menu:learn"), _b("🎯 Тест", "menu:quiz")])
    rows.append([_b("🏠 В меню", "menu:main")])
    return Markup(rows)


def help_kb() -> Markup:
    return Markup([
        [_b("➕ Добавить слово", "menu:add"), _b("📚 Учить слова", "menu:learn")],
        [_b("🏠 В меню", "menu:main")],
    ])


def reminder_kb() -> Markup:
    return Markup([
        [_b("📚 Учить", "menu:learn"), _b("📊 Прогресс", "menu:progress")],
    ])


def stale_kb() -> Markup:
    return Markup([[_b("🏠 В меню", "menu:main")]])
