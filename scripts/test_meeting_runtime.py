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
        self.home, self.web = root / "home", root / "web"
        models = {}
        for name, model in runtime.MODELS.items():
            for file in model.files:
                path = self.web / name / file
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(f"{name} {file}".encode())
            models[name] = model._replace(url=(self.web / name).as_uri() + "/", megabytes=1000,
                                          sha256=sha(f"{name} model.safetensors".encode()))
        (self.web / "voice.onnx").write_bytes(b"voice")
        self.made = []
        self.patch(HOME=self.home, MODELS=models, make_venv=self.make_venv, gpu=lambda: False,
                   VOICE_URL=(self.web / "voice.onnx").as_uri(), VOICE_SHA256=sha(b"voice"))

    def make_venv(self, kind):
        self.made.append(kind)
        runtime.python().parent.mkdir(parents=True, exist_ok=True)
        runtime.python().touch()
        runtime.venv_stamp().write_text(runtime.packages_id(kind))

    def patch(self, **values):
        patcher = mock.patch.multiple(runtime, **values)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_empty_home_misses_everything(self):
        self.assertEqual(runtime.status(), {
            "packages": "missing", "voice": "missing", "speakers": "missing", "small": "missing", "gpu": False,
            "download_mb": runtime.PACKAGES_MB["cpu"] + runtime.VOICE_MB + 2000})

    def test_install_then_nothing_left_to_do(self):
        runtime.install()
        self.assertEqual(runtime.status(),
                         {"packages": "ok", "voice": "ok", "speakers": "ok", "small": "ok", "gpu": False, "download_mb": 0})
        self.assertFalse(runtime.model_dir("large").exists())
        with mock.patch.object(runtime, "fetch", side_effect=AssertionError("downloaded again")):
            runtime.install()
        self.assertEqual(self.made, ["cpu"])

    def test_nothing_is_downloaded_when_the_virtualenv_cannot_be_made(self):
        self.patch(make_venv=mock.Mock(side_effect=runtime.InstallError("needs uv")))
        with (mock.patch.object(runtime, "fetch") as fetch, self.assertRaises(runtime.InstallError)):
            runtime.install()
        fetch.assert_not_called()

    def test_a_card_adds_the_large_model_and_keeps_the_small_one_to_fall_back_on(self):
        self.patch(gpu=lambda: True)
        runtime.install()
        self.assertEqual([runtime.status()[key] for key in ("packages", "small", "large")], ["ok"] * 3)
        self.assertEqual(self.made, ["gpu"])

    def test_a_card_added_later_needs_other_packages(self):
        runtime.install()
        self.patch(gpu=lambda: True)
        self.assertEqual([runtime.status()[key] for key in ("packages", "small", "large")], ["missing", "ok", "missing"])

    def test_a_card_that_is_gone_needs_nothing_new(self):
        self.patch(gpu=lambda: True)
        runtime.install()
        self.patch(gpu=lambda: False)
        self.assertEqual(runtime.status()["download_mb"], 0)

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

    def test_other_package_versions_count_as_missing(self):
        runtime.install()
        runtime.venv_stamp().write_text("older")
        self.assertEqual(runtime.status()["packages"], "missing")


class GpuTest(unittest.TestCase):
    def test_only_a_card_with_room_for_the_large_model(self):
        for out, expected in (("12288\n", True), ("4096\n", False), ("4096\n12288\n", True), ("[N/A]\n", False), ("", False)):
            with self.subTest(out=out), mock.patch.object(runtime.subprocess, "run", return_value=mock.Mock(stdout=out)):
                self.assertIs(runtime.gpu(), expected)

    def test_no_driver(self):
        with mock.patch.object(runtime.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(runtime.gpu())


class VenvTest(unittest.TestCase):
    def commands(self, kind, uv):
        with (tempfile.TemporaryDirectory() as tmp, mock.patch.object(runtime, "HOME", Path(tmp)),
              mock.patch.object(runtime.shutil, "which", return_value=uv), mock.patch.object(runtime, "PYTHON_VERSION", (3, 0)),
              mock.patch.object(runtime.subprocess, "run") as run):
            (Path(tmp) / "venv").mkdir()
            runtime.make_venv(kind)
            return run.call_args.args[0]

    def test_without_a_card_the_small_build_of_pytorch_is_installed(self):
        self.assertIn("--torch-backend", self.commands("cpu", "/bin/uv"))
        self.assertIn(runtime.TORCH_CPU, self.commands("cpu", None))
        for uv in ("/bin/uv", None):
            self.assertFalse({"--torch-backend", runtime.TORCH_CPU} & set(self.commands("gpu", uv)))


if __name__ == "__main__":
    unittest.main()
