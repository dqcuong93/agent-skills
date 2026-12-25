#!/usr/bin/env python3
"""Check and install what the pipeline needs: a virtualenv and two models. Standard library only.

Usage: runtime.py status | runtime.py install [--whisper-from DIR]

Everything lives in ~/.local/share/meeting-plugin. Nothing is installed without `install`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meeting_config import HOME  # noqa: E402  (sibling module)
from voices import MODEL_ID  # noqa: E402

PYTHON_VERSION = (3, 12)
PACKAGES = (
    "faster-whisper==1.2.1", "av==15.1.0", "ctranslate2==4.9.4",
    "onnxruntime==1.32.0", "numpy==2.5.5", "sherpa-onnx==2.0.4",
)
PACKAGES_ID = "\n".join(PACKAGES)
PACKAGES_MB = 400

WHISPER_URL = (
    "https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/"
    "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/"
)
WHISPER_FILES = ("config.json", "preprocessor_config.json", "tokenizer.json", "vocabulary.json", "model.bin")
WHISPER_SHA256 = "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"
WHISPER_MB = 1620

VOICE_URL = (  # the misspelt release name is the real one
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL_ID}.onnx"
)
VOICE_SHA256 = "f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498"
VOICE_MB = 40


class InstallError(Exception):
    pass


def python() -> Path:
    return HOME / "venv" / "bin" / "python"


def venv_stamp() -> Path:
    return HOME / "venv" / "packages.txt"


def whisper_dir() -> Path:
    return HOME / "models" / "whisper"


def voice_model() -> Path:
    return HOME / "models" / f"{MODEL_ID}.onnx"


def status() -> dict:
    venv = python().exists() and venv_stamp().is_file() and venv_stamp().read_text() == PACKAGES_ID
    whisper = all((whisper_dir() / name).is_file() for name in WHISPER_FILES)
    voice = voice_model().is_file()
    megabytes = (0 if venv else PACKAGES_MB) + (0 if whisper else WHISPER_MB) + (0 if voice else VOICE_MB)
    states = {"venv": venv, "whisper": whisper, "voice": voice}
    return {key: "ok" if ok else "missing" for key, ok in states.items()} | {"download_mb": megabytes}


def _check(path: Path, sha256: str) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    if digest.hexdigest() != sha256:
        raise InstallError(f"checksum mismatch: {path}")


def fetch(url: str, target: Path, sha256: str | None = None) -> None:
    """Download beside the target, verify, then rename, so a file under its final name is complete."""
    print(f"downloading {target.name}", flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, part.open("wb") as file:
            shutil.copyfileobj(response, file, 1 << 20)
            promised = response.headers.get("Content-Length")
        if promised and part.stat().st_size != int(promised):
            raise InstallError(f"{target.name}: the download was cut off")
        if sha256:
            _check(part, sha256)
        part.replace(target)
    except OSError as error:
        raise InstallError(f"{target.name}: {error}") from error
    finally:
        part.unlink(missing_ok=True)


def make_venv() -> None:
    folder = HOME / "venv"
    version = ".".join(map(str, PYTHON_VERSION))
    try:
        if uv := shutil.which("uv"):
            subprocess.run([uv, "venv", "-q", "--clear", "--python", version, str(folder)], check=True)
            subprocess.run([uv, "pip", "install", "-q", "--python", str(python()), *PACKAGES], check=True)
        elif sys.version_info >= PYTHON_VERSION:
            subprocess.run([sys.executable, "-m", "venv", "--clear", str(folder)], check=True)
            subprocess.run([str(python()), "-m", "pip", "install", "-q", *PACKAGES], check=True)
        else:
            raise InstallError(f"needs uv, or Python {version} or newer")
    except subprocess.CalledProcessError as error:
        raise InstallError(f"virtualenv: {error}") from error
    venv_stamp().write_text(PACKAGES_ID)


def install(whisper_from: Path | None = None) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    state = status()
    if state["voice"] == "missing":
        fetch(VOICE_URL, voice_model(), VOICE_SHA256)
    if state["whisper"] == "missing":
        if whisper_dir().is_symlink():  # the folder it points to is gone or incomplete
            whisper_dir().unlink()
        if whisper_from:
            missing = [name for name in WHISPER_FILES if not (whisper_from / name).is_file()]
            if missing:
                raise InstallError(f"{whisper_from} lacks {', '.join(missing)}")
            _check(whisper_from / "model.bin", WHISPER_SHA256)
            whisper_dir().parent.mkdir(parents=True, exist_ok=True)
            if whisper_dir().exists():  # an interrupted download
                shutil.rmtree(whisper_dir())
            whisper_dir().symlink_to(whisper_from.resolve(), target_is_directory=True)
        else:
            for name in WHISPER_FILES:
                fetch(WHISPER_URL + name, whisper_dir() / name, WHISPER_SHA256 if name == "model.bin" else None)
    if state["venv"] == "missing":
        make_venv()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("install").add_argument("--whisper-from", type=Path, help="reuse this model folder")
    args = parser.parse_args()
    if args.command == "install":
        try:
            install(args.whisper_from)
        except InstallError as error:
            print(f"ERROR {error}")
            return 1
    print(json.dumps(status()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
