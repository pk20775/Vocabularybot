"""Интервальное повторение: упрощённая система Лейтнера.

Оценки:
    0 — не вспомнил (Again)
    1 — вспомнил с трудом (Hard)
    2 — знаю (Good)
"""
from __future__ import annotations

import time
from datetime import datetime

MAX_BOX = 5
MIN_BOX = 1

RELEARN_SECONDS = 10 * 60
DAY = 24 * 60 * 60

# Пауза перед следующим повторением для каждого ящика (box 1..5).
INTERVALS_SECONDS = {
    1: DAY,
    2: 3 * DAY,
    3: 7 * DAY,
    4: 21 * DAY,
    5: 60 * DAY,
}


def schedule(box: int, rating: int, now: int | None = None) -> tuple[int, int]:
    """Возвращает новое значение box и время следующего повторения (epoch).

    :param box: текущий ящик, 0 — слово ещё не изучено
    :param rating: 0 — не знал, 1 — трудно, 2 — знаю
    :param now: текущее время в epoch-секундах (для тестов)
    """
    if rating not in (0, 1, 2):
        raise ValueError(f"Недопустимая оценка: {rating}")

    current = max(0, min(MAX_BOX, int(box)))
    current_time = int(now if now is not None else time.time())

    if rating == 0:
        new_box = max(MIN_BOX, current - 1)
        delay = RELEARN_SECONDS
    elif rating == 1:
        new_box = max(MIN_BOX, current)
        delay = DAY if current >= 2 else INTERVALS_SECONDS[1]
    else:
        new_box = min(MAX_BOX, current + 1)
        delay = INTERVALS_SECONDS[new_box]

    return new_box, current_time + delay


def human_interval(seconds: int) -> str:
    """Человекочитаемый интервал."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "меньше минуты"
    if seconds < 3600:
        minutes = round(seconds / 60)
        return f"{minutes} мин."
    if seconds < DAY:
        hours = round(seconds / 3600)
        return f"{hours} ч."
    days = round(seconds / DAY)
    return f"{days} дн."


def format_due(due_at: int, now: int | None = None) -> str:
    """Когда наступит повторение — дружелюбной строкой."""
    current = int(now if now is not None else time.time())
    if due_at <= current:
        return "сейчас"
    delta = due_at - current
    if delta < DAY:
        return f"через {human_interval(delta)}"
    date = datetime.fromtimestamp(due_at)
    if delta < 7 * DAY:
        return f"через {human_interval(delta)} ({date:%d.%m})"
    return f"{date:%d.%m.%Y}"
