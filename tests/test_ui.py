"""Тесты текстов интерфейса."""
from __future__ import annotations

import unittest
from datetime import date, timedelta

import ui


class TextTests(unittest.TestCase):
    def test_bar(self):
        self.assertEqual(ui.bar(0, 10), "▱" * 10)
        self.assertEqual(ui.bar(100, 10), "▰" * 10)
        self.assertEqual(len(ui.bar(55, 10)), 10)

    def test_plural(self):
        self.assertEqual(ui.plural_ru(1, ("день", "дня", "дней")), "день")
        self.assertEqual(ui.plural_ru(2, ("день", "дня", "дней")), "дня")
        self.assertEqual(ui.plural_ru(5, ("день", "дня", "дней")), "дней")
        self.assertEqual(ui.plural_ru(11, ("день", "дня", "дней")), "дней")
        self.assertEqual(ui.plural_ru(21, ("день", "дня", "дней")), "день")

    def test_word_escaping(self):
        word = {
            "de": "<b>der Hund</b>",
            "ru": "собака & кошка",
            "pos": "noun",
            "extra": "die Hunde",
            "example_de": "Der <Hund> bellt.",
        }
        text = ui.word_core_html(word)
        self.assertIn("&lt;b&gt;der Hund&lt;/b&gt;", text)
        self.assertIn("собака &amp; кошка", text)
        self.assertNotIn("<b>der Hund</b>", text)

    def test_main_menu(self):
        user = {
            "first_name": "Андрей", "streak": 3, "xp": 42,
            "daily_goal": 20, "new_limit": 5,
        }
        overview = {
            "A1": {"due": 4, "new_available": 30, "total": 34},
            "A2": {"due": 0, "new_available": 38, "total": 38},
        }
        text = ui.main_menu_text(user, overview, {"reviews": 5, "new_words": 2})
        self.assertIn("Андрей", text)
        self.assertIn("3 дня", text)
        self.assertIn("К повторению: <b>4</b>", text)

    def test_progress_text(self):
        user = {
            "streak": 2, "best_streak": 5, "xp": 100,
            "daily_goal": 20, "direction": "mix", "reminder_time": None,
        }
        overview = {
            "A1": {"total": 34, "seen": 3, "due": 1, "new_available": 31,
                   "box_sum": 5, "mastered": 0, "percent": 3},
        }
        today = {"reviews": 4, "correct": 3, "new_words": 1}
        week = [
            {"day": date.today() - timedelta(days=i), "reviews": 3, "correct": 2}
            for i in range(7)
        ]
        overall = {
            "total": 34, "seen": 3, "mastered": 0, "due": 1,
            "new_available": 31, "box_sum": 5, "percent": 3,
        }
        text = ui.progress_text(user, overview, today, 75, week, overall)
        self.assertIn("Твой прогресс", text)
        self.assertIn("75%", text)
        self.assertIn("A1", text)

    def test_reminder_text(self):
        user = {
            "streak": 4, "daily_goal": 20, "new_limit": 5,
        }
        text = ui.reminder_text(user, 12, 3, 6)
        self.assertIn("12", text)
        self.assertIn("6 / 20", text)


if __name__ == "__main__":
    unittest.main()
