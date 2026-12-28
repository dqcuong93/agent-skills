#!/usr/bin/env python3
"""Tests for the parts of plugins/meeting/scripts/pipeline.py that need no speech packages."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pipeline  # noqa: E402
import voices  # noqa: E402

A, B = [1.0, 0.0], [0.0, 1.0]
TRANSCRIPT = "# Weekly\n\n[00:00] ?: xin chào\n[00:05] ?: tôi đồng ý\n[00:10] ?: xong nhé\n"


class PipelineCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.audio = self.root / "Họp tuần 1.m4a"
        self.audio.write_bytes(b"not audio")
        self.text = self.root / "Họp tuần 1 transcript.md"
        self.store = self.root / "voices.json"

    def cached(self):
        self.text.write_text(TRANSCRIPT, encoding="utf-8")
        lines = [{"start": s, "end": s + 5, "text": t} for s, t in ((0, "xin chào"), (5, "tôi đồng ý"), (10, "xong nhé"))]
        path = pipeline.cache_path(self.audio, self.home)
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"lines": lines, "vectors": [A, B, B], "speakers": [-1, -1, -1], "once": {}}))
        return path

    def know(self, name, vector):
        store = voices.Store.load(self.store)
        store.add(name, vector, agreed="2027-01-04", source="s")
        store.save()

    def cli(self, *args):
        env = {**os.environ, "MEETING_PLUGIN_HOME": str(self.home)}
        return subprocess.run([sys.executable, str(SCRIPTS / "pipeline.py"), *map(str, args)],
                              capture_output=True, text=True, env=env)

    def names(self):
        return [x.split("] ")[1].split(":")[0] for x in self.text.read_text(encoding="utf-8").splitlines()[2:]]


class NamingTest(PipelineCase):
    def test_relabel_changes_names_and_nothing_else(self):
        self.cached()
        self.know("Mai", A)
        out = self.cli("relabel", self.audio, "--voices", self.store)
        self.assertEqual(out.stdout.splitlines()[-1], "DONE lines=3 lost=0 named=1 unknown=2")
        self.assertEqual(self.text.read_text(encoding="utf-8"), TRANSCRIPT.replace("[00:00] ?:", "[00:00] ~Mai:"))

    def test_confirming_someone_who_agreed_adds_a_sample(self):
        self.cached()
        self.know("Lan", A)
        self.cli("confirm", self.audio, "00:05", "Lan", "--voices", self.store)
        self.assertEqual(self.names(), ["~Lan", "@Lan", "~Lan"])
        self.assertEqual(voices.Store.load(self.store).people()["Lan"], [A, B])

    def test_confirming_someone_who_did_not_agree_stores_nothing_outside_this_recording(self):
        cache = self.cached()
        self.cli("confirm", self.audio, "00:05", "Lan", "--voices", self.store)
        self.assertEqual(self.names(), ["?", "@Lan", "~Lan"])
        self.assertFalse(self.store.exists())
        self.cli("relabel", self.audio, "--voices", self.store)
        self.assertEqual(self.names(), ["?", "@Lan", "~Lan"])
        self.cli("finish", self.audio)
        self.assertFalse(cache.exists())

    def test_confirming_a_time_with_no_line(self):
        self.cached()
        self.assertIn("ERROR no line at 00:07", self.cli("confirm", self.audio, "00:07", "Lan", "--voices", self.store).stdout)

    def test_confirming_when_two_lines_start_in_the_same_second(self):
        path = self.cached()
        cache = json.loads(path.read_text())
        cache["lines"][1]["start"] = 0.6
        path.write_text(json.dumps(cache))
        self.text.write_text("[00:00] ?: xin chào\n[00:00] ?: tôi đồng ý\n[00:10] ?: xong nhé\n", encoding="utf-8")
        confirm = ("confirm", self.audio, "00:00", "Lan", "--voices", self.store)
        out = self.cli(*confirm).stdout
        self.assertIn("1: xin chào | 2: tôi đồng ý", out)
        self.assertNotIn("Lan", self.text.read_text(encoding="utf-8"))
        self.assertIn("ERROR no line 3", self.cli(*confirm, "--line", "3").stdout)
        self.cli(*confirm, "--line", "2")
        self.assertIn("[00:00] @Lan: tôi đồng ý", self.text.read_text(encoding="utf-8"))
        self.assertIn("[00:00] ?: xin chào", self.text.read_text(encoding="utf-8"))

    def test_a_name_typed_into_the_transcript_survives_until_it_is_confirmed_as_someone_else(self):
        self.cached()
        self.text.write_text(TRANSCRIPT.replace("[00:05] ?:", "[00:05] @Tú:"), encoding="utf-8")
        self.cli("relabel", self.audio, "--voices", self.store)
        self.assertEqual(self.names(), ["?", "@Tú", "?"])
        self.cli("confirm", self.audio, "00:05", "Lan", "--voices", self.store)
        self.assertEqual(self.names(), ["?", "@Lan", "~Lan"])

    def test_relabel_without_a_run(self):
        self.assertIn("ERROR nothing cached", self.cli("relabel", self.audio, "--voices", self.store).stdout)


class VoiceTest(PipelineCase):
    def cached(self):
        path = super().cached()
        cache = json.loads(path.read_text())
        for line, start in zip(cache["lines"], (0, 70, 140), strict=True):
            line.update(start=start, end=start + 70)
        path.write_text(json.dumps(cache))
        self.text.write_text("[00:00] ?: xin chào\n[01:10] ?: tôi đồng ý\n[02:20] ?: xong nhé\n", encoding="utf-8")
        return path

    def marks(self):
        return [x.split("] ")[1].split(":")[0] for x in self.text.read_text(encoding="utf-8").splitlines()]

    def call(self, command, *args):
        return self.cli(command, self.audio, *args, "--voices", self.store).stdout

    def test_unknown_voices_are_reported_until_named(self):
        self.cached()
        out = self.call("relabel")
        self.assertIn("VOICE 1 unknown, 2.3 min, listen at 01:10, 02:20\nVOICE 2 unknown, 1.2 min, listen at 00:00\n", out)
        out = self.call("name-voice", 1, "Lan")
        self.assertEqual(self.marks(), ["?", "~Lan", "~Lan"])
        self.assertNotIn("VOICE 1", out)
        self.assertIn("VOICE 2", out)
        self.assertIn("THIS RECORDING ONLY Lan\n", out)
        self.assertFalse(self.store.exists())

    def test_naming_a_voice_again_replaces_the_name(self):
        self.cached()
        self.call("name-voice", 1, "Lan")
        self.assertIn("THIS RECORDING ONLY Mai\n", self.call("name-voice", 1, "Mai"))
        self.assertEqual(self.marks(), ["?", "~Mai", "~Mai"])

    def test_no_such_voice(self):
        self.cached()
        self.assertIn("ERROR no voice 3", self.call("name-voice", 3, "Lan"))

    def test_keeping_needs_a_date_and_then_nothing_is_left_for_this_recording_only(self):
        self.cached()
        self.call("name-voice", 1, "Lan")
        self.assertIn("ERROR no stored agreement from Lan", self.call("keep", "Lan"))
        self.assertFalse(self.store.exists())
        out = self.call("keep", "Lan", "--agreed", "2027-01-04")
        self.assertNotIn("THIS RECORDING ONLY", out)
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [B]})
        self.assertEqual(self.marks(), ["?", "~Lan", "~Lan"])
        self.assertIn("ERROR no sample of Mai", self.call("keep", "Mai", "--agreed", "2027-01-04"))

    def test_someone_stored_as_one_line_is_offered_and_kept_as_the_average_of_their_voice(self):
        path = self.cached()
        cache = json.loads(path.read_text())
        cache["vectors"][1:] = [[0.6, 0.8], [0.0, 1.0]]
        path.write_text(json.dumps(cache))
        self.know("Lan", B)
        average = voices.mean([[0.6, 0.8], [0.0, 1.0]])
        self.assertIn("BETTER SAMPLE Lan\n", self.call("relabel"))
        self.assertNotIn("BETTER SAMPLE", self.call("keep", "Lan"))
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [average]})
        self.assertEqual(self.marks(), ["?", "~Lan", "~Lan"])
        self.call("confirm", "02:20", "Lan")
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [average]})

    def test_naming_someone_who_agreed_does_not_ask_for_agreement_again(self):
        self.cached()
        self.know("Lan", A)
        out = self.call("name-voice", 1, "Lan")
        self.assertIn("BETTER SAMPLE Lan\n", out)
        self.assertNotIn("THIS RECORDING ONLY", out)
        self.assertNotIn("BETTER SAMPLE", self.call("keep", "Lan"))
        self.assertEqual(voices.Store.load(self.store).agreed("Lan"), "2027-01-04")

    def test_the_text_for_reading_is_shorter_and_goes_away(self):
        self.cached()
        path = Path(self.call("relabel").split("READ ")[1].splitlines()[0])
        self.assertEqual(path.read_text(encoding="utf-8"), self.text.read_text(encoding="utf-8"))
        self.cli("finish", self.audio)
        self.assertEqual(list(path.parent.iterdir()), [])


class PickedTest(unittest.TestCase):
    def test_only_a_stretch_inside_the_recording(self):
        with mock.patch.object(pipeline.Listener, "__init__", lambda self, samples: setattr(self, "samples", samples)), \
             mock.patch.object(pipeline.Listener, "vector", lambda self, spans: spans):
            listener = pipeline.Listener(range(20 * pipeline.RATE))
            self.assertEqual(listener.picked("00:10", "00:20"), [(10, 20)])
            for start, end in (("00:10", "00:05"), ("00:10", "10.02"), ("00:15", "00:25"), ("01:00", "01:10")):
                with self.subTest(start=start, end=end), self.assertRaises(pipeline.PipelineError):
                    listener.picked(start, end)


class AddVoiceTest(PipelineCase):
    def test_someone_removed_while_decoding_does_not_come_back(self):
        self.know("Mai", A)

        def decode(audio):
            store = voices.Store.load(self.store)
            store.remove("Mai")
            store.save()

        listener = mock.Mock(return_value=mock.Mock(picked=lambda start, end: B))
        args = argparse.Namespace(command="add-voice", audio=self.audio, voices=self.store, name="Lan",
                                  start="0", end="5", agreed="2027-01-04")
        with mock.patch.multiple(pipeline, decode=decode, Listener=listener), mock.patch("builtins.print"):
            pipeline.execute(args)
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [B]})


    def test_a_stretch_is_refused_beside_an_average(self):
        store = voices.Store.load(self.store)
        store.add_averages("Lan", [A], agreed="2027-01-04", source="1.m4a")
        store.save()
        args = argparse.Namespace(command="add-voice", audio=self.audio, voices=self.store, name="Lan",
                                  start="0", end="5", agreed="2027-01-04")
        with self.assertRaisesRegex(pipeline.PipelineError, "already has a better sample"):
            pipeline.execute(args)
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [A]})


class SpeakerTest(PipelineCase):
    def test_a_line_that_is_like_nobody_takes_the_name_of_its_speaker(self):
        path = self.cached()
        cache = json.loads(path.read_text())
        cache["vectors"][1] = [-1.0, 0.0]
        for line, words in zip(cache["lines"], ("một hai ba bốn năm", "ừ", "sáu bảy"), strict=True):
            line["text"] = words
        path.write_text(json.dumps({**cache, "speakers": [0, 0, 1]}))
        self.know("Mai", A)
        self.cli("relabel", self.audio, "--voices", self.store)
        self.assertEqual(self.names(), ["~Mai", "~Mai", "?"])


class RunTest(PipelineCase):
    def test_no_runtime(self):
        out = self.cli("run", self.audio, "--voices", self.store)
        self.assertEqual((out.returncode, out.stdout), (2, "ERROR runtime missing\n"))
        self.assertFalse(self.text.exists())

    def test_a_finished_run_needs_no_runtime(self):
        self.cached()
        self.know("Mai", A)
        out = self.cli("run", self.audio, "--voices", self.store)
        self.assertEqual(out.stdout.splitlines()[-1] + "\n", "DONE lines=3 lost=0 named=1 unknown=2\n")

    def test_a_language_the_models_do_not_know(self):
        args = argparse.Namespace(command="run", audio=self.audio, voices=self.store, language="xx")
        with self.assertRaisesRegex(pipeline.PipelineError, "language xx is not supported"):
            pipeline.execute(args)

    def test_a_missing_recording(self):
        self.assertIn("ERROR no such recording", self.cli("run", self.root / "x.m4a", "--voices", self.store).stdout)

    def test_a_transcript_in_another_format_is_not_a_silent_meeting(self):
        self.text.write_text("00:10 xin chào\n", encoding="utf-8")
        with (mock.patch.object(pipeline, "load_cache", return_value=None),
              mock.patch.object(pipeline, "decode", return_value=[]),
              self.assertRaisesRegex(pipeline.PipelineError, "move it away")):
            pipeline.run(self.audio, "vi")

    def test_someone_removed_during_the_run_is_not_named(self):
        path = self.cached()
        self.know("Mai", A)

        def run(audio, language):
            store = voices.Store.load(self.store)
            store.remove("Mai")
            store.save()
            return pipeline.load_cache(audio)

        args = argparse.Namespace(command="run", audio=self.audio, voices=self.store, language="vi")
        with (mock.patch.object(pipeline, "cache_path", lambda audio, home=None: path),
              mock.patch.object(pipeline, "run", run), mock.patch("builtins.print")):
            pipeline.execute(args)
        self.assertEqual(self.names(), ["?", "?", "?"])

    def test_the_cache_folder_is_private(self):
        self.cached()
        self.cli("relabel", self.audio, "--voices", self.store)
        self.assertEqual(self.home.stat().st_mode & 0o777, 0o700)

    def test_a_transcript_moved_away_is_made_again(self):
        path = self.cached()
        self.text.unlink()
        with (mock.patch.object(pipeline, "cache_path", return_value=path),
              mock.patch.object(pipeline, "decode", side_effect=pipeline.PipelineError("started over")),
              self.assertRaisesRegex(pipeline.PipelineError, "started over")):
            pipeline.run(self.audio, "vi")


class ModelTest(unittest.TestCase):
    def transcribe(self, gpu, fails=()):
        used = []

        def listen_to_all(samples, language, name, talking):
            used.append(name)
            if name in fails:
                raise RuntimeError("CUDA out of memory. Tried to allocate 1 GiB. Long details")
            return [name]

        with (mock.patch.object(pipeline.runtime, "gpu", return_value=gpu), mock.patch("builtins.print") as printed,
              mock.patch.object(pipeline, "listen_to_all", listen_to_all)):
            return pipeline.transcribe([], "vi", None), used, " ".join(str(call.args[0]) for call in printed.call_args_list)

    def test_the_large_model_only_with_a_card(self):
        self.assertEqual(self.transcribe(gpu=True)[:2], (["large"], ["large"]))
        self.assertEqual(self.transcribe(gpu=False), (["small"], ["small"], ""))

    def test_a_card_that_fails_midway_falls_back_to_the_small_model_and_says_so(self):
        lines, used, printed = self.transcribe(gpu=True, fails=("large",))
        self.assertEqual((lines, used), (["small"], ["large", "small"]))
        self.assertIn("WARNING the graphics card could not be used (CUDA out of memory)", printed)

    def test_a_failure_of_the_small_model_is_not_hidden(self):
        with self.assertRaises(RuntimeError):
            self.transcribe(gpu=False, fails=("small",))


class HeardTest(unittest.TestCase):
    """`listen_to_all` with everything that needs a speech package replaced."""

    def listen(self, *lines):
        vad = mock.Mock(get_speech_timestamps=lambda samples, options: [{"start": 0, "end": 8 * pipeline.RATE}])
        model = mock.Mock(batch=1, listen=mock.Mock(return_value=list(lines)))
        with (mock.patch.dict(sys.modules, {"faster_whisper": mock.Mock(), "faster_whisper.vad": vad}),
              mock.patch.object(pipeline, "Recognizer", return_value=model)):
            return pipeline.listen_to_all(range(8 * pipeline.RATE), "vi", "small", None), model.listen.call_count

    def test_a_stock_sentence_somebody_really_said_is_kept(self):
        said = pipeline.tr.Line(0, 7, "bên marketing đã đăng ký kênh bán hàng mới cho kho")
        self.assertEqual(self.listen(said), ([said], 1))

    def test_a_piece_the_model_got_stuck_on_is_heard_again(self):
        stuck = pipeline.tr.Line(2, 5, "đúng rồi " * 20)
        lines, calls = self.listen(pipeline.tr.Line(0, 2, "xong rồi"), stuck)
        self.assertEqual(([line.lost for line in lines], calls), ([False, True], 5))

    def test_hearing_again_keeps_to_the_window(self):
        spans, window = [(1.0, 9.0)], (2.0, 8.0)
        model = mock.Mock(samples=range(20 * pipeline.RATE), language="vi", torch=mock.MagicMock())
        model.processor.apply_transcription_request.return_value.to.return_value = {"attention_mask": None}
        model.processor.align_word_timestamps.return_value = [None]
        model.talking.cut = lambda words: [words]
        words = [(1.0, 1.9, "trước"), (2.1, 7.0, "câu"), (8.1, 8.9, "sau")]
        with mock.patch.object(pipeline, "timed_words", return_value=words):
            self.assertEqual([line.text for line in pipeline.Recognizer.listen(model, spans)], ["trước câu", "sau"])
            self.assertEqual([line.text for line in pipeline.Recognizer.listen(model, spans, window)], ["câu"])


class TimedWordsTest(unittest.TestCase):
    def test_times_are_in_the_recording_and_a_word_without_one_is_kept(self):
        found = {"chunks": [{"text": "xin", "timestamp": (0.5, 1.0)}, {"text": "nhé", "timestamp": (2.0, 2.5)}],
                 "unaligned_words": [{"text": "chào", "index": 1}, {"text": "bạn", "index": 3}]}
        self.assertEqual(pipeline.timed_words(found, (100.0, 125.0)),
                         [(100.5, 101.0, "xin"), (101.0, 101.0, "chào"), (102.0, 102.5, "nhé"), (102.5, 102.5, "bạn")])

    def test_only_untimed_words(self):
        self.assertEqual(pipeline.timed_words({"chunks": [], "unaligned_words": [{"text": "ừ", "index": 0}]}, (7.0, 9.0)),
                         [(7.0, 7.0, "ừ")])


class TimeTest(unittest.TestCase):
    def test_minutes_or_seconds(self):
        self.assertEqual([pipeline.seconds(x) for x in ("67:20", "1:07:20", "12.5")], [4040, 4040, 12.5])


if __name__ == "__main__":
    unittest.main()
