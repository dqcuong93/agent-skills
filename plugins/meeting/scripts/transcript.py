"""Transcript lines: the file format, finding speech the transcription lost, merging retries.

A line is `[mm:ss] ~Name: text` (matched by voice, a guess), `[mm:ss] @Name: text` (confirmed by
the owner), `[mm:ss] ?: text` (unknown) or `[mm:ss] (lost: 30 s)`. Standard library only.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
NO_SPEECH = "(no speech found)"
LINE = re.compile(r"\[(\d+):(\d\d)\] (?:\(lost: (\d+) s\)|(?:([~@])([^:]+): |\?: )?(.*))$")

REPEATS, REPEAT_WORDS = 3, 6  # a sentence this long, said this often, is invented
SPARSE_WORDS, SPARSE_SPEECH = 20, 25.0  # this few words over this many seconds of speech
UNCOVERED_SPEECH = 10.0
WORD_SECONDS = 0.5  # how long the few words of a sparse line are taken to last
LONGEST_MERGED_WINDOW = 35.0
LONGEST_PIECE = 25.0  # what the speech model hears at once
PAUSE, LONGEST_LINE = 0.7, 10.0  # a line ends at this silence, or before it gets this long; see docs/acceptance.md
SHORTEST_LOST = 1.0  # seconds of speech in what is left of a trimmed lost line
LONGEST_BLOCK = 30.0  # seconds `compact` joins under one time, so a quote can still be found

Span = tuple[float, float]


@dataclass
class Line:
    start: float
    end: float
    text: str
    name: str = ""
    guessed: bool = False
    lost: bool = False


def from_words(words: list[tuple[float, float, str]]) -> list[Line]:
    """Lines short enough to hold one speaker, cut at pauses."""
    lines: list[Line] = []
    for start, end, word in words:
        last = lines[-1] if lines else None
        if last and start - last.end < PAUSE and end - last.start <= LONGEST_LINE:
            last.text, last.end = f"{last.text} {word}", max(last.end, end)
        else:
            lines.append(Line(start, end, word))
    return lines


def load_phrases(language: str) -> re.Pattern[str]:
    """The stock sentences Whisper invents in this language; a language without a file has none."""
    path = DATA / f"stock-phrases.{language}.txt"
    phrases = path.read_text(encoding="utf-8").split("\n") if path.is_file() else []
    return re.compile("|".join(filter(None, phrases)) or r"(?!)", re.I)


def read(text: str) -> list[Line]:
    """Lines end where the next one starts, lost ones after their own seconds; the last one gets no length."""
    lines = []
    for raw in text.splitlines():
        if match := LINE.match(raw):
            minutes, seconds, lost, mark, name, words = match.groups()
            start = int(minutes) * 60 + int(seconds)
            lines.append(Line(start, start + int(lost or 0), words or "", name or "", mark == "~", bool(lost)))
    for line, following in zip(lines, lines[1:], strict=False):
        if not line.lost:
            line.end = following.start
    return lines


def stamp(start: float) -> str:
    return f"{int(start) // 60:02d}:{int(start) % 60:02d}"


def write(lines: list[Line]) -> str:
    out = []
    for line in lines:
        at = f"[{stamp(line.start)}]"
        if line.lost:
            out.append(f"{at} (lost: {line.end - line.start:.0f} s)")
        else:
            who = f"{'~' if line.guessed else '@'}{line.name}" if line.name else "?"
            out.append(f"{at} {who}: {line.text}")
    return "\n".join(out or [NO_SPEECH]) + "\n"


def compact(lines: list[Line]) -> str:
    """A shorter text for reading: neighbours with the same mark joined. ` / ` is a possible change of speaker."""
    blocks: list[Line] = []
    for line in lines:
        last = blocks[-1] if blocks else None
        if (last and not last.lost and not line.lost and (last.name, last.guessed) == (line.name, line.guessed)
                and line.start - last.start < LONGEST_BLOCK):
            last.text += (" " if line.name else " / ") + line.text
            last.end = line.end
        else:
            blocks.append(replace(line))
    return write(blocks)


def _paired(text: str, lines: list[Line]) -> Iterator[tuple[str, Line | None, Line | None]]:
    """Each raw row of the file, the line it holds, and the one of `lines` it belongs to."""
    at_second: dict[int, list[Line]] = {}
    for line in lines:
        at_second.setdefault(int(line.start), []).append(line)
    for raw in text.splitlines():
        own = next(iter(read(raw)), None)
        same = at_second.get(int(own.start)) if own else None
        yield raw, own, same.pop(0) if same else None


def refresh(text: str, lines: list[Line]) -> str:
    """The file with the names of these lines, its words and everything around them untouched."""
    out = []
    for raw, own, line in _paired(text, lines):
        if own and line and not own.lost:
            raw = write([replace(own, name=line.name, guessed=line.guessed)]).rstrip("\n")
        out.append(raw)
    return "\n".join(out) + "\n"


def adopt_names(text: str, lines: list[Line]) -> None:
    """Take over the `@Name`s the owner typed into the file or took out of it, so that `refresh` keeps that."""
    for _, own, line in _paired(text, lines):
        if not own or not line or own.lost:
            continue
        if own.name and not own.guessed:
            line.name, line.guessed = own.name, False
        elif line.name and not line.guessed:
            line.name = ""


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _sentence(line: Line) -> str:
    return " ".join(_words(line.text))


def repeated(lines: list[Line]) -> set[str]:
    """Long sentences said too often to be real."""
    said = Counter(_sentence(line) for line in lines)
    return {text for text, times in said.items() if times >= REPEATS and len(text.split()) >= REPEAT_WORDS}


def _invented(line: Line, phrases: re.Pattern[str], stuck: set[str]) -> bool:
    return not line.lost and bool(phrases.search(line.text) or _sentence(line) in stuck)


def _speech_in(speech: list[Span], start: float, end: float) -> list[Span]:
    return [(max(s, start), min(e, end)) for s, e in speech if min(e, end) > max(s, start)]


def _seconds(spans: list[Span]) -> float:
    return sum(end - start for start, end in spans)


def _sparse(line: Line, speech: list[Span]) -> bool:
    few = not line.lost and len(_words(line.text)) <= SPARSE_WORDS
    return few and _seconds(_speech_in(speech, line.start, line.end)) >= SPARSE_SPEECH


def _uncovered(lines: list[Line], speech: list[Span]) -> list[Span]:
    windows, edge = [], 0.0
    for start, end in [*((line.start, line.end) for line in lines), (float("inf"),) * 2]:
        missing = _speech_in(speech, edge, start)
        if _seconds(missing) >= UNCOVERED_SPEECH:
            windows.append((missing[0][0], missing[-1][1]))
        edge = max(edge, end)
    return windows


def pieces(speech: list[Span], total: float, longest: float = LONGEST_PIECE) -> list[Span]:
    """The recording cut in the middle of pauses, into what the speech model can hear at once."""
    out, start = [], 0.0
    for (_, before), (after, end) in zip(speech, speech[1:], strict=False):
        if end - start > longest:
            cut = (before + after) / 2
            out.append((start, cut))
            start = cut
    return [*out, (start, total)]


def find_lost(lines: list[Line], speech: list[Span], phrases: re.Pattern[str]) -> list[Span]:
    """Windows to transcribe again: invented text, too few words for the speech, speech with no text."""
    stuck = repeated(lines)
    windows = [(line.start, line.end) for line in lines if _invented(line, phrases, stuck) or _sparse(line, speech)]
    windows += _uncovered(lines, speech)
    merged: list[Span] = []
    for start, end in sorted(set(windows)):
        if merged and start <= merged[-1][1] and end - merged[-1][0] <= LONGEST_MERGED_WINDOW:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _mark_lost(lines: list[Line], speech: list[Span], phrases: re.Pattern[str], stuck: set[str]) -> list[Line]:
    """These lines with a lost line wherever the text is invented or speech has no text."""
    out = []
    for line in lines:
        if _invented(line, phrases, stuck):
            out.append(replace(line, text="", lost=True))
        elif _sparse(line, speech):  # the words are real, what was said after them is missing
            cut = line.start + max(1.0, len(_words(line.text)) * WORD_SECONDS)
            out += [replace(line, end=cut), Line(cut, line.end, "", lost=True)]
        else:
            out.append(line)
    return out + [Line(*span, "", lost=True) for span in _uncovered(out, speech)]


def merge_retry(
    lines: list[Line], window: Span, attempts: list[list[Line]], speech: list[Span],
    phrases: re.Pattern[str], stuck: set[str],
) -> list[Line]:
    """Replace the window with the attempt that loses least; what is still invented or missing becomes a lost line.

    `stuck` holds the sentences `repeated` found in the whole recording: one attempt alone cannot show them.
    """
    def inside(line: Line) -> bool:
        return window[0] <= (line.start + line.end) / 2 <= window[1]

    best, least = [Line(*window, "", lost=True)], float("inf")
    for attempt in attempts:
        marked = _mark_lost([x for x in attempt if inside(x)], _speech_in(speech, *window), phrases, stuck)
        lost = _seconds([(line.start, line.end) for line in marked if line.lost])
        if lost < least and not all(line.lost for line in marked):
            best, least = marked, lost
    return sorted([*(line for line in lines if not inside(line)), *best], key=lambda line: line.start)


def trim_lost(lines: list[Line], speech: list[Span]) -> list[Line]:
    """Lost lines cut back to where no other line has text; retries of neighbouring windows overlap."""
    covered = [(line.start, line.end) for line in lines if not line.lost]
    out = [line for line in lines if not line.lost]
    for line in (line for line in lines if line.lost):
        rest = [(line.start, line.end)]
        for start, end in covered:
            rest = [part for s, e in rest for part in ((s, min(e, start)), (max(s, end), e)) if part[1] > part[0]]
        if rest != [(line.start, line.end)]:
            rest = [span for span in rest if _seconds(_speech_in(speech, *span)) >= SHORTEST_LOST]
        out += [replace(line, start=start, end=end) for start, end in rest]
        covered += rest
    return sorted(out, key=lambda line: line.start)
