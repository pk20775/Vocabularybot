"""Тексты экранов и оформление сообщений Telegram-бота."""
from __future__ import annotations

from datetime import date
from html import escape as esc

import config
from data.words import EXTRA_LABELS, LEVELS, POS_LABELS

DIRECTION_LABELS = {
    "de_ru": "DE → RU",
    "ru_de": "RU → DE",
    "mix": "Микс",
}

WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")

RULE = "━━━━━━━━━━━━━━"


def bar(percent: int, width: int = 10) -> str:
    percent = max(0, min(100, int(percent)))
    filled = round(percent / 100 * width)
    return "▰" * filled + "▱" * (width - filled)


def plural_ru(number: int, forms: tuple[str, str, str]) -> str:
    number = abs(int(number))
    if number % 10 == 1 and number % 100 != 11:
        return forms[0]
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return forms[1]
    return forms[2]


def _section(emoji: str, title: str, subtitle: str = "") -> str:
    head = f"{emoji} <b>{title}</b>"
    if subtitle:
        head += f"\n<i>{subtitle}</i>"
    return f"{head}\n{RULE}"


def _word_card(word: dict, show_example: bool = True) -> str:
    return f"<blockquote>{word_core_html(word, show_example)}</blockquote>"


def _goal_bar(done: int, goal: int, width: int = 10) -> str:
    percent = min(100, round(done / goal * 100)) if goal else 0
    return f"{bar(percent, width)} {percent}%"


def _pos_line(word: dict) -> str:
    parts: list[str] = []
    pos_label = POS_LABELS.get(word.get("pos", "other"), "")
    if pos_label:
        parts.append(pos_label)
    extra = (word.get("extra") or "").strip()
    if extra:
        extra_label = EXTRA_LABELS.get(word.get("pos", ""), "")
        parts.append(f"{extra_label}: {extra}" if extra_label else extra)
    return " · ".join(parts)


def word_core_html(word: dict, show_example: bool = True) -> str:
    lines = [
        f"🇩🇪 <b>{esc(word['de'])}</b>",
        f"🇷🇺 {esc(word['ru'])}",
    ]
    meta = _pos_line(word)
    if meta:
        lines.append(f"<i>{esc(meta)}</i>")
    example = (word.get("example_de") or "").strip()
    if show_example and example:
        lines.append(f"💬 {esc(example)}")
    return "\n".join(lines)


def greeting_name(user: dict) -> str:
    name = (user.get("first_name") or "").strip()
    return esc(name) if name else "друг"


def main_menu_text(user: dict, overview: dict[str, dict[str, int]], today: dict[str, int]) -> str:
    due = sum(item["due"] for item in overview.values())
    new_available = sum(item["new_available"] for item in overview.values())
    new_left = max(0, int(user["new_limit"]) - int(today["new_words"]))
    new_today = min(new_available, new_left)
    streak = int(user["streak"])
    streak_line = (
        f"🔥 Серия: <b>{streak} {plural_ru(streak, ('день', 'дня', 'дней'))}</b>"
        if streak
        else "🔥 Серия: <b>пока нет</b>"
    )
    goal = int(user["daily_goal"])
    reviews = int(today["reviews"])
    app_line = (
        "\n🚀 Mini App: <b>открой кнопкой ниже</b> — карточки, тест и прогресс "
        "в одном окне.\n"
        if config.webapp_ready()
        else ""
    )
    return (
        f"{_section('🇩🇪', 'Wortschatz', 'немецкий по уровням')}\n"
        f"Привет, <b>{greeting_name(user)}</b>! 👋\n\n"
        f"{streak_line} · ⭐ <b>{int(user['xp'])} XP</b>\n"
        f"🎯 Сегодня: <b>{reviews} / {goal}</b> повторений\n"
        f"{_goal_bar(reviews, goal)}\n\n"
        f"🔁 К повторению: <b>{due}</b> · ✨ Новых: <b>{new_today}</b>\n"
        f"{app_line}\n"
        "<b>Что будем делать?</b>"
    )


def mini_app_text() -> str:
    return (
        f"{_section('🚀', 'Wortschatz Mini App', 'полноэкранный режим')}\n"
        "Внутри Telegram открывается настоящее приложение с тёмным оформлением:\n\n"
        "🃏 <b>Карточки</b> — с оценкой «не знал / трудно / знаю»\n"
        "🎯 <b>Тесты</b> — 10 вопросов с мгновенной проверкой\n"
        "📊 <b>Прогресс</b> — серия, XP, точность и недельный график\n"
        "➕ <b>Свои слова</b> — с автопереводом и удалением\n\n"
        "Нажми кнопку ниже 👇"
    )


def mini_app_setup_text() -> str:
    return (
        f"{_section('🚀', 'Mini App пока не подключён', 'нужен HTTPS-адрес')}\n"
        "Обычные уроки в чате работают как раньше. Чтобы открыть "
        "полноэкранное приложение:\n\n"
        "1️⃣ Запусти <code>webapp.py</code>\n"
        "2️⃣ Получи HTTPS-адрес, например через Cloudflare Tunnel:\n"
        "<code>cloudflared tunnel --url http://127.0.0.1:8000</code>\n"
        "3️⃣ Добавь в <code>.env</code> строку "
        "<code>WEBAPP_URL=https://…</code>\n"
        "4️⃣ Перезапусти бота и отправь /app\n\n"
        "Подробная инструкция — в README.md."
    )



def level_picker_text(
    mode: str, overview: dict[str, dict[str, int]], today: dict[str, int], user: dict
) -> str:
    due = sum(item["due"] for item in overview.values())
    new_available = sum(item["new_available"] for item in overview.values())
    new_left = max(0, int(user["new_limit"]) - int(today["new_words"]))
    new_today = min(new_available, new_left)

    if mode == "learn":
        return (
            f"{_section('📚', 'Учить слова', 'интервальное повторение')}\n"
            "Слова возвращаются через растущие интервалы — от дня до двух месяцев. "
            "Оценивай себя честно, тогда алгоритм подберёт правильный ритм.\n\n"
            f"🔁 К повторению: <b>{due}</b>\n"
            f"✨ Новых сегодня: <b>{new_today} из {user['new_limit']}</b>\n\n"
            "<b>Выбери уровень</b> 👇"
        )
    total = sum(item["total"] for item in overview.values())
    return (
        f"{_section('🎯', 'Тест', 'проверка узнавания')}\n"
        "10 вопросов с вариантами ответов. Тест тренирует узнавание слов, "
        "но не меняет график повторений.\n\n"
        f"📚 Всего слов в базе: <b>{total}</b>\n\n"
        "<b>Выбери уровень</b> 👇"
    )


def learn_question_text(session: dict) -> str:
    card = session["cards"][session["idx"]]
    word = card["word"]
    pos_label = POS_LABELS.get(word.get("pos", "other"), "")
    pos_line = f"\n<i>{esc(pos_label)}</i>" if pos_label else ""
    number = session["idx"] + 1
    total = len(session["cards"])
    percent = round(number / total * 100) if total else 0

    if card["direction"] == "de_ru":
        body = (
            f"<blockquote>🇩🇪 <b>{esc(word['de'])}</b>{pos_line}</blockquote>\n\n"
            "<i>Вспомни перевод и открой ответ.</i>"
        )
    else:
        body = (
            f"<blockquote>🇷🇺 <b>{esc(word['ru'])}</b>{pos_line}</blockquote>\n\n"
            "<i>Как это будет по-немецки?</i>"
        )
    return (
        f"📚 <b>{session['level']}</b> · {number} / {total}\n"
        f"{bar(percent)} {percent}%\n"
        f"{RULE}\n"
        f"{body}"
    )


def learn_answer_text(session: dict) -> str:
    card = session["cards"][session["idx"]]
    word = card["word"]
    return (
        f"💡 <b>Проверь себя</b>\n"
        f"{RULE}\n"
        f"{_word_card(word)}\n\n"
        "<i>Насколько легко вспомнил?</i>"
    )


def learn_summary_text(session: dict, user: dict, due_now: int) -> str:
    total = len(session["cards"])
    streak = int(user["streak"])
    good = int(session["good"])
    if total and good == total:
        closing = "🏆 Идеальная сессия!"
    elif total and good / total >= 0.7:
        closing = "🔥 Отличный результат!"
    else:
        closing = "🌱 С каждым разом получается лучше."
    return (
        f"🎉 <b>Сессия завершена</b>\n"
        f"{RULE}\n"
        f"📚 <b>{session['level']}</b> · {total} "
        f"{plural_ru(total, ('карточка', 'карточки', 'карточек'))}\n\n"
        f"✅ Знаю: <b>{good}</b>\n"
        f"🤔 Трудно: <b>{session['hard']}</b>\n"
        f"❌ Не знал: <b>{session['again']}</b>\n\n"
        f"⭐ +{session['xp']} XP\n"
        f"🔥 Серия: <b>{streak} {plural_ru(streak, ('день', 'дня', 'дней'))}</b>\n"
        f"🔁 К повторению сейчас: <b>{due_now}</b>\n\n"
        f"<i>{closing}</i>"
    )


def quiz_question_text(session: dict) -> str:
    question = session["questions"][session["idx"]]
    word = question["word"]
    number = session["idx"] + 1
    total = len(session["questions"])
    percent = round(number / total * 100) if total else 0
    pos_label = POS_LABELS.get(word.get("pos", "other"), "")
    pos_line = f"\n<i>{esc(pos_label)}</i>" if pos_label else ""
    if question["direction"] == "de_ru":
        prompt = f"<blockquote>🇩🇪 <b>{esc(word['de'])}</b>{pos_line}</blockquote>\n\nКакой перевод?"
    else:
        prompt = (
            f"<blockquote>🇷🇺 <b>{esc(word['ru'])}</b>{pos_line}</blockquote>\n\n"
            "Как это будет по-немецки?"
        )
    return (
        f"🎯 <b>Тест · {session['level']}</b> · {number} / {total}\n"
        f"{bar(percent)} {percent}%\n"
        f"{RULE}\n"
        f"{prompt}"
    )


def quiz_answer_text(session: dict, is_correct: bool, xp_gain: int = 0) -> str:
    question = session["questions"][session["idx"]]
    word = question["word"]
    if is_correct:
        title = "✅ <b>Верно!</b>"
    else:
        lines = ["❌ <b>Неверно</b>"]
        chosen = session.get("chosen")
        if isinstance(chosen, int) and 0 <= chosen < len(question["options"]):
            lines.append(f"Твой ответ: <b>{esc(question['options'][chosen])}</b>")
        lines.append(
            f"Правильный ответ: <b>{esc(question['options'][question['correct']])}</b>"
        )
        title = "\n".join(lines)
    xp_line = f"\n\n<i>+{xp_gain} XP</i>" if xp_gain > 0 else ""
    return f"{title}\n{RULE}\n{_word_card(word)}{xp_line}"


def quiz_summary_text(session: dict) -> str:
    total = len(session["questions"])
    score = session["score"]
    percent = round(score / total * 100) if total else 0
    if percent == 100:
        closing = "🏆 Без единой ошибки!"
    elif percent >= 70:
        closing = "🔥 Хороший результат!"
    else:
        closing = "🌱 Повтори слова и попробуй ещё раз."
    return (
        f"🏁 <b>Тест завершён</b>\n"
        f"{RULE}\n"
        f"🎯 <b>{session['level']}</b>\n"
        f"Результат: <b>{score} из {total}</b> · {percent}%\n"
        f"{bar(percent)}\n"
        f"⭐ +{session['xp']} XP\n\n"
        f"<i>{closing}</i>\n"
        "<i>Тест не менял график повторений — прогресс слов остался прежним.</i>"
    )


def progress_text(
    user: dict,
    overview: dict[str, dict[str, int]],
    today: dict[str, int],
    accuracy: int,
    week: list[dict],
    overall: dict[str, int],
) -> str:
    streak = int(user["streak"])
    best = int(user["best_streak"])
    accuracy_line = f"{accuracy}%" if accuracy else "—"
    goal = int(user["daily_goal"])
    reviews = int(today["reviews"])
    lines = [
        f"{_section('📊', 'Твой прогресс')}",
        "",
        (
            f"🔥 <b>Серия:</b> {streak} {plural_ru(streak, ('день', 'дня', 'дней'))} "
            f"· рекорд {best}"
        ),
        f"⭐ <b>Опыт:</b> {int(user['xp'])} XP",
        f"✅ <b>Точность:</b> {accuracy_line}",
        f"🎯 <b>Сегодня:</b> {reviews} / {goal}",
        _goal_bar(reviews, goal),
        f"🔁 <b>К повторению:</b> {overall['due']}",
        "",
        "<b>Всего слов</b>",
        f"{bar(overall['percent'])} {overall['percent']}%",
        f"{overall['seen']} из {overall['total']} слов начато · выучено {overall['mastered']}",
        "",
        "<b>По уровням</b>",
    ]
    for level in LEVELS:
        item = overview.get(level, {})
        total = item.get("total", 0)
        lines.append(
            f"{level} {bar(item.get('percent', 0))} {item.get('percent', 0)}%\n"
            f"    {item.get('seen', 0)} из {total} · "
            f"выучено {item.get('mastered', 0)} · 🔁 {item.get('due', 0)}"
        )

    lines.extend(["", "<b>Последние 7 дней</b>"])
    for entry in week:
        day: date = entry["day"]
        label = WEEKDAYS[day.weekday()]
        amount = entry["reviews"]
        width = 5
        filled = min(width, round(amount / max(1, goal) * width))
        today_mark = " · сегодня" if day == date.today() else ""
        lines.append(f"{label} {'▰' * filled}{'▱' * (width - filled)} {amount}{today_mark}")

    return "\n".join(lines)


def settings_text(user: dict) -> str:
    reminder = user["reminder_time"] or "выключено"
    return (
        f"{_section('⚙️', 'Настройки')}\n"
        f"🎯 Повторений в день: <b>{user['daily_goal']}</b>\n"
        f"✨ Новых слов в день: <b>{user['new_limit']}</b>\n"
        f"🔁 Направление: <b>{DIRECTION_LABELS.get(user['direction'], 'Микс')}</b>\n"
        f"⏰ Напоминание: <b>{reminder}</b>\n\n"
        "<i>Изменения применяются сразу. Время напоминания — по компьютеру, "
        "на котором запущен бот.</i>\n\n"
        "⚠️ Сброс прогресса удалит историю повторений и серию, "
        "но оставит твои слова."
    )


def help_text() -> str:
    return (
        f"{_section('ℹ️', 'Как пользоваться')}\n"
        "📚 <b>Учить слова</b>\n"
        "Карточки с интервальным повторением: вспомни слово, открой ответ "
        "и оцени себя.\n\n"
        "🎯 <b>Тест</b>\n"
        "10 вопросов с вариантами — проверка узнавания без влияния на график.\n\n"
        "📊 <b>Прогресс</b>\n"
        "Серия, точность, прогресс по уровням и активность за 7 дней.\n\n"
        "➕ <b>Добавить слово</b>\n"
        "Отправь немецкое слово — бот сам предложит перевод. "
        "Можно просто написать слово в чат!\n\n"
        "📖 <b>Мои слова</b>\n"
        "Твои слова и удаление.\n\n"
        "⚙️ <b>Настройки</b>\n"
        "Цель, лимит новых слов, направление и напоминание.\n\n"
        "<b>Команды</b>\n"
        "<code>/learn</code> · <code>/quiz</code> · <code>/progress</code>\n"
        "<code>/add</code> · <code>/mywords</code> · <code>/settings</code>\n"
        "<code>/cancel</code> — отменить действие\n\n"
        "<i>База хранится локально. Перевод делают бесплатные сервисы, "
        "поэтому всегда проверяй его перед сохранением.</i>"
    )


def add_prompt_text() -> str:
    return (
        f"{_section('➕', 'Новое слово')}\n"
        "Отправь немецкое слово или короткую фразу.\n\n"
        "<i>Артикль можно указать сразу:</i>\n"
        "<code>der Hund</code> · <code>die Wohnung</code>\n"
        "<code>sich freuen</code>\n\n"
        "Бот предложит перевод — его можно подтвердить, исправить или отменить."
    )


def translating_text() -> str:
    return "⏳ <b>Ищу перевод…</b>\n\n<i>Обычно это занимает пару секунд.</i>"


def add_confirm_text(add: dict) -> str:
    word = {
        "de": add["de"],
        "ru": add["ru"],
        "pos": add.get("pos", "other"),
        "extra": add.get("extra", ""),
        "example_de": add.get("example_de", ""),
    }
    return (
        f"{_section('➕', 'Проверь слово')}\n"
        f"{_word_card(word, show_example=False)}\n\n"
        "<b>Всё верно?</b>"
    )


def add_correction_text(add: dict) -> str:
    return (
        f"{_section('✏️', 'Перевод вручную')}\n"
        f"🇩🇪 <b>{esc(add['de'])}</b>\n\n"
        "Напиши перевод по-русски:"
    )


def add_level_text(add: dict) -> str:
    return (
        f"{_section('📚', 'Куда добавить слово?')}\n"
        f"{_word_card({'de': add['de'], 'ru': add['ru'], 'pos': 'other'}, show_example=False)}\n\n"
        "<b>Выбери уровень</b> 👇"
    )


def add_example_text(add: dict) -> str:
    return (
        f"{_section('💬', 'Пример на немецком')}\n"
        f"Слово: <b>{esc(add['de'])}</b>\n\n"
        "Можно отправить одно предложение с этим словом — оно будет показываться "
        "при повторении.\n\n"
        "<i>Или пропусти этот шаг.</i>"
    )


def add_saved_text(word: dict) -> str:
    return (
        f"{_section('✅', 'Слово добавлено!')}\n"
        f"{_word_card(word)}\n\n"
        f"📚 Уровень: <b>{word['level']}</b>\n"
        "Слово уже доступно в обучении."
    )


def add_duplicate_text(word: dict) -> str:
    return (
        f"{_section('🤔', 'Такое слово уже есть')}\n"
        f"{_word_card(word, show_example=False)}\n\n"
        f"📚 Уровень: <b>{word['level']}</b>\n"
        "Можно выбрать другое слово."
    )


def add_invalid_text() -> str:
    return (
        f"{_section('🤔', 'Не похоже на немецкое слово')}\n"
        "Отправь одно слово или короткую фразу до 80 символов.\n\n"
        "Например: <code>der Hund</code>"
    )


def add_translation_failed_text() -> str:
    return (
        f"{_section('😕', 'Перевод не нашёлся')}\n"
        "Сервис перевода недоступен. Напиши перевод по-русски вручную "
        "или нажми «Отмена»."
    )


def my_words_text(words: list[dict], page: int, pages: int, total: int) -> str:
    if not total:
        return (
            f"{_section('📖', 'Мои слова')}\n"
            "Пока пусто.\n\n"
            "Нажми «➕ Добавить слово» — бот сам предложит перевод."
        )
    lines = [
        f"{_section('📖', 'Мои слова')}",
        f"Всего: <b>{total}</b> · страница {page + 1} из {max(1, pages)}",
        "",
    ]
    offset = page * 6
    for index, word in enumerate(words, start=offset + 1):
        lines.append(
            f"{index}. <b>{esc(word['de'])}</b> — {esc(word['ru'])} · {word['level']}"
        )
    lines.extend(["", "<i>Нажми 🗑 рядом со словом, чтобы удалить его.</i>"])
    return "\n".join(lines)


def delete_confirm_text(word: dict) -> str:
    return (
        f"{_section('🗑', 'Удалить слово?')}\n"
        f"{_word_card(word, show_example=False)}\n\n"
        "<i>Прогресс по этому слову тоже будет удалён. "
        "Встроенные слова удалить нельзя.</i>"
    )


def reminder_text(user: dict, due: int, new_available: int, reviews: int) -> str:
    streak = int(user["streak"])
    goal = int(user["daily_goal"])
    return (
        f"{_section('⏰', 'Пора повторить немецкий!')}\n"
        f"🔥 Серия: <b>{streak} {plural_ru(streak, ('день', 'дня', 'дней'))}</b>\n"
        f"🎯 Сегодня: <b>{reviews} / {goal}</b>\n"
        f"{_goal_bar(reviews, goal)}\n\n"
        f"🔁 К повторению: <b>{due}</b> · ✨ Новых: <b>{new_available}</b>\n\n"
        "<i>Пара минут — и слова останутся в памяти.</i>"
    )


def stale_session_text() -> str:
    return (
        f"{_section('⌛️', 'Сессия устарела')}\n"
        "Похоже, бот перезапускался. Прогресс сохранён — "
        "начни новую сессию из меню."
    )
