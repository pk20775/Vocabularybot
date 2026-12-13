"""Тесты общей сборки учебных сессий."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import study
from db import Database


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "study.sqlite3")
        self.user = self.db.get_or_create_user(42, "study", "Тест")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_learn_session_respects_new_limit(self):
        session = study.build_learn_session(self.db, self.user, "A1")
        self.assertIsNotNone(session)
        self.assertEqual(session["type"], "learn")
        self.assertLessEqual(len(session["cards"]), 10)
        self.assertEqual(len(session["cards"]), self.user["new_limit"])
        for card in session["cards"]:
            self.assertIn(card["direction"], {"de_ru", "ru_de"})
            self.assertIn("de", card["word"])
            self.assertIn("ru", card["word"])

    def test_quiz_has_four_unique_options(self):
        session = study.build_quiz_session(self.db, self.user, "A1")
        self.assertIsNotNone(session)
        self.assertEqual(len(session["questions"]), 10)
        for question in session["questions"]:
            self.assertEqual(len(question["options"]), 4)
            self.assertEqual(
                len({option.casefold() for option in question["options"]}), 4
            )
            answer = question["options"][question["correct"]]
            expected = (
                question["word"]["ru"]
                if question["direction"] == "de_ru"
                else question["word"]["de"]
            )
            self.assertEqual(answer, expected)

    def test_unknown_level(self):
        with self.assertRaises(ValueError):
            study.build_learn_session(self.db, self.user, "Z9")
        with self.assertRaises(ValueError):
            study.build_quiz_session(self.db, self.user, "Z9")


if __name__ == "__main__":
    unittest.main()
