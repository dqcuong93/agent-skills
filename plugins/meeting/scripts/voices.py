#!/usr/bin/env python3
"""Known voices: the store beside the recordings, and matching lines to people. Standard library only.

Usage: voices.py list STORE | voices.py remove STORE NAME

The store holds numeric voice samples (never audio) of people who agreed to it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import unicodedata
from dataclasses import replace
from datetime import date
from math import sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcript import Line  # noqa: E402  (sibling module)

MODEL_ID = "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k"
MAX_SAMPLES = 5
MIN_SECONDS = 1.0

Vector = list[float]


def _cosine(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (sqrt(sum(x * x for x in a)) * sqrt(sum(y * y for y in b)))


def match(vector: Vector, people: dict[str, list[Vector]], min_sim: float = 0.40, margin: float = 0.10) -> str | None:
    """The person this voice clearly is, or None. The thresholds only hold for MODEL_ID."""
    scores = sorted(((max(_cosine(vector, s) for s in samples), name) for name, samples in people.items()), reverse=True)
    if not scores or scores[0][0] < min_sim or (len(scores) > 1 and scores[0][0] - scores[1][0] < margin):
        return None
    return scores[0][1]


def label(lines: list[Line], vectors: list[Vector | None], people: dict[str, list[Vector]]) -> list[Line]:
    """Guess a name per line; confirmed names stay, old guesses are replaced or cleared."""
    out = []
    for line, vector in zip(lines, vectors, strict=True):
        if line.lost or (line.name and not line.guessed):
            out.append(line)
            continue
        name = match(vector, people) if vector and line.end - line.start >= MIN_SECONDS else None
        out.append(replace(line, name=name or "", guessed=bool(name)))
    return out


class Store:
    def __init__(self, path: Path, people: dict, model: str):
        self.path, self._people, self._model = path, people, model
        self.model_mismatch = model != MODEL_ID

    @classmethod
    def load(cls, path: Path) -> Store:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"model": MODEL_ID, "people": {}}
        return cls(path, data["people"], data["model"])

    @staticmethod
    def _key(name: str) -> str:
        return unicodedata.normalize("NFC", name.strip())

    def people(self) -> dict[str, list[Vector]]:
        if self.model_mismatch:
            return {}
        return {name: [sample["vector"] for sample in entry["samples"]] for name, entry in self._people.items()}

    def agreed(self, name: str) -> str | None:
        return self._people.get(self._key(name), {}).get("agreed")

    def add(self, name: str, vector: Vector, agreed: str, source: str) -> None:
        if not agreed:
            raise ValueError(f"no stored agreement from {name}")
        date.fromisoformat(agreed)  # raises ValueError on anything that is not a date
        if self.model_mismatch:
            raise ValueError(f"{self.path} was made with another voice model; its samples cannot be mixed")
        entry = self._people.setdefault(self._key(name), {"samples": []})
        entry["agreed"] = agreed
        entry["samples"] = [*entry["samples"], {"vector": list(vector), "source": source}][-MAX_SAMPLES:]

    def remove(self, name: str) -> int:
        return len(self._people.pop(self._key(name), {"samples": []})["samples"])

    def save(self) -> None:
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".voices-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump({"model": self._model, "people": self._people}, file, ensure_ascii=False)
            os.replace(temporary, self.path)
        except BaseException:
            os.unlink(temporary)
            raise

    def describe(self) -> list[str]:
        return [
            f"{name}: {_samples(len(entry['samples']))}, agreed {entry['agreed']} "
            f"({', '.join(sample['source'] for sample in entry['samples'])})"
            for name, entry in sorted(self._people.items())
        ]


def _samples(count: int) -> str:
    return f"{count} sample{'' if count == 1 else 's'}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list").add_argument("store", type=Path)
    remove = commands.add_parser("remove")
    remove.add_argument("store", type=Path)
    remove.add_argument("name")
    args = parser.parse_args()
    store = Store.load(args.store)
    if args.command == "list":
        if store.model_mismatch:
            print("WARNING these samples were made with another voice model and are not used")
        print("\n".join(store.describe()) or "no voices stored")
        return 0
    removed = store.remove(args.name)
    if removed:
        store.save()
    print(f"removed {_samples(removed)} of {args.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
