#!/usr/bin/env python3
"""Check and install what the pipeline needs: a virtualenv, speech models and a voice model. Standard library only.

Usage: runtime.py status | runtime.py install

Everything lives in ~/.local/share/meeting-plugin. Nothing is installed without `install`.
With an NVIDIA card that is big enough, the large speech model is installed beside the small one.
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
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meeting_config import HOME  # noqa: E402  (sibling module)
from voices import MODEL_ID  # noqa: E402

PYTHON_VERSION = (3, 12)
PACKAGES = (
    "transformers==5.27.1", "torch==2.16.0", "torchaudio==2.11.1", "accelerate==1.16.0",
    "faster-whisper==1.2.1", "ctranslate2==4.9.4", "onnxruntime==1.32.0",  # only to decode audio and find speech
    "av==15.1.0", "numpy==2.5.5", "sherpa-onnx==2.0.4",
)
TORCH_CPU = "https://download.pytorch.org/whl/cpu"
PACKAGES_MB = {"cpu": 1300, "gpu": 6000}
GPU_MB = 7500  # the large model takes about 5 GB of the card


class Model(NamedTuple):
    url: str
    sha256: str
    megabytes: int


MODELS = {
    "small": Model(
        "https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano/resolve/d99838e261282b5198596c33d7a106ca66230ff0/",
        "4b59b6cec716eb988ac7e2e519293d42c5ddd6c615f58914849508f6d2bedc14", 920,
    ),
    "large": Model(
        "https://huggingface.co/CohereLabs/cohere-transcribe-2.0/resolve/e7a14c47621a0b2f905fe22e42f601ac0e218201/",
        "fa297096a0ca09110b7d21c89a8987ed5e8bfbd377809221dd45f0da11319e30", 4300,
    ),
}
MODEL_FILES = (
    "config.json", "generation_config.json", "processor_config.json", "tokenizer.json", "tokenizer_config.json",
    "special_tokens_map.json", "chat_template.jinja",
    "alignment_tokenizer/tokenizer.json", "alignment_tokenizer/tokenizer_config.json", "model.safetensors",
)
LANGUAGES = ("ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh")

VOICE_URL = (  # the misspelt release name is the real one
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{MODEL_ID}.onnx"
)
VOICE_SHA256 = "f1ee61be04000b50392a63442e5dd9feaea7e81dddd494d3647cf1c3d88a1498"
VOICE_MB = 40
TURN_URL = (  # pyannote segmentation 3.0: who of the people nearby talks when, without knowing any name
    "https://huggingface.co/csukuangfj/sherpa-onnx-pyannote-segmentation-3-0/resolve/"
    "9403a6902bb58e3d5ae8c7e77c3422de279db2e0/model.onnx"
)
TURN_SHA256 = "220ad67ca923bef2fa91f2390c786097bf305bceb5e261d4af67b38e938e1079"
TURN_MB = 6


class InstallError(Exception):
    pass


def python() -> Path:
    return HOME / "venv" / "bin" / "python"


def venv_stamp() -> Path:
    return HOME / "venv" / "packages.txt"


def model_dir(name: str) -> Path:
    return HOME / "models" / name


def gpu() -> bool:
    """An NVIDIA card with room for the large model."""
    command = [shutil.which("nvidia-smi") or "/usr/lib/wsl/lib/nvidia-smi",
               "--query-gpu=memory.total", "--format=csv,noheader,nounits"]
    try:
        out = subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(int(size) >= GPU_MB for size in out.split() if size.isdigit())


def packages_id(kind: str) -> str:
    return "\n".join((kind, *PACKAGES))


def voice_model() -> Path:
    return HOME / "models" / f"{MODEL_ID}.onnx"


def turn_model() -> Path:
    return HOME / "models" / "pyannote-segmentation-3.0.onnx"


def status() -> dict:
    kind = "gpu" if gpu() else "cpu"
    # packages for a card also work without one, so a card that is briefly gone installs nothing
    installed = venv_stamp().read_text() if python().exists() and venv_stamp().is_file() else ""
    states = {"packages": installed in (packages_id(kind), packages_id("gpu")), "voice": voice_model().is_file(),
              "turns": turn_model().is_file()}
    sizes = {"packages": PACKAGES_MB[kind], "voice": VOICE_MB, "turns": TURN_MB}
    for name in ("small", "large") if kind == "gpu" else ("small",):
        states[name] = all((model_dir(name) / file).is_file() for file in MODEL_FILES)
        sizes[name] = MODELS[name].megabytes
    return {key: "ok" if ok else "missing" for key, ok in states.items()} | {
        "gpu": kind == "gpu", "download_mb": sum(sizes[key] for key, ok in states.items() if not ok)}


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


def make_venv(kind: str) -> None:
    folder = HOME / "venv"
    version = ".".join(map(str, PYTHON_VERSION))
    cpu = kind == "cpu"
    try:
        if uv := shutil.which("uv"):
            subprocess.run([uv, "venv", "-q", "--clear", "--python", version, str(folder)], check=True)
            subprocess.run([uv, "pip", "install", "-q", "--python", str(python()),
                            *(("--torch-backend", "cpu") if cpu else ()), *PACKAGES], check=True)
        elif sys.version_info >= PYTHON_VERSION:
            subprocess.run([sys.executable, "-m", "venv", "--clear", str(folder)], check=True)
            subprocess.run([str(python()), "-m", "pip", "install", "-q",
                            *(("--extra-index-url", TORCH_CPU) if cpu else ()), *PACKAGES], check=True)
        else:
            raise InstallError(f"needs uv, or Python {version} or newer")
    except subprocess.CalledProcessError as error:
        raise InstallError(f"virtualenv: {error}") from error
    venv_stamp().write_text(packages_id(kind))


def install() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    state = status()
    if state["voice"] == "missing":
        fetch(VOICE_URL, voice_model(), VOICE_SHA256)
    if state["turns"] == "missing":
        fetch(TURN_URL, turn_model(), TURN_SHA256)
    for name, model in MODELS.items():
        if state.get(name) == "missing":
            for file in MODEL_FILES:
                fetch(model.url + file, model_dir(name) / file, model.sha256 if file == "model.safetensors" else None)
    if state["packages"] == "missing":
        make_venv("gpu" if state["gpu"] else "cpu")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("install")
    args = parser.parse_args()
    if args.command == "install":
        try:
            install()
        except InstallError as error:
            print(f"ERROR {error}")
            return 1
    print(json.dumps(status()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
