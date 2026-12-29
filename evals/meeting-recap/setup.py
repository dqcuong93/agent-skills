"""Build scratch vaults for the meeting recap eval.

Usage: python3 setup.py <out-dir> [runs]

Each run directory has a vault, a recordings folder with a placeholder recording and its finished
transcript, and a plugin home whose cache says the run is complete, so no speech package or model
is needed. The names on `~` lines come from an invented voice vector.
"""
import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "plugins" / "meeting" / "scripts"))
import pipeline  # noqa: E402
import runtime  # noqa: E402
import transcript  # noqa: E402
import voices  # noqa: E402

VECTOR = [1.0, 0.0]


def main() -> None:
    out = Path(sys.argv[1]).resolve()
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    if out == HERE or HERE in out.parents:
        sys.exit("out-dir must be outside the eval directory")
    text = (HERE / "fixture" / "transcript.md").read_text(encoding="utf-8")
    for name in [f"{skill}-{n}" for skill in ("recap", "notes", "prep") for n in range(1, runs + 1)]:
        run = out / name
        if run.exists():
            shutil.rmtree(run)
        shutil.copytree(HERE / "fixture" / "vault", run / "vault")
        if name.startswith("notes"):
            shutil.copy(HERE / "fixture" / "live-notes.md", run / "vault" / "Meetings" / "live-notes.md")
            shutil.copy(HERE / "fixture" / "slide.png", run / "slide.png")
        recordings = run / "recordings"
        recordings.mkdir()
        audio = recordings / "Kho May 2.m4a"
        audio.write_bytes(b"placeholder")
        pipeline.transcript_path(audio).write_text(text, encoding="utf-8")
        store = voices.Store.load(recordings / "voices.json")
        store.add("Mai", VECTOR, agreed="2026-12-14", source="Kho May 1.m4a 00:10")
        store.save()

        runtime.HOME = home = run / "home"
        files = [runtime.python(), runtime.voice_model(),
                 *(runtime.model_dir(name) / f for name, model in runtime.MODELS.items() for f in model.files)]
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        runtime.venv_stamp().write_text(runtime.packages_id("gpu"))
        lines = transcript.read(text)
        cache = pipeline.cache_path(audio, home)
        cache.parent.mkdir()
        vectors = [VECTOR if line.guessed else None for line in lines]
        cache.write_text(json.dumps({"lines": [asdict(line) for line in lines], "vectors": vectors, "speakers": [-1] * len(lines), "once": {}}))
        print(run)


if __name__ == "__main__":
    main()
