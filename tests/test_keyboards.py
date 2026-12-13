"""Тесты клавиатур: корректная длина callback_data."""
from __future__ import annotations

import unittest

import keyboards as kb


def all_buttons(markup):
    for row in markup.inline_keyboard:
        yield from row


class KeyboardTests(unittest.TestCase):
    def test_main_menu_callback_lengths(self):
        for button in all_buttons(kb.main_menu_kb()):
            if button.web_app:
                self.assertTrue(button.web_app.url.startswith("https://"))
                continue
            self.assertTrue(button.callback_data)
            self.assertLessEqual(len(button.callback_data.encode()), 64)

    def test_settings_callback_lengths(self):
        user = {
            "daily_goal": 20, "new_limit": 5, "direction": "mix",
            "reminder_time": "20:00",
        }
        for button in all_buttons(kb.settings_kb(user)):
            self.assertTrue(button.callback_data)
            self.assertLessEqual(len(button.callback_data.encode()), 64)

    def test_my_words_callback_lengths(self):
        words = [
            {"id": 123456, "de": "die sehr lange zusammengesetzte Wortkombination", "ru": "очень длинный перевод"},
        ]
        for button in all_buttons(kb.my_words_kb(words, 0, 1, 1)):
            self.assertTrue(button.callback_data)
            self.assertLessEqual(len(button.callback_data.encode()), 64)

    def test_quiz_question_callbacks(self):
        markup = kb.quiz_question_kb(["собака", "кошка", "дом", "хлеб"])
        callbacks = [button.callback_data for button in all_buttons(markup)]
        self.assertIn("quizans:0", callbacks)
        self.assertIn("quizans:3", callbacks)


if __name__ == "__main__":
    unittest.main()
