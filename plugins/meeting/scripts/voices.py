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
from collections import Counter
from dataclasses import replace
from datetime import date
from math import sqrt
from operator import mul
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcript import Line  # noqa: E402  (sibling module)

MODEL_ID = "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k"
MAX_SAMPLES = 5
MIN_SECONDS = 1.0
GROUP_LINE, GROUP_TOTAL = 3.0, 60.0  # seconds a line, and a group, needs to count as a voice of its own
OWN_VOICE = 0.60  # a group's average this like a person's sample is that person; see docs/acceptance.md
SAME_SPEAKER = 0.70  # share of a speaker's words one name needs before the rest get it
SAME_VOICE = 0.70  # averages of two groups this alike are taken as one person; see docs/acceptance.md

Vector = list[float]


def _cosine(a: Vector, b: Vector) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (sqrt(sum(x * x for x in a)) * sqrt(sum(y * y for y in b)))


def match(vector: Vector, people: dict[str, list[Vector]], min_sim: float = 0.40, margin: float = 0.10) -> str | None:
    """The person this voice clearly is, or None. The thresholds only hold for MODEL_ID."""
    scores = sorted(((max(_cosine(vector, s) for s in samples), name) for name, samples in people.items()), reverse=True)
    if not scores or scores[0][0] < min_sim or (len(scores) > 1 and scores[0][0] - scores[1][0] < margin):
        return None
    return scores[0][1]


def settle(averages: list[Vector], people: dict[str, list[Vector]]) -> dict[str, list[Vector]]:
    """The samples to label one recording with, given the average of each voice in it.

    A voice that is clearly someone replaces their samples. The rest go under the empty name, so
    their lines match that and come out unnamed instead of going to whoever is nearest.
    """
    heard: dict[str, list[Vector]] = {}
    for average in averages:
        heard.setdefault(match(average, people, OWN_VOICE) or "", []).append(average)
    return {**people, **heard}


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


def follow(lines: list[Line], vectors: list[Vector | None], speakers: list[int]) -> list[Line]:
    """Lines without a name take the one of their speaker (-1: nobody), when nearly all that speaker says has it.

    A speaker whose lines mostly match nobody stays unnamed, so a stranger does not become someone known.
    """
    said: dict[int, Counter[str]] = {}
    for line, vector, speaker in zip(lines, vectors, speakers, strict=True):
        if vector and speaker >= 0:
            said.setdefault(speaker, Counter())[line.name] += len(line.text.split())
    names = {}
    for speaker, words in said.items():
        name, most = words.most_common(1)[0]
        if most >= SAME_SPEAKER * words.total():
            names[speaker] = name
    return [
        replace(line, name=name, guessed=True)
        if not line.lost and not line.name and (name := names.get(speaker)) else line
        for line, speaker in zip(lines, speakers, strict=True)
    ]


def _unit(vector: Vector) -> Vector:
    length = sqrt(sum(map(mul, vector, vector)))
    return [x / length for x in vector]


def mean(vectors: list[Vector]) -> Vector:
    return [round(sum(column) / len(vectors), 6) for column in zip(*map(_unit, vectors), strict=True)]


def group(lines: list[Line], vectors: list[Vector | None], min_sim: float = 0.45) -> list[list[int]]:
    """Line numbers per voice that spoke long enough, longest first (average linkage).

    Short lines and small groups are left out: with them one meeting came back as 48 speakers.
    """
    def length(i: int) -> float:
        return lines[i].end - lines[i].start

    long = [i for i, vector in enumerate(vectors) if vector and not lines[i].lost and length(i) >= GROUP_LINE]
    units = [_unit(vectors[i]) for i in long]
    alike = [[0.0] * len(units) for _ in units]
    for a, one in enumerate(units):
        for b in range(a):
            alike[a][b] = alike[b][a] = sum(map(mul, one, units[b]))
    members = {a: [i] for a, i in enumerate(long)}

    def nearest(a: int) -> tuple[float, int]:
        return max(((alike[a][b], b) for b in members if b != a), default=(-1.0, a))

    best = {a: nearest(a) for a in members}
    while best:
        a = max(best, key=best.__getitem__)
        similarity, b = best[a]
        if similarity < min_sim:
            break
        size_a, size_b = len(members[a]), len(members[b])
        members[a] += members.pop(b)
        del best[b]
        for c in members:
            if c != a:
                alike[a][c] = alike[c][a] = (size_a * alike[a][c] + size_b * alike[b][c]) / (size_a + size_b)
        for c in members:
            if c == a or best[c][1] in (a, b):
                best[c] = nearest(c)
            else:
                best[c] = max(best[c], (alike[c][a], a))
    big = [found for found in members.values() if sum(map(length, found)) >= GROUP_TOTAL]
    while len(big) > 1:  # a noisy recording splits one person into several groups
        averages = [mean([vectors[i] for i in found]) for found in big]
        pairs = ((_cosine(averages[a], averages[b]), a, b) for a in range(len(big)) for b in range(a))
        similarity, a, b = max(pairs)
        if similarity < SAME_VOICE:
            break
        big[b] += big.pop(a)
    return sorted(map(sorted, big), key=lambda found: -sum(map(length, found)))


def person(name: str) -> str:
    """One spelling per person, whichever Unicode form it was typed in."""
    return unicodedata.normalize("NFC", name.strip())


class Store:
    def __init__(self, path: Path, people: dict, model: str):
        self.path, self._people, self._model = path, people, model
        self.model_mismatch = model != MODEL_ID

    @classmethod
    def load(cls, path: Path) -> Store:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"model": MODEL_ID, "people": {}}
        return cls(path, data["people"], data["model"])

    def people(self) -> dict[str, list[Vector]]:
        if self.model_mismatch:
            return {}
        return {name: [sample["vector"] for sample in entry["samples"]] for name, entry in self._people.items()}

    def agreed(self, name: str) -> str | None:
        return self._people.get(person(name), {}).get("agreed")

    def has_average(self, name: str) -> bool:
        return any(sample.get("average") for sample in self._people.get(person(name), {"samples": []})["samples"])

    def _agreeing(self, name: str, agreed: str) -> dict:
        if not agreed:
            raise ValueError(f"no stored agreement from {name}")
        date.fromisoformat(agreed)  # raises ValueError on anything that is not a date
        if self.model_mismatch:
            raise ValueError(f"{self.path} was made with another voice model; its samples cannot be mixed")
        entry = self._people.setdefault(person(name), {"samples": []})
        entry["agreed"] = agreed
        return entry

    def add(self, name: str, vector: Vector, agreed: str, source: str) -> None:
        entry = self._agreeing(name, agreed)
        entry["samples"] = [*entry["samples"], {"vector": list(vector), "source": source}][-MAX_SAMPLES:]

    def add_averages(self, name: str, vectors: list[Vector], agreed: str, source: str) -> None:
        """Averages of a whole voice: they replace single lines and earlier averages of the same recording."""
        entry = self._agreeing(name, agreed)
        older = [sample for sample in entry["samples"] if sample.get("average") and sample["source"] != source]
        new = [{"vector": list(vector), "source": source, "average": True} for vector in vectors]
        entry["samples"] = [*older, *new][-MAX_SAMPLES:]

    def remove(self, name: str) -> int:
        return len(self._people.pop(person(name), {"samples": []})["samples"])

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
