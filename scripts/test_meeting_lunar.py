#!/usr/bin/env python3
"""Tests for plugins/meeting/scripts/lunar.py."""

from __future__ import annotations

import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lunar  # noqa: E402

PAIRS = [
    (date(2027, 1, 15), (8, 12, 2026, False)),
    (date(2027, 1, 29), (22, 12, 2026, False)),
    (date(2027, 2, 6), (1, 1, 2027, False)),
    (date(2024, 2, 10), (1, 1, 2024, False)),
    (date(2023, 3, 22), (1, 2, 2023, True)),  # leap month
    (date(2025, 7, 25), (1, 6, 2025, True)),
    (date(1985, 1, 21), (1, 1, 1985, False)),  # differs from the Chinese calendar
    (date(2007, 2, 17), (1, 1, 2007, False)),
]


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPTS / "lunar.py"), *args], capture_output=True, text=True)


class LunarTest(unittest.TestCase):
    def test_solar_to_lunar(self):
        for solar, expected in PAIRS:
            with self.subTest(solar=solar):
                self.assertEqual(tuple(lunar.to_lunar(solar)), expected)

    def test_lunar_to_solar(self):
        for solar, expected in PAIRS:
            with self.subTest(solar=solar):
                self.assertEqual(lunar.to_solar(*expected), solar)

    def test_day_30_of_a_29_day_month_does_not_exist(self):
        with self.assertRaises(ValueError):
            lunar.to_solar(30, 12, 2026)

    def test_leap_month_that_does_not_exist(self):
        with self.assertRaises(ValueError):
            lunar.to_solar(1, 5, 2026, leap=True)

    def test_every_day_round_trips(self):
        day = date(2020, 1, 1)
        while day < date(2036, 1, 1):
            self.assertEqual(lunar.to_solar(*lunar.to_lunar(day)), day)
            day += timedelta(days=1)

    def test_cli_prints_the_same_line_both_ways(self):
        line = "Fri 2027-01-15 = 8/12/2026 lunar\n"
        self.assertEqual(cli("2027-01-15").stdout, line)
        self.assertEqual(cli("--lunar", "8/12/2026").stdout, line)

    def test_cli_rejects_an_impossible_date_in_one_line(self):
        out = cli("--lunar", "30/12/2026")
        self.assertEqual(out.returncode, 2)
        self.assertNotIn("Traceback", out.stderr)


if __name__ == "__main__":
    unittest.main()
