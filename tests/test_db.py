"""Тесты хранилища."""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

import srs
from data.words import BUILTIN_WORDS
from db import Database, DuplicateWordError


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "test.sqlite3")
        self.user = self.db.get_or_create_user(100, "tester", "Тест")
        self.now = int(time.time())

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_seed_count(self):
        expected = sum(len(words) for words in BUILTIN_WORDS.values())
        self.assertEqual(self.db.count_all_words(), expected)

    def test_new_queue_respects_limits(self):
        queue = self.db.get_learning_queue(
            100, "A1", limit=10, new_limit=5, shuffle=False, now=self.now
        )
        self.assertEqual(len(queue), 5)
        self.assertTrue(all(card["is_new"] == 1 for card in queue))

    def test_learning_updates_progress_and_streak(self):
        queue = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now
        )
        word_id = queue[0]["id"]
        result = self.db.record_learning(100, word_id, 2, self.now)

        self.assertTrue(result["was_new"])
        self.assertEqual(result["new_box"], 1)
        self.assertEqual(result["due_at"], self.now + srs.DAY)
        today = self.db.get_today_stats(100)
        self.assertEqual(today["reviews"], 1)
        self.assertEqual(today["new_words"], 1)
        user = self.db.get_user(100)
        self.assertEqual(user["streak"], 1)
        self.assertGreater(user["xp"], 0)
        overview = self.db.get_level_overview(100)
        self.assertEqual(overview["A1"]["seen"], 1)

    def test_streak_continues_next_day(self):
        queue = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now
        )
        self.db.record_learning(100, queue[0]["id"], 2, self.now)
        queue2 = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now + srs.DAY
        )
        self.db.record_learning(100, queue2[0]["id"], 2, self.now + srs.DAY)
        self.assertEqual(self.db.get_user(100)["streak"], 2)

    def test_quiz_does_not_change_progress(self):
        word_id = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now
        )[0]["id"]
        self.db.record_quiz(100, word_id, True, self.now)
        row = self.db.conn.execute(
            "SELECT COUNT(*) AS c FROM progress WHERE user_id = 100"
        ).fetchone()
        self.assertEqual(row["c"], 0)
        self.assertEqual(self.db.get_today_stats(100)["reviews"], 1)

    def test_custom_words_and_cascade(self):
        word = self.db.add_custom_word(100, "A1", "der Ozean", "океан")
        self.assertEqual(word["owner_id"], 100)
        self.assertEqual(self.db.count_custom_words(100), 1)
        self.assertIsNotNone(self.db.find_word(100, "Ozean"))

        self.db.record_learning(100, word["id"], 2, self.now)
        self.assertTrue(self.db.delete_custom_word(100, word["id"]))
        progress = self.db.conn.execute(
            "SELECT COUNT(*) AS c FROM progress WHERE word_id = ?", (word["id"],)
        ).fetchone()
        self.assertEqual(progress["c"], 0)

    def test_duplicate_custom_word_raises(self):
        self.db.add_custom_word(100, "A1", "der Ozean", "океан")
        with self.assertRaises(DuplicateWordError):
            self.db.add_custom_word(100, "A1", "der Ozean", "океан")

    def test_other_user_cannot_delete(self):
        word = self.db.add_custom_word(100, "A1", "der Ozean", "океан")
        self.assertFalse(self.db.delete_custom_word(999, word["id"]))

    def test_reset_keeps_custom_words(self):
        self.db.add_custom_word(100, "A1", "der Ozean", "океан")
        word_id = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now
        )[0]["id"]
        self.db.record_learning(100, word_id, 2, self.now)
        self.db.reset_progress(100)
        user = self.db.get_user(100)
        self.assertEqual(user["streak"], 0)
        self.assertEqual(user["xp"], 0)
        self.assertEqual(self.db.count_custom_words(100), 1)
        self.assertEqual(self.db.get_today_stats(100)["reviews"], 0)

    def test_reminder_window(self):
        self.db.update_setting(100, "reminder_time", "20:00")
        users = self.db.users_for_reminder("20:00", "2026-01-01")
        self.assertEqual(len(users), 1)
        self.db.mark_reminder_sent(100, "2026-01-01")
        self.assertEqual(self.db.users_for_reminder("20:00", "2026-01-01"), [])

    def test_week_activity_length(self):
        week = self.db.get_week_activity(100)
        self.assertEqual(len(week), 7)

    def test_next_due(self):
        word_id = self.db.get_learning_queue(
            100, "A1", limit=1, new_limit=1, shuffle=False, now=self.now
        )[0]["id"]
        result = self.db.record_learning(100, word_id, 2, self.now)
        self.assertEqual(self.db.get_next_due(100, "A1"), result["due_at"])


if __name__ == "__main__":
    unittest.main()
