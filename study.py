"""Общая логика учебных сессий для бота и Mini App."""
from __future__ import annotations

import random
from typing import Any

import config
from data.words import LEVELS


def choose_direction(setting: str) -> str:
    if setting in {"de_ru", "ru_de"}:
        return setting
    return random.choice(["de_ru", "ru_de"])


def new_words_left(db: Any, user: dict) -> int:
    """Сколько новых слов ещё можно взять сегодня."""
    today = db.get_today_stats(user["user_id"])
    return max(0, int(user["new_limit"]) - int(today["new_words"]))


def build_learn_session(
    db: Any, user: dict, level: str, size: int | None = None
) -> dict | None:
    """Собирает сессию карточек: сначала повторения, затем новые слова."""
    if level not in LEVELS:
        raise ValueError(f"Неизвестный уровень: {level}")

    cards = db.get_learning_queue(
        user["user_id"],
        level,
        limit=size or config.SESSION_SIZE,
        new_limit=new_words_left(db, user),
    )
    if not cards:
        return None

    return {
        "type": "learn",
        "level": level,
        "cards": [
            {"word": card, "direction": choose_direction(user["direction"])}
            for card in cards
        ],
        "idx": 0,
        "revealed": False,
        "good": 0,
        "hard": 0,
        "again": 0,
        "xp": 0,
        "done": False,
    }


def build_quiz_session(db: Any, user: dict, level: str) -> dict | None:
    """Собирает тест: до 10 вопросов по 4 варианта ответа."""
    if level not in LEVELS:
        raise ValueError(f"Неизвестный уровень: {level}")

    words = db.get_level_words(user["user_id"], level)
    if len(words) < 4:
        return None

    selected = random.sample(words, min(10, len(words)))
    questions: list[dict] = []
    for word in selected:
        direction = choose_direction(user["direction"])
        answer = word["ru"] if direction == "de_ru" else word["de"]
        pool = [candidate for candidate in words if candidate["id"] != word["id"]]
        same_pos = [candidate for candidate in pool if candidate.get("pos") == word.get("pos")]
        random.shuffle(same_pos)
        random.shuffle(pool)
        options: list[str] = []
        used = {answer.casefold()}
        for candidate in same_pos + pool:
            value = candidate["ru"] if direction == "de_ru" else candidate["de"]
            if value.casefold() in used:
                continue
            options.append(value)
            used.add(value.casefold())
            if len(options) == 3:
                break
        if len(options) < 3:
            return None

        all_options = [answer, *options]
        random.shuffle(all_options)
        questions.append(
            {
                "word": word,
                "direction": direction,
                "options": all_options,
                "correct": all_options.index(answer),
            }
        )

    return {
        "type": "quiz",
        "level": level,
        "questions": questions,
        "idx": 0,
        "score": 0,
        "xp": 0,
        "answered": False,
        "chosen": None,
        "last_correct": None,
        "done": False,
    }
