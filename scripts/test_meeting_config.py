#!/usr/bin/env python3
"""Tests for plugins/meeting/scripts/meeting_config.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import meeting_config as mc  # noqa: E402

NOTE = """---
meeting-config: true
recordings: {recordings}
notes: Meetings
index: Meetings/_Index.md
account: work
me: An, Mr An
---

# Meeting config

## Glossary

| Heard as | Write as |
|---|---|
| ESPY | ESB |
| data lac | Data Lake |

## Other

| not | glossary |
|---|---|
| a | b |
"""


class ConfigCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "vault"
        self.overrides = Path(tmp.name) / "runtime" / "paths.json"
        for folder in ("Meetings", "Rec", "Settings"):
            (self.root / folder).mkdir(parents=True)

    def note(self, where="Settings/Meeting config.md", recordings="Rec"):
        path = self.root / where
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(NOTE.format(recordings=recordings), encoding="utf-8")
        return path

    def load(self):
        return mc.load(self.root, self.overrides)

    def assertKind(self, kind, *words):
        with self.assertRaises(mc.ConfigError) as caught:
            self.load()
        self.assertEqual(caught.exception.kind, kind)
        for word in words:
            self.assertIn(word, caught.exception.detail)


class LoadTest(ConfigCase):
    def test_reads_the_note_from_a_subfolder(self):
        path = self.note()
        cfg = self.load()
        self.assertEqual(cfg.path, path)
        self.assertEqual(cfg.recordings, self.root / "Rec")
        self.assertEqual(cfg.notes, self.root / "Meetings")
        self.assertEqual(cfg.index, self.root / "Meetings/_Index.md")
        self.assertIsNone(cfg.people)
        self.assertEqual((cfg.language, cfg.lunar_dates, cfg.account), ("vi", True, "work"))
        self.assertEqual(cfg.me, "An, Mr An")
        self.assertEqual(cfg.glossary, [("ESPY", "ESB"), ("data lac", "Data Lake")])

    def test_no_note(self):
        self.assertKind("missing")

    def test_a_note_in_a_hidden_folder_does_not_count(self):
        self.note(".trash/Meeting config.md")
        self.assertKind("missing")

    def test_two_notes_are_both_named(self):
        self.note()
        self.note("Other/Copy.md")
        self.assertKind("multiple", "Meeting config.md", "Copy.md")

    def test_a_required_key_left_empty(self):
        self.note(recordings="")
        self.assertKind("invalid", "recordings")

    def test_home_paths_expand(self):
        old = os.environ["HOME"]
        os.environ["HOME"] = str(self.root)
        self.addCleanup(os.environ.__setitem__, "HOME", old)
        self.note(recordings='"~/Rec"')
        self.assertEqual(self.load().recordings, self.root / "Rec")

    def test_a_folder_missing_on_this_machine_until_overridden(self):
        self.note(recordings="/nowhere/Rec")
        self.assertKind("folder-not-found", "recordings", "/nowhere/Rec")
        mc.set_override(self.overrides, "recordings", self.root / "Rec")
        self.assertEqual(self.load().recordings, self.root / "Rec")

    def test_accents_in_either_unicode_form(self):
        folder = self.root / unicodedata.normalize("NFC", "Bản ghi họp")
        folder.mkdir()
        self.note(recordings=unicodedata.normalize("NFD", "Bản ghi họp"))
        self.assertTrue(self.load().recordings.samefile(folder))


class NextRecordingTest(ConfigCase):
    def audio(self, name, age):
        path = self.root / "Rec" / name
        path.write_bytes(b"x")
        os.utime(path, (1_800_000_000 - age,) * 2)
        return path

    def test_newest_recording_no_note_mentions(self):
        self.note()
        self.audio("Weekly 3.m4a", 10)
        older = self.audio("Weekly 2.MP3", 20)
        self.audio("notes.txt", 0)
        (self.root / "Meetings/a.md").write_text("Recording: Weekly 3.m4a", encoding="utf-8")
        self.assertEqual(mc.next_recording(self.load()), older)
        (self.root / "Meetings/b.md").write_text("Recording: Weekly 2.MP3", encoding="utf-8")
        self.assertIsNone(mc.next_recording(self.load()))

    def test_a_longer_name_does_not_cover_a_shorter_one(self):
        self.note()
        short = self.audio("Weekly 1.m4a", 10)
        (self.root / "Meetings/a.md").write_text("Recording: Weekly 12.m4a", encoding="utf-8")
        self.assertEqual(mc.next_recording(self.load()), short)

    def test_a_name_that_ends_in_another_name_does_not_cover_it(self):
        self.note()
        plain = self.audio("Recording.m4a", 10)
        self.audio("Zoom Recording.m4a", 0)
        (self.root / "Meetings/a.md").write_text("Recording: Zoom Recording.m4a", encoding="utf-8")
        self.assertEqual(mc.next_recording(self.load()), plain)

    def test_the_word_before_the_file_name_does_not_count_as_the_name(self):
        self.note()
        plain = self.audio("Recording.m4a", 10)
        (self.root / "Meetings/a.md").write_text("Recording: Weekly 1.m4a", encoding="utf-8")
        self.assertEqual(mc.next_recording(self.load()), plain)


class CliTest(ConfigCase):
    def run_cli(self, *args):
        env = {**os.environ, "MEETING_PLUGIN_HOME": str(self.overrides.parent)}
        return subprocess.run([sys.executable, str(SCRIPTS / "meeting_config.py"), *args],
                              capture_output=True, text=True, env=env)

    def test_show_override_and_error(self):
        out = self.run_cli("show", str(self.root))
        self.assertEqual((out.returncode, out.stdout[:14]), (0, "ERROR missing:"))
        self.note(recordings="/nowhere")
        self.assertIn("ERROR folder-not-found: recordings", self.run_cli("show", str(self.root)).stdout)
        self.run_cli("override", "recordings", str(self.root / "Rec"))
        shown = json.loads(self.run_cli("show", str(self.root)).stdout)
        self.assertEqual(shown["recordings"], str(self.root / "Rec"))
        self.assertEqual(shown["glossary"][0], ["ESPY", "ESB"])
        self.assertEqual(self.run_cli("next", str(self.root)).stdout, "NONE\n")


if __name__ == "__main__":
    unittest.main()
