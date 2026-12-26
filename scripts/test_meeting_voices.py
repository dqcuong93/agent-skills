#!/usr/bin/env python3
"""Tests for plugins/meeting/scripts/voices.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import voices  # noqa: E402
from transcript import Line  # noqa: E402


def at(similarity: float) -> list[float]:
    """A vector whose cosine with [1, 0, 0] is `similarity`."""
    return [similarity, (1 - similarity**2) ** 0.5, 0.0]


X = [1.0, 0.0, 0.0]


class MatchTest(unittest.TestCase):
    def test_clear_winner(self):
        self.assertEqual(voices.match(X, {"Mai": [at(0.6)], "Lan": [at(0.2)]}), "Mai")

    def test_too_different_from_everyone(self):
        self.assertIsNone(voices.match(X, {"Mai": [at(0.39)]}))

    def test_two_people_too_close(self):
        self.assertIsNone(voices.match(X, {"Mai": [at(0.50)], "Lan": [at(0.41)]}))

    def test_best_sample_counts(self):
        self.assertEqual(voices.match(X, {"Mai": [at(0.1), at(0.7)], "Lan": [at(0.5)]}), "Mai")

    def test_length_of_the_vector_does_not_matter(self):
        self.assertEqual(voices.match([9.0, 0.0, 0.0], {"Mai": [[0.1, 0.0, 0.0]]}), "Mai")

    def test_nobody_known(self):
        self.assertIsNone(voices.match(X, {}))


class LabelTest(unittest.TestCase):
    def test_names_only_what_it_may(self):
        lines = [
            Line(0, 5, "dài"),
            Line(5, 5.9, "ngắn"),
            Line(6, 36, "", lost=True),
            Line(36, 40, "đã sửa", "Lan"),
            Line(40, 45, "đoán cũ", "Lan", guessed=True),
            Line(45, 50, "không có mẫu"),
        ]
        out = voices.label(lines, [X, X, X, X, X, None], {"Mai": [X]})
        self.assertEqual([(x.name, x.guessed) for x in out],
                         [("Mai", True), ("", False), ("", False), ("Lan", False), ("Mai", True), ("", False)])

    def test_a_stale_guess_is_cleared(self):
        out = voices.label([Line(0, 5, "a", "Lan", guessed=True)], [X], {})
        self.assertEqual((out[0].name, out[0].guessed), ("", False))


class FollowTest(unittest.TestCase):
    def names(self, *lines):
        """Each line is (name, words, speaker); a name with @ is confirmed, and "" with 0 words has no vector."""
        made = [Line(n, n + 1, "từ " * words, name.lstrip("@"), bool(name) and name[0] != "@")
                for n, (name, words, _) in enumerate(lines)]
        out = voices.follow(made, [X if words else None for _, words, _ in lines], [who for *_, who in lines])
        return ["" if not x.name else x.name if x.guessed else "@" + x.name for x in out]

    def test_lines_without_a_name_take_the_one_of_their_speaker(self):
        self.assertEqual(self.names(("Mai", 8, 0), ("", 2, 0), ("", 0, 0), ("Lan", 5, 1), ("", 0, 1)),
                         ["Mai", "Mai", "Mai", "Lan", "Lan"])

    def test_a_stranger_does_not_become_someone_known(self):
        self.assertEqual(self.names(("Mai", 4, 0), ("", 6, 0)), ["Mai", ""])
        self.assertEqual(self.names(("Mai", 6, 0), ("", 4, 0)), ["Mai", ""])

    def test_a_name_of_its_own_stays(self):
        self.assertEqual(self.names(("Mai", 8, 0), ("Lan", 1, 0), ("@Tú", 1, 0)), ["Mai", "Lan", "@Tú"])

    def test_where_nobody_talks_there_is_nobody_to_follow(self):
        self.assertEqual(self.names(("Mai", 8, -1), ("", 2, -1)), ["Mai", ""])

    def test_a_lost_line_gets_no_name(self):
        lines = [Line(0, 5, "một hai", "Mai", True), Line(5, 35, "", lost=True)]
        self.assertEqual(voices.follow(lines, [X, None], [0, 0])[1].name, "")


class SettleTest(unittest.TestCase):
    def test_a_voice_that_is_clearly_someone_replaces_their_samples(self):
        self.assertEqual(voices.settle([at(0.65)], {"Mai": [X], "Lan": [[0.0, 0.0, 1.0]]}),
                         {"Mai": [at(0.65)], "Lan": [[0.0, 0.0, 1.0]]})

    def test_both_halves_of_a_split_voice_count(self):
        self.assertEqual(voices.settle([at(0.9), at(0.7)], {"Mai": [X]}), {"Mai": [at(0.9), at(0.7)]})

    def test_a_voice_nobody_named_takes_its_lines_from_everyone_else(self):
        people = voices.settle([at(0.55)], {"Mai": [X]})
        self.assertEqual(people["Mai"], [X])
        self.assertEqual(voices.match(at(0.55), {"Mai": [X]}), "Mai")
        lines = voices.label([Line(0, 5, "a"), Line(5, 10, "b")], [at(0.55), X], people)
        self.assertEqual([(x.name, x.guessed) for x in lines], [("", False), ("Mai", True)])


class GroupTest(unittest.TestCase):
    def group(self, *rows):
        """rows of (seconds, vector); returns the line numbers per voice."""
        lines, start = [], 0
        for length, _ in rows:
            lines.append(Line(start, start + length, "x"))
            start += length
        return voices.group(lines, [vector for _, vector in rows])

    def test_two_voices_longest_first(self):
        y = [0.0, 0.1, 1.0]
        self.assertEqual(self.group((35, X), (40, y), (35, at(0.9)), (50, y)), [[1, 3], [0, 2]])

    def test_short_lines_and_voices_that_said_little_are_left_out(self):
        self.assertEqual(self.group((70, X), (2, X), (59, [0.0, 0.0, 1.0]), (9, None)), [[0]])

    def test_average_and_not_the_closest_line_decides(self):
        a, b, c = [1.0, 0.0], [0.8, 0.6], [0.0, 1.0]  # b is near both, a and c have nothing in common
        self.assertEqual(self.group((70, a), (70, b), (70, c)), [[0, 1], [2]])

    def test_groups_of_one_noisy_voice_are_put_together(self):
        def line(half: int, n: int) -> list[float]:  # alike 0.46 within a half, 0.40 across, averages above 0.70
            vector = [0.4**0.5] + [0.0] * 42
            vector[1 + half], vector[3 + n] = 0.06**0.5, 0.54**0.5
            return vector

        rows = [(5, line(n // 20, n)) for n in range(40)]
        with mock.patch.object(voices, "SAME_VOICE", 1.1):
            self.assertEqual(len(self.group(*rows)), 2)
        self.assertEqual(self.group(*rows), [list(range(40))])

    def test_nobody(self):
        self.assertEqual(self.group(), [])


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "voices.json"
        self.store = voices.Store.load(self.path)

    def test_saved_and_loaded(self):
        self.store.add("Mai", X, agreed="2027-01-04", source="Weekly 1.m4a 00:10")
        self.store.save()
        again = voices.Store.load(self.path)
        self.assertEqual(again.people(), {"Mai": [X]})
        self.assertEqual(again.agreed("Mai"), "2027-01-04")
        self.assertIsNone(again.agreed("Lan"))

    def test_no_sample_without_agreement(self):
        for agreed in ("", "yes please"):
            with self.subTest(agreed=agreed), self.assertRaises(ValueError):
                self.store.add("Mai", X, agreed=agreed, source="s")
        self.assertEqual(self.store.people(), {})

    def test_sixth_sample_drops_the_oldest(self):
        for n in range(6):
            self.store.add("Mai", [float(n), 1.0], agreed="2027-01-04", source=str(n))
        self.assertEqual([v[0] for v in self.store.people()["Mai"]], [1, 2, 3, 4, 5])

    def test_averages_replace_lines_and_the_same_recording_counts_once(self):
        self.store.add("Mai", X, agreed="2027-01-04", source="1.m4a 00:10")
        self.assertFalse(self.store.has_average("Mai"))
        for source, similarity in (("1.m4a", 0.9), ("2.m4a", 0.8), ("2.m4a", 0.7)):
            self.store.add_averages("Mai", [at(similarity)], agreed="2027-01-04", source=source)
        self.assertEqual(self.store.people(), {"Mai": [at(0.9), at(0.7)]})
        self.store.save()
        self.assertTrue(voices.Store.load(self.path).has_average("Mai"))

    def test_no_average_without_agreement(self):
        with self.assertRaises(ValueError):
            self.store.add_averages("Mai", [X], agreed="", source="s")
        self.assertEqual(self.store.people(), {})

    def test_accents_in_either_unicode_form_are_one_person(self):
        for form in ("NFC", "NFD"):
            self.store.add(unicodedata.normalize(form, "Hằng"), X, agreed="2027-01-04", source="s")
        self.assertEqual(len(self.store.people()), 1)
        self.assertEqual(self.store.remove(unicodedata.normalize("NFD", "Hằng")), 2)
        self.assertEqual(self.store.people(), {})

    def test_samples_of_another_model_are_neither_used_nor_overwritten(self):
        old = {"model": "older", "people": {"Mai": {"agreed": "2027-01-04", "samples": [{"vector": X, "source": "s"}]}}}
        self.path.write_text(json.dumps(old))
        store = voices.Store.load(self.path)
        self.assertTrue(store.model_mismatch)
        self.assertEqual(store.people(), {})
        with self.assertRaises(ValueError):
            store.add("Lan", X, agreed="2027-01-04", source="s")
        store.save()
        self.assertEqual(json.loads(self.path.read_text()), old)
        self.assertEqual(store.remove("Mai"), 1)  # deleting a person always works
        store.save()
        self.assertEqual(json.loads(self.path.read_text()), {"model": "older", "people": {}})

    def test_a_failed_write_keeps_the_old_file(self):
        self.store.add("Mai", X, agreed="2027-01-04", source="s")
        self.store.save()
        before = self.path.read_bytes()
        self.store.add("Lan", X, agreed="2027-01-04", source="s")
        with mock.patch("voices.os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self.store.save()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["voices.json"])

    def test_cli_lists_and_removes_without_showing_vectors(self):
        self.store.add("Mai", X, agreed="2027-01-04", source="Weekly 1.m4a 00:10")
        self.store.save()

        def cli(*args):
            return subprocess.run([sys.executable, str(SCRIPTS / "voices.py"), *args], capture_output=True, text=True)

        self.assertEqual(cli("list", str(self.path)).stdout, "Mai: 1 sample, agreed 2027-01-04 (Weekly 1.m4a 00:10)\n")
        self.assertEqual(cli("remove", str(self.path), "Mai").stdout, "removed 1 sample of Mai\n")
        self.assertEqual(cli("list", str(self.path)).stdout, "no voices stored\n")
        self.assertNotIn("Mai", self.path.read_text())


if __name__ == "__main__":
    unittest.main()
