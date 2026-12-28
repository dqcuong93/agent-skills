"""Transcript lines: the file format, finding speech the transcription lost, merging retries.

A line is `[mm:ss.t] ~Name: text` (matched by voice, a guess), `[mm:ss.t] @Name: text` (confirmed by
the owner), `[mm:ss.t] ?: text` (unknown) or `[mm:ss.t] (lost: 30 s)`. The tenth is there because voices
are compared again from these times; it may be missing. Transcripts made elsewhere may write `[h:mm:ss]`.
Standard library only.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
NO_SPEECH = "(no speech found)"
LINE = re.compile(r"\[(?:(\d+):)?(\d+):(\d\d(?:\.\d)?)\] (?:\(lost: (\d+) s\)|(?:([~@])([^:]+): |\?: )?(.*))$")

REPEATS, REPEAT_WORDS = 3, 6  # a sentence this long, said this often, is invented
LOOPS, LOOP_WORDS = 20, 8  # a phrase of up to this many words, this often in a row, is a stuck model; people reach 10
SPARSE_WORDS, SPARSE_SPEECH = 20, 25.0  # this few words over this many seconds of speech
UNCOVERED_SPEECH = 10.0
WORD_SECONDS = 0.5  # how long the few words of a sparse line are taken to last
LONGEST_MERGED_WINDOW = 35.0
LONGEST_PIECE = 25.0  # what the speech model hears at once
PAUSE, LONGEST_LINE = 0.7, 10.0  # a line ends at this silence, or before it gets this long; see docs/acceptance.md
SHORTEST_TURN, TURN_PRICE = 0.5, 0.7  # for `at_turns`; see docs/acceptance.md
SHORTEST_LOST = 1.0  # seconds of speech in what is left of a trimmed lost line
LONGEST_BLOCK = 30.0  # seconds `compact` joins under one time, so a quote can still be found

Span = tuple[float, float]
Word = tuple[float, float, str]


@dataclass
class Line:
    start: float
    end: float
    text: str
    name: str = ""
    guessed: bool = False
    lost: bool = False


def at_pauses(words: list[Word]) -> list[list[Word]]:
    """The words of each line, cut where nobody talks."""
    lines: list[list[Word]] = []
    ended = 0.0
    for word in words:
        if lines and word[0] - ended < PAUSE and word[1] - lines[-1][0][0] <= LONGEST_LINE:
            lines[-1].append(word)
            ended = max(ended, word[1])
        else:
            lines.append([word])
            ended = word[1]
    return lines


def within(words: list[Word], window: Span) -> list[Word]:
    return [word for word in words if window[0] <= (word[0] + word[1]) / 2 <= window[1]]


def at_turns(words: list[Word], talking: list[list[float]]) -> list[list[Word]]:
    """One line cut where another person takes over.

    `talking` says for each word how much each person nearby talks during it, from 0 to 1. A change
    has a price, so a short "yes" from someone else does not cut the line.
    """
    people = range(len(talking[0]))
    best, came_from = list(talking[0]), []
    for scores in talking[1:]:
        top = max(people, key=best.__getitem__)
        origin = [who if best[who] >= best[top] - TURN_PRICE else top for who in people]
        came_from.append(origin)
        best = [scores[who] + max(best[who], best[top] - TURN_PRICE) for who in people]
    path = [max(people, key=best.__getitem__)]
    for origin in reversed(came_from):
        path.append(origin[path[-1]])
    parts = [([word for _, word in some], who)
             for who, some in groupby(zip(reversed(path), words, strict=True), key=lambda pair: pair[0])]
    while len(parts) > 1:  # a part that is hardly a word goes to the shorter neighbour
        lengths = [part[-1][1] - part[0][0] for part, _ in parts]
        at = min(range(len(parts)), key=lengths.__getitem__)
        if lengths[at] >= SHORTEST_TURN:
            break
        beside = min((i for i in (at - 1, at + 1) if 0 <= i < len(parts)), key=lengths.__getitem__)
        first = min(at, beside)
        parts[first:first + 2] = [(parts[first][0] + parts[first + 1][0], parts[beside][1])]
        parts = [([word for part, _ in some for word in part], who)
                 for who, some in ((who, list(some)) for who, some in groupby(parts, key=lambda part: part[1]))]
    return [part for part, _ in parts]


def line_of(words: list[Word]) -> Line:
    return Line(words[0][0], max(end for _, end, _ in words), " ".join(text for _, _, text in words))


NO_PHRASES = re.compile(r"(?!)")


def load_phrases(language: str) -> re.Pattern[str]:
    """The stock sentences Whisper invents in this language; a language without a file has none."""
    path = DATA / f"stock-phrases.{language}.txt"
    phrases = path.read_text(encoding="utf-8").split("\n") if path.is_file() else []
    return re.compile("|".join(filter(None, phrases)), re.I) if any(phrases) else NO_PHRASES


def read(text: str) -> list[Line]:
    """Lines end where the next one starts, lost ones after their own seconds; the last one gets no length."""
    lines = []
    for raw in text.splitlines():
        if match := LINE.match(raw):
            hours, minutes, seconds, lost, mark, name, words = match.groups()
            start = int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds)
            lines.append(Line(start, start + int(lost or 0), words or "", name or "", mark == "~", bool(lost)))
    for line, following in zip(lines, lines[1:], strict=False):
        if not line.lost:
            line.end = following.start
    return lines


def stamp(start: float) -> str:
    return f"{int(start) // 60:02d}:{int(start) % 60:02d}"


def _row(at: str, line: Line) -> str:
    if line.lost:
        return f"[{at}] (lost: {line.end - line.start:.0f} s)"
    who = f"{'~' if line.guessed else '@'}{line.name}" if line.name else "?"
    return f"[{at}] {who}: {line.text}"


def write(lines: list[Line]) -> str:
    """Tenths are cut off, not rounded, so a line stays in the second `_paired` looks for it."""
    rows = [_row(f"{stamp(line.start)}.{int(line.start * 10) % 10}", line) for line in lines]
    return "\n".join(rows or [NO_SPEECH]) + "\n"


def compact(lines: list[Line]) -> str:
    """A shorter text for reading: whole seconds, neighbours with the same mark joined.

    ` / ` is a possible change of speaker.
    """
    blocks: list[Line] = []
    for line in lines:
        last = blocks[-1] if blocks else None
        if (last and not last.lost and not line.lost and (last.name, last.guessed) == (line.name, line.guessed)
                and line.start - last.start < LONGEST_BLOCK):
            last.text += (" " if line.name else " / ") + line.text
            last.end = line.end
        else:
            blocks.append(replace(line))
    return "\n".join([_row(stamp(line.start), line) for line in blocks] or [NO_SPEECH]) + "\n"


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
            at = raw[1:raw.index("]")]  # as it was: a file without tenths gets none
            raw = _row(at, replace(own, name=line.name, guessed=line.guessed))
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


def _looping(lines: list[Line]) -> list[Line]:
    """The lines with a phrase said over and over in a row, also when the lines were cut in the middle of it."""
    words = [(word, at) for at, line in enumerate(lines) for word in _words(line.text)]
    found: set[int] = set()
    for size in range(1, LOOP_WORDS + 1):
        same = 0
        for at in range(size, len(words)):
            same = same + 1 if words[at][0] == words[at - size][0] else 0
            if same >= size * (LOOPS - 1):
                inside = Counter(line for _, line in words[at - same - size + 1:at + 1])
                found.update(line for line, count in inside.items() if count >= max(2, size))  # not one shared word
    return [lines[at] for at in sorted(found)]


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
    marks, last = [], 0.0  # a long silence gets places to cut it at too
    for start, end in [*speech, (total, total)]:
        while start - last > longest:
            last += longest
            marks.append((last, last))
        marks.append((start, end))
        last = end
    marks.pop()
    out, start = [], 0.0
    for (_, before), (after, end) in zip(marks, marks[1:], strict=False):
        if end - start > longest:
            cut = (before + after) / 2
            out.append((start, cut))
            start = cut
    return [*out, (start, total)]


def _short(window: Span, speech: list[Span]) -> list[Span]:
    """The window in parts the speech model can hear at once."""
    parts: list[Span] = []
    for start, end in _speech_in(speech, *window):
        if parts and end - parts[-1][0] <= LONGEST_MERGED_WINDOW:
            parts[-1] = (parts[-1][0], end)
        else:
            parts.append((start, end))
    return parts


def find_lost(
    lines: list[Line], speech: list[Span], phrases: re.Pattern[str], heard: list[Span] | None = None,
) -> list[Span]:
    """Windows to transcribe again: invented text, too few words for the speech, speech with no text.

    `heard` is what the model heard at once. Where it got stuck all of that is suspect, not only the lines that repeat.
    """
    stuck = repeated(lines)
    windows = [(line.start, line.end) for line in lines if _invented(line, phrases, stuck) or _sparse(line, speech)]
    for line in _looping(lines):
        middle = (line.start + line.end) / 2
        windows.append(next((span for span in heard or [] if span[0] <= middle <= span[1]), (line.start, line.end)))
    windows += [part for window in _uncovered(lines, speech) for part in _short(window, speech)]
    merged: list[Span] = []
    for start, end in sorted(set(windows)):
        if merged and start <= merged[-1][1] and end - merged[-1][0] <= LONGEST_MERGED_WINDOW:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _mark_lost(lines: list[Line], speech: list[Span], phrases: re.Pattern[str], stuck: set[str]) -> list[Line]:
    """These lines with a lost line wherever the text is invented or speech has no text."""
    out, looping = [], _looping(lines)
    for line in lines:
        if _invented(line, phrases, stuck) or line in looping:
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
