#!/usr/bin/env python3
"""Tests for the parts of plugins/meeting/scripts/pipeline.py that need no speech packages."""

from __future__ import annotations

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
        path.write_text(json.dumps({"lines": lines, "vectors": [A, B, B], "once": {}}))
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


class PickedTest(unittest.TestCase):
    def test_only_a_stretch_inside_the_recording(self):
        with mock.patch.object(pipeline.Listener, "__init__", lambda self, samples: setattr(self, "samples", samples)), \
             mock.patch.object(pipeline.Listener, "vector", lambda self, start, end: [start, end]):
            listener = pipeline.Listener(range(20 * pipeline.RATE))
            self.assertEqual(listener.picked("00:10", "00:20"), [10, 20])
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
        args = mock.Mock(command="add-voice", audio=self.audio, voices=self.store, start="0", end="5", agreed="2027-01-04")
        args.name = "Lan"
        with mock.patch.multiple(pipeline, decode=decode, Listener=listener), mock.patch("builtins.print"):
            pipeline.execute(args)
        self.assertEqual(voices.Store.load(self.store).people(), {"Lan": [B]})


class RunTest(PipelineCase):
    def test_no_runtime(self):
        out = self.cli("run", self.audio, "--voices", self.store)
        self.assertEqual((out.returncode, out.stdout), (2, "ERROR runtime missing\n"))
        self.assertFalse(self.text.exists())

    def test_a_finished_run_needs_no_runtime(self):
        self.cached()
        self.know("Mai", A)
        out = self.cli("run", self.audio, "--voices", self.store)
        self.assertEqual(out.stdout, "DONE lines=3 lost=0 named=1 unknown=2\n")

    def test_a_missing_recording(self):
        self.assertIn("ERROR no such recording", self.cli("run", self.root / "x.m4a", "--voices", self.store).stdout)


    def test_a_transcript_moved_away_is_made_again(self):
        path = self.cached()
        self.text.unlink()
        with (mock.patch.object(pipeline, "cache_path", return_value=path),
              mock.patch.object(pipeline, "decode", side_effect=pipeline.PipelineError("started over")),
              self.assertRaisesRegex(pipeline.PipelineError, "started over")):
            pipeline.run(self.audio, "vi")


class TimeTest(unittest.TestCase):
    def test_minutes_or_seconds(self):
        self.assertEqual([pipeline.seconds(x) for x in ("67:20", "1:07:20", "12.5")], [4040, 4040, 12.5])


if __name__ == "__main__":
    unittest.main()
