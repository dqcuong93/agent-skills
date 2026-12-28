#!/usr/bin/env python3
"""Tests for plugins/meeting/scripts/transcript.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import transcript as tr  # noqa: E402
from transcript import Line  # noqa: E402

PHRASES = tr.load_phrases("vi")
STOCK = "Hãy subscribe cho kênh Mây Xanh Để không bỏ lỡ những video hấp dẫn"


class FileFormatTest(unittest.TestCase):
    def test_round_trip(self):
        lines = [
            Line(5.5, 9, "chào cả nhà", "Mai", guessed=True),
            Line(9, 40, "", lost=True),
            Line(40, 4040, "mười giờ: họp tiếp", "Lan Anh"),
            Line(4040, 4042, "ai nói đó"),
        ]
        text = tr.write(lines)
        self.assertEqual(text.splitlines(), [
            "[00:05.5] ~Mai: chào cả nhà", "[00:09.0] (lost: 31 s)",
            "[00:40.0] @Lan Anh: mười giờ: họp tiếp", "[67:20.0] ?: ai nói đó",
        ])
        again = tr.read(text)
        self.assertEqual([(x.start, x.text, x.name, x.guessed, x.lost) for x in again],
                         [(x.start, x.text, x.name, x.guessed, x.lost) for x in lines])
        self.assertEqual([x.end for x in again[:3]], [9, 40, 4040])

    def test_a_line_stays_in_its_second(self):
        self.assertEqual(tr.write([Line(5.99, 7, "dạ")]), "[00:05.9] ?: dạ\n")

    def test_the_text_for_reading_has_whole_seconds(self):
        self.assertEqual(tr.compact([Line(5.99, 7, "dạ")]), "[00:05] ?: dạ\n")

    def test_plain_lines_have_no_name(self):
        line, = tr.read("# Title\n\n[01:02] ví dụ: làm trước")
        self.assertEqual((line.start, line.name, line.text), (62, "", "ví dụ: làm trước"))

    def test_lost_seconds_are_kept_when_shortened(self):
        text = "[00:00] ?: một\n[00:10] (lost: 12 s)\n[01:30] ?: hai\n[01:40] (lost: 30 s)\n"
        self.assertEqual(tr.compact(tr.read(text)), text)

    def test_times_with_hours_from_another_tool(self):
        lines = tr.read("[59:58] ?: một\n[1:00:02] ?: hai\n[1:10:00.5] @Lan: ba\n")
        self.assertEqual([line.start for line in lines], [3598, 3602, 4200.5])
        self.assertIn("[1:00:02] ~Mai: hai", tr.refresh("[1:00:02] ?: hai\n", [tr.Line(3602, 3603, "hai", "Mai", True)]))

    def test_an_empty_transcript_says_so(self):
        self.assertEqual(tr.write([]), "(no speech found)\n")
        self.assertEqual(tr.read("(no speech found)\n"), [])


class AtPausesTest(unittest.TestCase):
    def texts(self, words):
        return [tr.line_of(line) for line in tr.at_pauses(words)]

    def test_a_pause_starts_a_line(self):
        words = [(0.0, 0.3, "chào"), (0.4, 0.8, "anh"), (1.6, 1.8, "dạ")]
        self.assertEqual(self.texts(words), [Line(0.0, 0.8, "chào anh"), Line(1.6, 1.8, "dạ")])

    def test_long_speech_without_a_pause_is_cut(self):
        lines = self.texts([(n * 0.5, n * 0.5 + 0.5, str(n)) for n in range(50)])
        self.assertTrue(all(line.end - line.start <= tr.LONGEST_LINE for line in lines))
        self.assertEqual(" ".join(line.text for line in lines).split(), [str(n) for n in range(50)])

    def test_silence(self):
        self.assertEqual(tr.at_pauses([]), [])


class WithinTest(unittest.TestCase):
    def test_a_wider_attempt_gives_only_the_words_of_the_window(self):
        words = [(3.0, 4.0, "trước"), (4.8, 5.4, "câu"), (5.4, 9.0, "thật"), (9.0, 9.8, "nữa"), (9.8, 11.0, "sau")]
        self.assertEqual([word for _, _, word in tr.within(words, (5.0, 10.0))], ["câu", "thật", "nữa"])


class AtTurnsTest(unittest.TestCase):
    A, B, C = [0.9, 0.0, 0.1], [0.1, 0.9, 0.0], [0.0, 0.1, 0.9]

    def cut(self, *talking, seconds=0.5):
        words = [(n * seconds, (n + 1) * seconds, str(n)) for n in range(len(talking))]
        parts = tr.at_turns(words, list(talking))
        self.assertEqual([word for part in parts for word in part], words)
        return [len(part) for part in parts]

    def test_another_person_starts_a_part(self):
        self.assertEqual(self.cut(*[self.A] * 4, *[self.B] * 3, *[self.A] * 5), [4, 3, 5])

    def test_one_person_is_not_cut(self):
        self.assertEqual(self.cut(*[self.B] * 9), [9])
        self.assertEqual(self.cut(*[[0.0, 0.0, 0.0]] * 9), [9])

    def test_a_short_remark_does_not_cut_the_line(self):
        self.assertEqual(self.cut(*[self.A] * 4, self.B, *[self.A] * 4), [9])

    def test_a_part_of_hardly_a_word_joins_its_shorter_neighbour(self):
        self.assertEqual(self.cut(*[self.A] * 20, *[self.B] * 4, *[self.C] * 12, seconds=0.1), [20, 16])

    def test_both_talking_at_once_stays_with_the_one_who_began(self):
        self.assertEqual(self.cut(*[self.A] * 4, *[[0.9, 0.9, 0.0]] * 4), [8])


class RefreshTest(unittest.TestCase):
    def test_only_names_change(self):
        text = "# Title\n[00:01] một\nghi chú\n[00:05] ?: hai\n"
        lines = [Line(1, 5, "khác", "Mai", guessed=True), Line(5, 9, "khác")]
        self.assertEqual(tr.refresh(text, lines), "# Title\n[00:01] ~Mai: một\nghi chú\n[00:05] ?: hai\n")


class RefreshEditedTest(unittest.TestCase):
    def test_a_name_the_owner_typed_is_kept(self):
        lines = [Line(1, 5, "một"), Line(5, 9, "hai", "Mai", True), Line(9, 12, "ba", "Tú", True)]
        text = "[00:01] @Lan: một\n[00:05] @Lan: hai\n[00:09] ~Hoa: ba\n"
        tr.adopt_names(text, lines)
        self.assertEqual(tr.refresh(text, lines), "[00:01] @Lan: một\n[00:05] @Lan: hai\n[00:09] ~Tú: ba\n")

    def test_a_name_the_owner_took_out_is_gone(self):
        lines = [Line(1, 5, "một", "Lan"), Line(5, 9, "hai", "Lan")]
        text = "[00:01] ?: một\n[00:05] @Lan: hai\n"
        tr.adopt_names(text, lines)
        self.assertEqual(tr.refresh(text, lines), text)

    def test_a_line_the_owner_deleted_or_added_does_not_shift_names(self):
        lines = [Line(1, 5, "một", "Mai", True), Line(5, 9, "hai", "Lan", True), Line(9, 12, "ba", "Tú", True)]
        text = "[00:01.4] ?: một\n[00:07] ?: thêm\n[00:09] ?: ba\n"
        self.assertEqual(tr.refresh(text, lines), "[00:01.4] ~Mai: một\n[00:07] ?: thêm\n[00:09] ~Tú: ba\n")

    def test_two_lines_in_the_same_second_keep_their_order(self):
        lines = [Line(1, 1.4, "một", "Mai", True), Line(1.4, 5, "hai", "Lan", True)]
        self.assertEqual(tr.refresh("[00:01] ?: một\n[00:01] ?: hai\n", lines),
                         "[00:01] ~Mai: một\n[00:01] ~Lan: hai\n")


class FindLostTest(unittest.TestCase):
    def test_nothing_in_nothing_out(self):
        self.assertEqual(tr.find_lost([], [], PHRASES), [])

    def test_stock_phrase(self):
        lines = [Line(0, 5, "bắt đầu nhé"), Line(5, 35, STOCK), Line(35, 38, "rồi")]
        self.assertEqual(tr.find_lost(lines, [(0, 38)], PHRASES), [(5, 35)])

    def test_a_long_sentence_said_three_times(self):
        lines = [Line(i * 5, i * 5 + 5, "Cái này tuần sau mình làm tiếp.") for i in range(3)]
        self.assertEqual(tr.find_lost(lines, [(0, 15)], PHRASES), [(0, 15)])

    def test_short_agreement_repeated_is_real(self):
        lines = [Line(i * 2, i * 2 + 2, "Đúng rồi") for i in range(5)]
        self.assertEqual(tr.find_lost(lines, [(0, 10)], PHRASES), [])

    def test_a_phrase_said_over_and_over_is_the_model_stuck(self):
        said = [Line(0, 9, "khoan " * 12 + "mình làm tiếp"), Line(9, 12, "xong nhé")]
        self.assertEqual(tr.find_lost(said, [(0, 12)], PHRASES), [])
        stuck = [Line(0, 9, "ông làm " + "đúng rồi " * 20), Line(9, 12, "xong nhé")]
        self.assertEqual(tr.find_lost(stuck, [(0, 12)], PHRASES), [(0, 9)])

    def test_all_the_model_heard_at_once_is_heard_again_when_it_got_stuck(self):
        lines = [Line(0, 20, "trước"), Line(20, 25, "ông làm đúng rồi"), Line(25, 30, "đúng rồi " * 12 + "đúng"),
                 Line(30, 34, "rồi " + "đúng rồi " * 9), Line(34, 40, "cái gì cái đấy"), Line(40, 60, "sau")]
        self.assertEqual(tr.find_lost(lines, [(0, 60)], PHRASES, [(0, 20), (20, 40), (40, 60)]), [(20, 40)])

    def test_few_words_over_a_lot_of_speech(self):
        lines = [Line(0, 30, "ừ để anh xem")]
        self.assertEqual(tr.find_lost(lines, [(0, 28)], PHRASES), [(0, 30)])
        self.assertEqual(tr.find_lost(lines, [(0, 5)], PHRASES), [])

    def test_speech_no_line_covers(self):
        lines = [Line(0, 10, "một hai ba"), Line(50, 60, "bốn năm sáu")]
        self.assertEqual(tr.find_lost(lines, [(0, 10), (20, 35), (50, 60)], PHRASES), [(20, 35)])
        self.assertEqual(tr.find_lost(lines, [(0, 10), (50, 60)], PHRASES), [])

    def test_a_long_stretch_without_text_is_heard_again_in_parts(self):
        speech = [(float(at), at + 20.0) for at in range(0, 300, 21)]
        windows = tr.find_lost([], speech, PHRASES)
        self.assertGreater(len(windows), 5)
        self.assertLessEqual(max(end - start for start, end in windows), tr.LONGEST_MERGED_WINDOW)
        self.assertEqual([windows[0][0], windows[-1][1]], [speech[0][0], speech[-1][1]])

    def test_speech_after_the_last_line(self):
        self.assertEqual(tr.find_lost([Line(0, 10, "một hai")], [(0, 30)], PHRASES), [(10, 30)])


class CompactTest(unittest.TestCase):
    def test_neighbours_with_the_same_mark_are_joined(self):
        lines = [Line(0, 4, "một", "Mai", True), Line(4, 8, "hai", "Mai", True), Line(8, 9, "ba", "Mai"),
                 Line(9, 12, "bốn"), Line(12, 15, "năm"), Line(15, 45, "", lost=True), Line(45, 50, "sáu"),
                 Line(70, 75, "bảy"), Line(76, 80, "tám")]
        self.assertEqual(tr.compact(lines).splitlines(), [
            "[00:00] ~Mai: một hai", "[00:08] @Mai: ba", "[00:09] ?: bốn / năm", "[00:15] (lost: 30 s)",
            "[00:45] ?: sáu / bảy", "[01:16] ?: tám"])
        self.assertEqual(lines[0].text, "một")


class TrimLostTest(unittest.TestCase):
    def trim(self, *lines):
        return [(x.start, x.end) for x in tr.trim_lost(list(lines), [(0, 100)]) if x.lost]

    def test_only_the_part_without_text_stays_lost(self):
        self.assertEqual(self.trim(Line(10, 42, "", lost=True), Line(26, 60, "có chữ")), [(10, 26)])
        self.assertEqual(self.trim(Line(10, 42, "", lost=True), Line(20, 30, "có chữ")), [(10, 20), (30, 42)])

    def test_slivers_and_silence_are_dropped(self):
        self.assertEqual(self.trim(Line(10, 42, "", lost=True), Line(10.5, 41.5, "có chữ")), [])
        lines = [Line(10, 42, "", lost=True), Line(20, 42, "có chữ")]
        self.assertEqual([x.lost for x in tr.trim_lost(lines, [(20, 42)])], [False])

    def test_a_lost_line_nothing_overlaps_is_untouched(self):
        self.assertEqual(self.trim(Line(0, 10, "có chữ"), Line(10, 42, "", lost=True)), [(10, 42)])

    def test_two_overlapping_lost_lines_count_once(self):
        self.assertEqual(self.trim(Line(10, 40, "", lost=True), Line(30, 50, "", lost=True)), [(10, 40), (40, 50)])


class PiecesTest(unittest.TestCase):
    def test_a_short_recording_is_one_piece(self):
        self.assertEqual(tr.pieces([(5, 50), (60, 90)], 100, longest=600), [(0, 100)])

    def test_cuts_fall_in_the_middle_of_a_silence(self):
        speech = [(0, 200), (210, 500), (520, 700), (704, 1000)]
        self.assertEqual(tr.pieces(speech, 1010, longest=600), [(0, 510), (510, 1010)])

    def test_a_long_silence_is_cut_too(self):
        for speech in ([(0.0, 10.0), (2410.0, 2420.0)], [(2410.0, 2420.0)], [(0.0, 10.0)]):
            with self.subTest(speech=speech):
                found = tr.pieces(speech, 2420.0)
                self.assertEqual([found[0][0], found[-1][1]], [0.0, 2420.0])
                self.assertEqual([end for _, end in found[:-1]], [start for start, _ in found[1:]])
                self.assertLessEqual(max(end - start for start, end in found), 2 * tr.LONGEST_PIECE)
                self.assertFalse([cut for _, cut in found[:-1] if any(s < cut < e for s, e in speech)])

    def test_speech_without_a_pause_is_not_cut(self):
        self.assertEqual(tr.pieces([(0, 900), (910, 950)], 950, longest=600), [(0, 905), (905, 950)])


class MergeRetryTest(unittest.TestCase):
    lines = [Line(0, 5, "trước"), Line(5, 35, STOCK), Line(35, 40, "sau")]
    bad = [Line(5, 35, STOCK)]

    def merge(self, attempts):
        return tr.merge_retry(self.lines, (5, 35), attempts, [(0, 40)], PHRASES, tr.repeated(self.lines))

    def test_first_clean_attempt_wins(self):
        good = [Line(6, 20, "câu thật"), Line(20, 34, "câu nữa")]
        out = self.merge([self.bad, good, [Line(6, 34, "khác")]])
        self.assertEqual([x.text for x in out], ["trước", "câu thật", "câu nữa", "sau"])

    def test_partly_good_attempt_keeps_its_lines_and_marks_the_rest_lost(self):
        out = self.merge([self.bad, [Line(5, 20, "câu thật"), Line(20, 35, STOCK)]])
        self.assertEqual([(x.start, x.end, x.text, x.lost) for x in out[1:-1]],
                         [(5, 20, "câu thật", False), (20, 35, "", True)])

    def test_all_attempts_bad(self):
        out = self.merge([self.bad, self.bad, []])
        self.assertEqual([(x.start, x.end, x.lost) for x in out[1:-1]], [(5, 35, True)])

    def test_an_attempt_that_got_stuck_too_is_not_a_good_one(self):
        stuck = [Line(5, 15, "câu thật " + "đúng rồi " * 12), Line(15, 34, "đúng rồi " * 12)]
        out = self.merge([stuck, [Line(5, 20, "câu thật"), Line(20, 34, "câu nữa")]])
        self.assertEqual([x.text for x in out], ["trước", "câu thật", "câu nữa", "sau"])
        self.assertEqual([x.lost for x in self.merge([stuck] * 3)], [False, True, False])

    def test_neighbours_heard_by_a_wider_attempt_are_dropped(self):
        real = " ".join(f"câu {number}" for number in range(15))
        out = self.merge([[Line(1, 5, "trước"), Line(5, 34, real), Line(35, 39, "sau")]])
        self.assertEqual([x.text for x in out], ["trước", real, "sau"])

    def test_the_attempt_that_loses_least_speech_wins(self):
        out = self.merge([[Line(5, 35, "ừ")], [Line(5, 20, "câu thật"), Line(20, 34, "câu nữa")]])
        self.assertEqual([x.text for x in out], ["trước", "câu thật", "câu nữa", "sau"])

    def test_few_words_over_a_lot_of_speech_are_kept_and_the_rest_is_lost(self):
        out = self.merge([[Line(5, 35, "ừ để anh xem")]] * 3)
        self.assertEqual([(x.start, x.end, x.text, x.lost) for x in out[1:-1]],
                         [(5, 7, "ừ để anh xem", False), (7, 35, "", True)])

    def test_speech_an_attempt_left_out_is_lost(self):
        out = self.merge([[Line(5, 10, "câu thật")]] * 3)
        self.assertEqual([(x.start, x.end, x.text, x.lost) for x in out[1:-1]],
                         [(5, 10, "câu thật", False), (10, 35, "", True)])

    def test_a_sentence_invented_all_over_the_recording_is_not_a_good_retry(self):
        lines = [Line(i * 10, i * 10 + 10, "Cái này tuần sau mình làm tiếp.") for i in range(4)]
        out, stuck = lines, tr.repeated(lines)
        for line in lines:
            out = tr.merge_retry(out, (line.start, line.end), [[line]], [(0, 40)], PHRASES, stuck)
        self.assertEqual([x.lost for x in out], [True] * 4)


if __name__ == "__main__":
    unittest.main()
