#!/usr/bin/env python3
"""Tests for plugins/meeting/scripts/runtime.py: temporary home, file:// downloads, no packages installed."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "meeting" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import runtime  # noqa: E402


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.home, self.web, self.existing = root / "home", root / "web", root / "existing"
        self.web.mkdir()
        self.existing.mkdir()
        for name in runtime.WHISPER_FILES:
            (self.web / name).write_bytes(name.encode())
            (self.existing / name).write_bytes(name.encode())
        (self.web / "voice.onnx").write_bytes(b"voice")
        self.patch(HOME=self.home, WHISPER_URL=self.web.as_uri() + "/", WHISPER_SHA256=sha(b"model.bin"),
                   VOICE_URL=(self.web / "voice.onnx").as_uri(), VOICE_SHA256=sha(b"voice"))
        self.made = []
        self.patch(make_venv=lambda: (self.made.append(1), runtime.python().parent.mkdir(parents=True),
                                      runtime.python().touch(), runtime.venv_stamp().write_text(runtime.PACKAGES_ID)))

    def patch(self, **values):
        patcher = mock.patch.multiple(runtime, **values)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_empty_home_misses_everything(self):
        status = runtime.status()
        self.assertEqual([status[k] for k in ("venv", "whisper", "voice")], ["missing"] * 3)
        self.assertGreater(status["download_mb"], 1600)

    def test_install_then_nothing_left_to_do(self):
        runtime.install()
        self.assertEqual(runtime.status(), {"venv": "ok", "whisper": "ok", "voice": "ok", "download_mb": 0})
        with mock.patch.object(runtime, "fetch", side_effect=AssertionError("downloaded again")):
            runtime.install()
        self.assertEqual(len(self.made), 1)

    def test_a_wrong_checksum_leaves_no_file(self):
        self.patch(VOICE_SHA256="0" * 64)
        with self.assertRaises(runtime.InstallError):
            runtime.install()
        self.assertEqual(runtime.status()["voice"], "missing")
        self.assertEqual([p.name for p in self.home.rglob("*voice*")], [])

    def test_a_download_cut_off_leaves_no_file(self):
        response = mock.MagicMock(headers={"Content-Length": "1000"}, read=mock.Mock(side_effect=[b"8 bytes.", b""]))
        response.__enter__.return_value = response
        with (mock.patch.object(runtime.urllib.request, "urlopen", return_value=response),
              self.assertRaisesRegex(runtime.InstallError, "cut off")):
            runtime.fetch("https://example.com/config.json", self.home / "config.json")
        self.assertEqual(list(self.home.iterdir()), [])

    def test_an_existing_whisper_folder_is_linked(self):
        self.patch(WHISPER_URL="file:///nowhere/")
        runtime.install(whisper_from=self.existing)
        self.assertEqual(runtime.whisper_dir().resolve(), self.existing.resolve())

    def test_an_existing_folder_with_another_model_is_refused(self):
        (self.existing / "model.bin").write_bytes(b"other")
        with self.assertRaises(runtime.InstallError):
            runtime.install(whisper_from=self.existing)
        self.assertEqual(runtime.status()["whisper"], "missing")

    def test_a_link_to_a_model_folder_that_is_gone_is_replaced_by_a_download(self):
        runtime.whisper_dir().parent.mkdir(parents=True)
        runtime.whisper_dir().symlink_to(self.home / "gone", target_is_directory=True)
        runtime.install()
        self.assertEqual(runtime.status()["whisper"], "ok")

    def test_other_package_versions_count_as_missing(self):
        runtime.install()
        runtime.venv_stamp().write_text("older")
        self.assertEqual(runtime.status()["venv"], "missing")


if __name__ == "__main__":
    unittest.main()
