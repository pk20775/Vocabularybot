"""Тесты интервального повторения."""
from __future__ import annotations

import unittest

import srs


class ScheduleTests(unittest.TestCase):
    NOW = 1_700_000_000

    def test_new_good_goes_to_day(self):
        box, due = srs.schedule(0, 2, self.NOW)
        self.assertEqual(box, 1)
        self.assertEqual(due, self.NOW + srs.DAY)

    def test_new_bad_repeats_soon(self):
        box, due = srs.schedule(0, 0, self.NOW)
        self.assertEqual(box, 1)
        self.assertEqual(due, self.NOW + srs.RELEARN_SECONDS)

    def test_hard_keeps_box(self):
        box, due = srs.schedule(3, 1, self.NOW)
        self.assertEqual(box, 3)
        self.assertEqual(due, self.NOW + srs.DAY)

    def test_bad_drops_box(self):
        box, due = srs.schedule(5, 0, self.NOW)
        self.assertEqual(box, 4)
        self.assertEqual(due, self.NOW + srs.RELEARN_SECONDS)

    def test_good_caps_at_five(self):
        box, due = srs.schedule(5, 2, self.NOW)
        self.assertEqual(box, 5)
        self.assertEqual(due, self.NOW + srs.INTERVALS_SECONDS[5])

    def test_invalid_rating(self):
        with self.assertRaises(ValueError):
            srs.schedule(1, 7, self.NOW)
