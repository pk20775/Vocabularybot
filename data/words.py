"""Встроенный словарь по уровням."""
from __future__ import annotations

from . import a1, a2, b1, b2, c1

BUILTIN_WORDS: dict[str, list[tuple[str, str, str, str, str]]] = {
    "A1": a1.WORDS,
    "A2": a2.WORDS,
    "B1": b1.WORDS,
    "B2": b2.WORDS,
    "C1": c1.WORDS,
}

LEVELS = tuple(BUILTIN_WORDS.keys())

LEVEL_NAMES = {
    "A1": "A1 · Начальный",
    "A2": "A2 · Базовый",
    "B1": "B1 · Средний",
    "B2": "B2 · Выше среднего",
    "C1": "C1 · Продвинутый",
}

POS_LABELS = {
    "noun": "существительное",
    "verb": "глагол",
    "adj": "прилагательное",
    "adv": "наречие",
    "prep": "предлог",
    "other": "",
}

EXTRA_LABELS = {
    "noun": "Мн. ч.",
    "verb": "Perfekt",
    "adj": "Сравн.",
}
