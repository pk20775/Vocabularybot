"""Тесты разбора ответов переводчика и обработки ввода."""
from __future__ import annotations

import unittest

import translate


class TranslateParsingTests(unittest.TestCase):
    def test_google_payload(self):
        payload = [[["собака", "Hund", None, None, 1]], None, "de"]
        self.assertEqual(translate.parse_google_payload(payload), "собака")

    def test_google_payload_fragments(self):
        payload = [[["большой ", "großer", None], ["дом", "Hund", None]], None, "de"]
        self.assertEqual(translate.parse_google_payload(payload), "большой дом")

    def test_google_bad_payload(self):
        self.assertIsNone(translate.parse_google_payload(None))
        self.assertIsNone(translate.parse_google_payload([]))
        self.assertIsNone(translate.parse_google_payload([[]]))

    def test_mymemory_payload(self):
        payload = {
            "responseData": {"translatedText": "собака"},
            "responseStatus": 200,
        }
        self.assertEqual(translate.parse_mymemory_payload(payload), "собака")

    def test_mymemory_error(self):
        payload = {
            "responseData": {"translatedText": "PLEASE SELECT TWO DISTINCT LANGUAGES"},
            "responseStatus": 200,
        }
        self.assertIsNone(translate.parse_mymemory_payload(payload))

    def test_clean_translation(self):
        self.assertEqual(translate.clean_translation("  Собака.  "), "Собака")
        self.assertEqual(translate.clean_translation("&quot;дом&quot;"), "дом")
        self.assertIsNone(translate.clean_translation("   "))
        self.assertIsNone(translate.clean_translation(None))


class WordInputTests(unittest.TestCase):
    def test_split_article(self):
        self.assertEqual(translate.split_article("Der Hund"), ("der", "Hund"))
        self.assertEqual(translate.split_article("laufen"), (None, "laufen"))

    def test_normalize_word_input(self):
        self.assertEqual(translate.normalize_word_input("  der   Hund. "), "der Hund")
        self.assertEqual(translate.normalize_word_input("die Wohnung!"), "die Wohnung")

    def test_looks_like_german_word(self):
        self.assertTrue(translate.looks_like_german_word("der Hund"))
        self.assertTrue(translate.looks_like_german_word("sich freuen"))
        self.assertFalse(translate.looks_like_german_word("привет"))
        self.assertFalse(translate.looks_like_german_word("https://example.com"))
        self.assertFalse(translate.looks_like_german_word("/start"))

    def test_guess_pos(self):
        self.assertEqual(translate.guess_pos("der Hund"), "noun")
        self.assertEqual(translate.guess_pos("sich freuen"), "verb")
        self.assertEqual(translate.guess_pos("schnell"), "other")

    def test_prepare_word(self):
        self.assertEqual(translate.prepare_word("  der   ozean. "), "der Ozean")
        self.assertEqual(translate.prepare_word("die wohnung"), "die Wohnung")
        self.assertEqual(translate.prepare_word("sich freuen"), "sich freuen")
        self.assertIsNone(translate.prepare_word("привет"))
        self.assertIsNone(translate.prepare_word("   "))


if __name__ == "__main__":
    unittest.main()
