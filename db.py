"""SQLite-хранилище: пользователи, слова, прогресс и статистика."""
from __future__ import annotations

import random
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import srs
from data.words import BUILTIN_WORDS, LEVELS

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    daily_goal INTEGER NOT NULL DEFAULT 20,
    new_limit INTEGER NOT NULL DEFAULT 5,
    direction TEXT NOT NULL DEFAULT 'mix',
    reminder_time TEXT,
    last_reminder_day TEXT,
    streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    last_study_day TEXT,
    xp INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL DEFAULT 0,
    level TEXT NOT NULL,
    de TEXT NOT NULL,
    ru TEXT NOT NULL,
    pos TEXT NOT NULL DEFAULT 'other',
    extra TEXT NOT NULL DEFAULT '',
    example_de TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    UNIQUE(owner_id, level, de)
);
CREATE INDEX IF NOT EXISTS idx_words_owner_level ON words(owner_id, level);

CREATE TABLE IF NOT EXISTS progress (
    user_id INTEGER NOT NULL,
    word_id INTEGER NOT NULL,
    box INTEGER NOT NULL DEFAULT 0,
    due_at INTEGER NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0,
    wrong INTEGER NOT NULL DEFAULT 0,
    last_result INTEGER,
    last_review_at INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    PRIMARY KEY(user_id, word_id),
    FOREIGN KEY(word_id) REFERENCES words(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_progress_due ON progress(user_id, due_at);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    word_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    result INTEGER NOT NULL,
    mode TEXT NOT NULL DEFAULT 'learn',
    FOREIGN KEY(word_id) REFERENCES words(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_reviews_user_ts ON reviews(user_id, ts);

CREATE TABLE IF NOT EXISTS daily (
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    reviews INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0,
    new_words INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, day)
);
"""


class DuplicateWordError(Exception):
    """Слово уже есть у пользователя на этом уровне."""


def _now() -> int:
    return int(time.time())


def _day(ts: int | None = None) -> str:
    """Локальная дата в формате YYYY-MM-DD."""
    return datetime.fromtimestamp(ts if ts is not None else time.time()).date().isoformat()


def _normalize_key(text: str) -> str:
    """Ключ для поиска дублей: без артикля и возвратного sich, без регистра."""
    parts = str(text).strip().casefold().split()
    if parts and parts[0] in {"der", "die", "das"}:
        parts = parts[1:]
    if parts and parts[0] == "sich":
        parts = parts[1:]
    return " ".join(parts)


class Database:
    def __init__(self, path: str | Path, seed: bool = True):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self._migrate()
        if seed:
            self.seed_builtin_words()

    def close(self) -> None:
        self.conn.close()

    def _migrate(self) -> None:
        with self.conn:
            self.conn.executescript(SCHEMA)

    # ---------- Слова ----------

    def seed_builtin_words(self) -> None:
        """Добавляет и обновляет встроенный словарь при запуске."""
        now = _now()
        with self.conn:
            for level, entries in BUILTIN_WORDS.items():
                for de, ru, pos, extra, example in entries:
                    self.conn.execute(
                        """
                        INSERT INTO words
                            (owner_id, level, de, ru, pos, extra, example_de, created_at)
                        VALUES (0, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(owner_id, level, de) DO UPDATE SET
                            ru = excluded.ru,
                            pos = excluded.pos,
                            extra = excluded.extra,
                            example_de = excluded.example_de
                        """,
                        (level, de, ru, pos, extra, example, now),
                    )

    def count_all_words(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS c FROM words WHERE owner_id = 0").fetchone()
        return int(row["c"]) if row else 0

    def get_word(self, word_id: int, user_id: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM words WHERE id = ? AND (owner_id = 0 OR owner_id = ?)",
            (word_id, user_id),
        ).fetchone()
        return dict(row) if row else None

    def get_level_words(self, user_id: int, level: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM words
            WHERE level = ? AND (owner_id = 0 OR owner_id = ?)
            ORDER BY owner_id DESC, id
            """,
            (level, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def add_custom_word(
        self,
        user_id: int,
        level: str,
        de: str,
        ru: str,
        pos: str = "other",
        extra: str = "",
        example_de: str = "",
    ) -> dict[str, Any]:
        if level not in LEVELS:
            raise ValueError(f"Неизвестный уровень: {level}")
        now = _now()
        try:
            with self.conn:
                cur = self.conn.execute(
                    """
                    INSERT INTO words
                        (owner_id, level, de, ru, pos, extra, example_de, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, level, de.strip(), ru.strip(), pos, extra.strip(), example_de.strip(), now),
                )
                word_id = int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DuplicateWordError(de) from exc
        return dict(self.conn.execute("SELECT * FROM words WHERE id = ?", (word_id,)).fetchone())

    def find_word(self, user_id: int, de: str) -> dict[str, Any] | None:
        """Ищет слово пользователя или встроенное по названию без артикля."""
        target = _normalize_key(de)
        rows = self.conn.execute(
            """
            SELECT * FROM words
            WHERE owner_id = 0 OR owner_id = ?
            ORDER BY owner_id ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
        for row in rows:
            if _normalize_key(row["de"]) == target:
                return dict(row)
        return None

    def get_custom_words(self, user_id: int, limit: int = 6, offset: int = 0) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM words
            WHERE owner_id = ?
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset),
        ).fetchall()
        return [dict(row) for row in rows]

    def count_custom_words(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM words WHERE owner_id = ?", (user_id,)
        ).fetchone()
        return int(row["c"]) if row else 0

    def get_dictionary_words(self, user_id: int) -> list[dict[str, Any]]:
        """Все доступные слова с прогрессом пользователя — для словаря Mini App."""
        rows = self.conn.execute(
            """
            SELECT w.*,
                   COALESCE(p.box, 0) AS box,
                   COALESCE(p.seen, 0) AS seen,
                   p.due_at AS due_at
            FROM words w
            LEFT JOIN progress p ON p.word_id = w.id AND p.user_id = ?
            WHERE w.owner_id = 0 OR w.owner_id = ?
            ORDER BY w.level, CASE WHEN w.owner_id = ? THEN 0 ELSE 1 END, w.de COLLATE NOCASE
            """,
            (user_id, user_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def delete_custom_word(self, user_id: int, word_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM words WHERE id = ? AND owner_id = ? AND owner_id <> 0",
                (word_id, user_id),
            )
        return cur.rowcount > 0

    # ---------- Очередь обучения ----------

    def get_learning_queue(
        self,
        user_id: int,
        level: str,
        limit: int = 10,
        new_limit: int = 5,
        now: int | None = None,
        shuffle: bool = True,
    ) -> list[dict[str, Any]]:
        current = int(now if now is not None else _now())
        due_rows = self.conn.execute(
            """
            SELECT w.*, 0 AS is_new, p.box AS box
            FROM progress p
            JOIN words w ON w.id = p.word_id
            WHERE p.user_id = ? AND w.level = ? AND p.seen > 0
              AND p.due_at <= ? AND (w.owner_id = 0 OR w.owner_id = ?)
            ORDER BY p.due_at ASC
            LIMIT ?
            """,
            (user_id, level, current, user_id, limit),
        ).fetchall()

        cards = [dict(row) for row in due_rows]
        remaining = max(0, limit - len(cards))
        if remaining and new_limit > 0:
            new_rows = self.conn.execute(
                """
                SELECT w.*, 1 AS is_new, 0 AS box
                FROM words w
                LEFT JOIN progress p ON p.word_id = w.id AND p.user_id = ?
                WHERE w.level = ? AND p.word_id IS NULL
                  AND (w.owner_id = 0 OR w.owner_id = ?)
                ORDER BY CASE WHEN w.owner_id = ? THEN 0 ELSE 1 END, w.id
                LIMIT ?
                """,
                (user_id, level, user_id, user_id, min(remaining, new_limit)),
            ).fetchall()
            cards.extend(dict(row) for row in new_rows)

        if shuffle:
            random.shuffle(cards)
        return cards

    def get_next_due(self, user_id: int, level: str | None = None) -> int | None:
        if level:
            row = self.conn.execute(
                """
                SELECT MIN(p.due_at) AS due
                FROM progress p JOIN words w ON w.id = p.word_id
                WHERE p.user_id = ? AND w.level = ? AND p.seen > 0
                """,
                (user_id, level),
            ).fetchone()
        else:
            row = self.conn.execute(
                "SELECT MIN(due_at) AS due FROM progress WHERE user_id = ? AND seen > 0",
                (user_id,),
            ).fetchone()
        return int(row["due"]) if row and row["due"] is not None else None

    def get_due_total(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM progress WHERE user_id = ? AND seen > 0 AND due_at <= ?",
            (user_id, _now()),
        ).fetchone()
        return int(row["c"]) if row else 0

    def get_new_available(self, user_id: int, level: str | None = None) -> int:
        params: list[Any] = [user_id]
        sql = """
            SELECT COUNT(*) AS c
            FROM words w
            LEFT JOIN progress p ON p.word_id = w.id AND p.user_id = ?
            WHERE p.word_id IS NULL AND (w.owner_id = 0 OR w.owner_id = ?)
        """
        params.append(user_id)
        if level:
            sql += " AND w.level = ?"
            params.append(level)
        row = self.conn.execute(sql, params).fetchone()
        return int(row["c"]) if row else 0

    # ---------- Пользователь ----------

    def get_or_create_user(
        self, user_id: int, username: str | None = None, first_name: str | None = None
    ) -> dict[str, Any]:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO users (user_id, username, first_name, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    first_name = excluded.first_name
                """,
                (user_id, username, first_name, _now()),
            )
        user = self.get_user(user_id)
        assert user is not None
        return user

    def get_user(self, user_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    def update_setting(self, user_id: int, field: str, value: Any) -> None:
        allowed = {"daily_goal", "new_limit", "direction", "reminder_time"}
        if field not in allowed:
            raise ValueError(f"Нельзя изменить настройку: {field}")
        with self.conn:
            self.conn.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))

    def update_profile(self, user_id: int, first_name: str) -> None:
        name = str(first_name).strip()[:60]
        if not name:
            return
        with self.conn:
            self.conn.execute(
                "UPDATE users SET first_name = ? WHERE user_id = ?", (name, user_id)
            )

    # ---------- Прогресс ----------

    def record_learning(
        self, user_id: int, word_id: int, rating: int, now: int | None = None
    ) -> dict[str, Any]:
        if rating not in (0, 1, 2):
            raise ValueError(f"Недопустимая оценка: {rating}")
        current = int(now if now is not None else _now())
        row = self.conn.execute(
            "SELECT * FROM progress WHERE user_id = ? AND word_id = ?",
            (user_id, word_id),
        ).fetchone()

        old_box = int(row["box"]) if row else 0
        was_new = row is None or int(row["seen"]) == 0
        new_box, due_at = srs.schedule(old_box, rating, current)
        correct = 1 if rating > 0 else 0
        xp_gain = {0: 1, 1: 2, 2: 3}[rating] + (1 if was_new else 0)
        day = _day(current)

        with self.conn:
            if row:
                self.conn.execute(
                    """
                    UPDATE progress SET
                        box = ?, due_at = ?, seen = seen + 1,
                        correct = correct + ?, wrong = wrong + ?,
                        last_result = ?, last_review_at = ?, updated_at = ?
                    WHERE user_id = ? AND word_id = ?
                    """,
                    (new_box, due_at, correct, 1 - correct, rating, current, current, user_id, word_id),
                )
            else:
                self.conn.execute(
                    """
                    INSERT INTO progress
                        (user_id, word_id, box, due_at, seen, correct, wrong,
                         last_result, last_review_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, word_id, new_box, due_at, correct, 1 - correct,
                     rating, current, current, current),
                )
            self.conn.execute(
                "INSERT INTO reviews (user_id, word_id, ts, result, mode) VALUES (?, ?, ?, ?, 'learn')",
                (user_id, word_id, current, rating),
            )
            self._bump_daily(user_id, day, correct=correct, new_words=1 if was_new else 0)
            self._touch_streak(user_id, day, xp_gain)

        return {"new_box": new_box, "due_at": due_at, "was_new": was_new, "xp_gain": xp_gain}

    def record_quiz(self, user_id: int, word_id: int, correct: bool, now: int | None = None) -> int:
        current = int(now if now is not None else _now())
        day = _day(current)
        xp_gain = 2 if correct else 0
        with self.conn:
            self.conn.execute(
                "INSERT INTO reviews (user_id, word_id, ts, result, mode) VALUES (?, ?, ?, ?, 'quiz')",
                (user_id, word_id, current, 1 if correct else 0),
            )
            self._bump_daily(user_id, day, correct=1 if correct else 0, new_words=0)
            self._touch_streak(user_id, day, xp_gain)
        return xp_gain

    def _bump_daily(self, user_id: int, day: str, correct: int, new_words: int) -> None:
        self.conn.execute(
            """
            INSERT INTO daily (user_id, day, reviews, correct, new_words)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(user_id, day) DO UPDATE SET
                reviews = reviews + 1,
                correct = correct + excluded.correct,
                new_words = new_words + excluded.new_words
            """,
            (user_id, day, correct, new_words),
        )

    def _touch_streak(self, user_id: int, day: str, xp_gain: int) -> None:
        user = self.get_user(user_id)
        if not user:
            return
        last_day = user["last_study_day"]
        streak = int(user["streak"])
        if last_day == day:
            streak = max(1, streak)
        elif last_day == (date.fromisoformat(day) - timedelta(days=1)).isoformat():
            streak += 1
        else:
            streak = 1
        best = max(int(user["best_streak"]), streak)
        self.conn.execute(
            """
            UPDATE users SET
                streak = ?, best_streak = ?, last_study_day = ?, xp = xp + ?
            WHERE user_id = ?
            """,
            (streak, best, day, xp_gain, user_id),
        )

    def get_today_stats(self, user_id: int) -> dict[str, int]:
        today = _day()
        row = self.conn.execute(
            "SELECT reviews, correct, new_words FROM daily WHERE user_id = ? AND day = ?",
            (user_id, today),
        ).fetchone()
        if not row:
            return {"reviews": 0, "correct": 0, "new_words": 0}
        return {
            "reviews": int(row["reviews"]),
            "correct": int(row["correct"]),
            "new_words": int(row["new_words"]),
        }

    def get_level_overview(self, user_id: int) -> dict[str, dict[str, int]]:
        current = _now()
        rows = self.conn.execute(
            """
            SELECT
                w.level AS level,
                COUNT(*) AS total,
                SUM(CASE WHEN p.word_id IS NOT NULL THEN 1 ELSE 0 END) AS seen,
                SUM(CASE WHEN p.seen > 0 AND p.due_at <= ? THEN 1 ELSE 0 END) AS due,
                SUM(CASE WHEN p.word_id IS NULL THEN 1 ELSE 0 END) AS new_available,
                SUM(COALESCE(p.box, 0)) AS box_sum,
                SUM(CASE WHEN p.box >= 5 THEN 1 ELSE 0 END) AS mastered
            FROM words w
            LEFT JOIN progress p ON p.word_id = w.id AND p.user_id = ?
            WHERE w.owner_id = 0 OR w.owner_id = ?
            GROUP BY w.level
            """,
            (current, user_id, user_id),
        ).fetchall()

        overview = {
            level: {
                "total": 0, "seen": 0, "due": 0, "new_available": 0,
                "box_sum": 0, "mastered": 0, "percent": 0,
            }
            for level in LEVELS
        }
        for row in rows:
            level = row["level"]
            if level not in overview:
                continue
            total = int(row["total"] or 0)
            box_sum = int(row["box_sum"] or 0)
            overview[level] = {
                "total": total,
                "seen": int(row["seen"] or 0),
                "due": int(row["due"] or 0),
                "new_available": int(row["new_available"] or 0),
                "box_sum": box_sum,
                "mastered": int(row["mastered"] or 0),
                "percent": round(box_sum / (total * srs.MAX_BOX) * 100) if total else 0,
            }
        return overview

    def get_overall_stats(self, user_id: int) -> dict[str, int]:
        overview = self.get_level_overview(user_id)
        total = sum(item["total"] for item in overview.values())
        box_sum = sum(item["box_sum"] for item in overview.values())
        return {
            "total": total,
            "seen": sum(item["seen"] for item in overview.values()),
            "mastered": sum(item["mastered"] for item in overview.values()),
            "due": sum(item["due"] for item in overview.values()),
            "new_available": sum(item["new_available"] for item in overview.values()),
            "box_sum": box_sum,
            "percent": round(box_sum / (total * srs.MAX_BOX) * 100) if total else 0,
        }

    def get_week_activity(self, user_id: int, days: int = 7) -> list[dict[str, Any]]:
        today = datetime.now().date()
        result: list[dict[str, Any]] = []
        for offset in range(days - 1, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            row = self.conn.execute(
                "SELECT reviews, correct FROM daily WHERE user_id = ? AND day = ?",
                (user_id, day),
            ).fetchone()
            result.append({
                "day": today - timedelta(days=offset),
                "reviews": int(row["reviews"]) if row else 0,
                "correct": int(row["correct"]) if row else 0,
            })
        return result

    def get_accuracy(self, user_id: int) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(correct), 0) AS correct, COALESCE(SUM(reviews), 0) AS reviews "
            "FROM daily WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        reviews = int(row["reviews"]) if row else 0
        return round(int(row["correct"]) / reviews * 100) if reviews else 0

    def reset_progress(self, user_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM reviews WHERE user_id = ?", (user_id,))
            self.conn.execute("DELETE FROM progress WHERE user_id = ?", (user_id,))
            self.conn.execute("DELETE FROM daily WHERE user_id = ?", (user_id,))
            self.conn.execute(
                """
                UPDATE users SET streak = 0, best_streak = 0,
                    last_study_day = NULL, xp = 0
                WHERE user_id = ?
                """,
                (user_id,),
            )

    # ---------- Напоминания ----------

    def users_for_reminder(self, hhmm: str, day: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT * FROM users
            WHERE reminder_time = ?
              AND user_id > 0
              AND (last_reminder_day IS NULL OR last_reminder_day <> ?)
            """,
            (hhmm, day),
        ).fetchall()
        return [dict(row) for row in rows]

    def mark_reminder_sent(self, user_id: int, day: str) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE users SET last_reminder_day = ? WHERE user_id = ?",
                (day, user_id),
            )
