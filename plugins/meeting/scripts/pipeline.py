#!/usr/bin/env python3
"""Recording in, named transcript out. Everything runs on this machine.

Usage: pipeline.py run AUDIO --voices STORE [--language vi]
       pipeline.py relabel AUDIO --voices STORE [--once NAME START END]...
       pipeline.py confirm AUDIO START NAME --voices STORE [--line N]
       pipeline.py name-voice AUDIO NUMBER NAME --voices STORE
       pipeline.py keep AUDIO NAME --voices STORE [--agreed DATE]
       pipeline.py add-voice AUDIO NAME START END --voices STORE --agreed DATE
       pipeline.py finish AUDIO

Times are mm:ss, h:mm:ss or seconds. Writes `<recording> transcript.md` beside the recording.
Start it with any python3: it switches to the plugin's own virtualenv when it needs the speech
packages, which is why they are imported inside functions.
"""

from __future__ import annotations

import argparse
import fcntl
import gc
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime  # noqa: E402  (sibling modules)
import transcript as tr  # noqa: E402
import voices  # noqa: E402
from meeting_config import HOME  # noqa: E402

RATE = 16000
THREADS = min(8, max(4, (os.cpu_count() or 4) // 2))
RETRY_PADDING = (0, 1, 4, -3)  # seconds added on both sides of a lost window, tried in this order
GPU_FREE = 6.0  # GB of the card the large model needs, with some room
SPEAKERS_FREE = 2.0  # and the model that tells speakers apart
LONGEST_ANSWER = 445  # tokens for one piece; speech never fills it, a model stuck in a loop would
LONGEST_SAMPLE = 12  # seconds of a line used for its voice vector


class PipelineError(Exception):
    pass


def seconds(value: str) -> float:
    total = 0.0
    for part in value.split(":"):
        total = total * 60 + float(part)
    return total


def transcript_path(audio: Path) -> Path:
    return audio.with_name(f"{audio.stem} transcript.md")


def cache_path(audio: Path, home: Path = HOME) -> Path:
    key = f"{audio.resolve()}|{audio.stat().st_size}"
    return home / "cache" / f"{hashlib.sha256(key.encode()).hexdigest()[:16]}.json"


def reading_path(audio: Path, home: Path = HOME) -> Path:
    return cache_path(audio, home).with_suffix(".txt")


def write_whole(path: Path, text: str) -> None:
    """A file under its final name is always complete."""
    part = path.with_name(f".{path.name}.part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)


def load_cache(audio: Path) -> dict | None:
    path = cache_path(audio)
    if not path.is_file():
        return None
    cache = json.loads(path.read_text(encoding="utf-8"))
    cache["lines"] = [tr.Line(**line) for line in cache["lines"]]
    return cache


def save_cache(audio: Path, cache: dict) -> None:
    path = cache_path(audio)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps({**cache, "lines": [asdict(line) for line in cache["lines"]]}, ensure_ascii=False))


def finished(audio: Path, cache: dict | None) -> bool:
    """Transcribed and compared already. A transcript moved away means the owner wants it made again."""
    return bool(cache) and "vectors" in cache and transcript_path(audio).is_file()


def decode(audio: Path):
    """16 kHz mono samples; an incomplete file is an error, not a short meeting."""
    import av
    from faster_whisper.audio import decode_audio

    try:
        with av.open(str(audio)) as container:
            expected = (container.duration or 0) / av.time_base
        samples = decode_audio(str(audio), sampling_rate=RATE)
    except (av.error.FFmpegError, OSError, EOFError, IndexError, ValueError) as error:
        raise PipelineError(f"unreadable audio: {error}") from error
    if len(samples) / RATE < expected * 0.95:
        raise PipelineError(f"unreadable audio: only {len(samples) / RATE:.0f} of {expected:.0f} s could be read")
    return samples


def quiet() -> None:
    """Load nothing from the network, and no warning per piece. Before any other import of transformers, which reads this once."""
    os.environ.update(HF_HUB_OFFLINE="1", DISABLE_KERNEL_MAPPING="1")
    from transformers.utils import logging

    logging.set_verbosity_error()
    logging.disable_progress_bar()


def card_first(on_card, on_processor, instead: str):
    """Do it on the graphics card; when that fails, say so and do it on the processor."""
    try:
        return on_card()
    except RuntimeError as error:  # out of memory is one too
        print(f"WARNING the graphics card could not be used ({str(error).split('. ')[0]}); using {instead}", flush=True)
    gc.collect()
    return on_processor()


class Recognizer:
    """The speech model: the large one on a graphics card, the small one on the processor."""

    def __init__(self, samples, language: str, name: str, talking: Talking):
        quiet()
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

        if name == "large":
            if not torch.cuda.is_available():
                raise RuntimeError("PyTorch cannot use it")
            if (free := torch.cuda.mem_get_info()[0] / 1e9) < GPU_FREE:
                raise RuntimeError(f"only {free:.1f} GB of its memory is free")
        else:
            torch.set_num_threads(THREADS)
        folder = runtime.model_dir(name)
        self.samples, self.language, self.torch = samples, language, torch
        self.talking = talking
        self.batch = 8 if name == "large" else 1  # one at a time keeps the processor run under 4 GB
        self.processor = AutoProcessor.from_pretrained(folder)
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(
            folder, device_map="cuda" if name == "large" else "cpu",
            dtype=torch.float16 if name == "large" else torch.float32,
        ).eval()

    def listen(self, spans: list[tr.Span], window: tr.Span = (0.0, float("inf"))) -> list[tr.Line]:
        """The lines heard in these spans, without the words outside the window."""
        audio = [self.samples[int(start * RATE):int(end * RATE)] for start, end in spans]
        inputs = self.processor.apply_transcription_request(audio, language=self.language)
        inputs = inputs.to(self.model.device, dtype=self.model.dtype)
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=LONGEST_ANSWER, return_alignment_logits=True)
        timed = self.processor.align_word_timestamps(
            self.processor.decode(out.sequences, skip_special_tokens=True), out.alignment_logits,
            inputs["attention_mask"], language=self.language, audio_chunk_index=inputs.get("audio_chunk_index"),
        )
        return [tr.line_of(part) for span, found in zip(spans, timed, strict=True)
                for words in tr.at_pauses(tr.within(timed_words(found, span), window)) for part in self.talking.cut(words)]


class Talking:
    """Who talks when, over the whole recording: up to eight people, known by number only."""

    FRAMES = 100  # a second
    PIECE, EDGE = 300, 1  # seconds; two hours prepared at once take 7 GB of memory, in pieces 2.5
    CLEAR = 0.5  # someone surely talks in a frame
    FAINT = 0.15  # below this on average, nobody does
    SHORTEST = 0.2  # seconds a stretch with one voice needs to be of use

    def __init__(self, samples):
        quiet()
        import torch
        from transformers import AutoModelForAudioFrameClassification, AutoProcessor

        print("finding who talks when", flush=True)
        torch.set_num_threads(THREADS)
        card = torch.cuda.is_available() and torch.cuda.mem_get_info()[0] / 1e9 >= SPEAKERS_FREE
        folder = runtime.model_dir("speakers")
        prepare = AutoProcessor.from_pretrained(folder)
        hop, pieces = RATE // self.FRAMES, []
        for start in range(0, len(samples), self.PIECE * RATE):
            before = max(0, start - self.EDGE * RATE)
            end = min(len(samples), start + self.PIECE * RATE)
            features = prepare(samples[before:end + self.EDGE * RATE], sampling_rate=RATE).input_features
            pieces.append(features[:, (start - before) // hop:][:, :-(-(end - start) // hop)])

        def ask(device: str):
            model = AutoModelForAudioFrameClassification.from_pretrained(folder).to(device).eval()
            with torch.inference_mode():
                answers = model(input_features=torch.cat(pieces, 1).to(device)).logits[0]
                return answers.float().sigmoid().cpu().numpy()  # a row per frame, a column per person

        self.people = card_first(lambda: ask("cuda"), lambda: ask("cpu"), "the processor") if card else ask("cpu")
        torch.cuda.empty_cache()

    def between(self, start: float, end: float):
        first = min(int(start * self.FRAMES), len(self.people) - 1)
        return self.people[first:max(first + 1, int(end * self.FRAMES))]

    def cut(self, words: list[tr.Word]) -> list[list[tr.Word]]:
        return tr.at_turns(words, [self.between(start, end).mean(0).tolist() for start, end, _ in words])

    def speaker(self, line: tr.Line) -> int:
        """The number of the person who talks most in this line; -1 when nobody does."""
        talk = self.between(line.start, line.end).mean(0)
        return int(talk.argmax()) if talk.max() > self.FAINT else -1

    def alone(self, line: tr.Line, speaker: int) -> list[tr.Span]:
        """Where only this person talks, or the whole line when that is too little to know a voice by."""
        frames = self.between(line.start, line.end) > self.CLEAR
        clean = frames[:, speaker] & (frames.sum(1) == 1)
        spans, at = [], 0
        for one_voice, some in groupby(clean):
            length = len(list(some))
            if one_voice and length >= self.SHORTEST * self.FRAMES:
                spans.append((line.start + at / self.FRAMES, line.start + (at + length) / self.FRAMES))
            at += length
        enough = speaker >= 0 and sum(end - start for start, end in spans) >= voices.MIN_SECONDS
        return spans if enough else [(line.start, line.end)]


def timed_words(found: dict, span: tr.Span) -> list[tr.Word]:
    """Every word with its time in the recording; one the model could not time gets the time of the word before."""
    untimed = {word["index"]: word["text"] for word in found["unaligned_words"]}
    timed = iter(found["chunks"])
    words, last = [], span[0]
    for index in range(len(found["chunks"]) + len(untimed)):
        if index in untimed:
            words.append((last, last, untimed[index]))
        else:
            word = next(timed)
            start, last = (span[0] + at for at in word["timestamp"])
            words.append((start, last, word["text"]))
    return words


def transcribe(samples, language: str, talking: Talking) -> list[tr.Line]:
    def listen(name: str) -> list[tr.Line]:
        return listen_to_all(samples, language, name, talking)

    if not runtime.gpu():
        return listen("small")
    print("using the large model on the graphics card", flush=True)
    return card_first(lambda: listen("large"), lambda: listen("small"), "the small model on the processor")


def listen_to_all(samples, language: str, name: str, talking: Talking) -> list[tr.Line]:
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    phrases = tr.NO_PHRASES  # Whisper invents those; from this model they are what somebody said
    options = VadOptions(max_speech_duration_s=tr.LONGEST_PIECE, min_silence_duration_ms=300)
    speech = [(span["start"] / RATE, span["end"] / RATE) for span in get_speech_timestamps(samples, options)]
    if not speech:
        return []
    recognizer = Recognizer(samples, language, name, talking)
    total = len(samples) / RATE
    # Everything is listened to, quiet parts too: the speech detector misses short remarks.
    spans, lines, reported, began = tr.pieces(speech, total), [], 0.0, time.time()
    for first in range(0, len(spans), recognizer.batch):
        batch = spans[first:first + recognizer.batch]
        lines += recognizer.listen(batch)
        if (heard := batch[-1][1]) - reported >= 300:
            reported = heard
            print(f"transcribed {heard / 60:.0f} of {total / 60:.0f} min in {(time.time() - began) / 60:.1f} min", flush=True)
    windows, stuck = tr.find_lost(lines, speech, phrases, spans), tr.repeated(lines)
    for number, window in enumerate(windows, 1):
        print(f"listening again {number} of {len(windows)}", flush=True)
        attempts = []
        for padding in RETRY_PADDING:
            start, end = max(0.0, window[0] - padding), min(total, window[1] + padding)
            if end - start < 1:
                continue
            attempts.append(recognizer.listen([(start, end)], window))
            if not any(line.lost for line in tr.merge_retry([], window, attempts[-1:], speech, phrases, stuck)):
                break
        lines = tr.merge_retry(lines, window, attempts, speech, phrases, stuck)
    return tr.trim_lost(lines, speech)


class Listener:
    """Voice vectors from stretches of one recording."""

    def __init__(self, samples):
        import sherpa_onnx

        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(runtime.voice_model()), num_threads=THREADS)
        self.samples, self.extractor = samples, sherpa_onnx.SpeakerEmbeddingExtractor(config)

    def vector(self, spans: list[tr.Span]) -> voices.Vector:
        import numpy as np

        heard = np.concatenate([self.samples[int(start * RATE):int(end * RATE)] for start, end in spans])
        stream = self.extractor.create_stream()
        stream.accept_waveform(RATE, heard[:LONGEST_SAMPLE * RATE])
        stream.input_finished()
        return [round(value, 6) for value in self.extractor.compute(stream)]

    def picked(self, start: str, end: str) -> voices.Vector:
        """The vector of a stretch the owner chose, which may be mistyped."""
        begin, stop, total = seconds(start), seconds(end), len(self.samples) / RATE
        if not 0 <= begin <= stop - voices.MIN_SECONDS or stop > total:
            raise PipelineError(f"{start} to {end} is not a stretch of at least {voices.MIN_SECONDS:.0f} s "
                                f"in this recording of {total:.0f} s")
        return self.vector([(begin, stop)])


def run(audio: Path, language: str) -> dict:
    cache = load_cache(audio)
    written = transcript_path(audio)
    if finished(audio, cache):
        return cache
    if cache and "vectors" in cache:
        cache = None
    samples = decode(audio)
    talking = None
    if not cache:
        if written.is_file():
            text = written.read_text(encoding="utf-8")
            lines = tr.read(text)
            if not lines and tr.NO_SPEECH not in text:
                raise PipelineError(f"no line of {written.name} starts with [mm:ss]; move it away and run again")
            if lines and not lines[-1].lost:
                lines[-1].end = max(lines[-1].start, len(samples) / RATE)
            invented = tr.find_lost(lines, [], tr.load_phrases(language))
            if invented:
                print(f"WARNING the existing transcript has {len(invented)} passages that look invented; "
                      "move it away and run again to recover them", flush=True)
        else:
            talking = Talking(samples)
            lines = transcribe(samples, language, talking)
            gc.collect()  # the speech model's memory goes back before the voice model loads
            save_cache(audio, {"lines": lines, "once": {}})  # the slow part survives an interruption
        cache = {"lines": lines, "once": {}}
    talking = talking or Talking(samples)
    listener = Listener(samples)
    print("comparing voices", flush=True)
    cache["speakers"] = [-1 if line.lost else talking.speaker(line) for line in cache["lines"]]
    cache["vectors"] = [
        None if line.lost or line.end - line.start < voices.MIN_SECONDS else listener.vector(talking.alone(line, speaker))
        for line, speaker in zip(cache["lines"], cache["speakers"], strict=True)
    ]
    return cache


def report_voice(number: int, lines: list[tr.Line]) -> None:
    """A voice that is mostly unnamed: how long it spoke, and where to listen."""
    unknown = [line for line in lines if not line.name]
    total, unnamed = (sum(line.end - line.start for line in some) for some in (lines, unknown))
    if unnamed * 2 <= total:
        return
    longest = sorted(sorted(unknown, key=lambda line: line.start - line.end)[:3], key=lambda line: line.start)
    times = ", ".join(tr.stamp(line.start) for line in longest)
    print(f"VOICE {number} unknown, {total / 60:.1f} min, listen at {times}")


def averages(cache: dict) -> list[voices.Vector]:
    return [voices.mean([cache["vectors"][i] for i in found]) for found in cache["groups"]]


def known(cache: dict, store: voices.Store) -> dict[str, list[voices.Vector]]:
    people = store.people()
    for name, samples in cache["once"].items():
        people[name] = people.get(name, []) + samples
    return people


def finish_labels(audio: Path, cache: dict, store: voices.Store) -> None:
    before = known(cache, store)
    people = voices.settle(averages(cache), before)
    lines = voices.label(cache["lines"], cache["vectors"], people)
    cache["lines"] = lines = voices.follow(lines, cache["vectors"], cache["speakers"])
    written = transcript_path(audio)
    if written.is_file():
        write_whole(written, tr.refresh(written.read_text(encoding="utf-8"), lines))
    else:
        write_whole(written, tr.write(lines))
    save_cache(audio, cache)
    write_whole(reading_path(audio), tr.compact(tr.read(written.read_text(encoding="utf-8"))))
    print(f"READ {reading_path(audio)}")
    for number, found in enumerate(cache["groups"], 1):
        report_voice(number, [lines[i] for i in found])
    stored = store.people()
    if better := [name for name in sorted(stored) if name in cache["once"]
                  or not store.has_average(name) and people[name] != before[name]]:
        print(f"BETTER SAMPLE {', '.join(better)}")
    if unsaved := sorted(cache["once"].keys() - stored.keys()):
        print(f"THIS RECORDING ONLY {', '.join(unsaved)}")
    lost, named = sum(line.lost for line in lines), sum(bool(line.name) for line in lines)
    print(f"DONE lines={len(lines)} lost={lost} named={named} unknown={len(lines) - lost - named}")


def confirm(cache: dict, start: str, name: str, store: voices.Store, source: str, number: int | None = None) -> None:
    at = int(seconds(start))
    found = [i for i, line in enumerate(cache["lines"]) if int(line.start) == at and not line.lost]
    if not found:
        raise PipelineError(f"no line at {start}")
    if number is None and len(found) > 1:
        choices = " | ".join(f"{n}: {cache['lines'][i].text}" for n, i in enumerate(found, 1))
        raise PipelineError(f"{len(found)} lines at {start}, choose one with --line: {choices}")
    if not 1 <= (number or 1) <= len(found):
        raise PipelineError(f"no line {number} at {start}")
    index = found[(number or 1) - 1]
    line, vector = cache["lines"][index], cache["vectors"][index]
    line.name, line.guessed = name, False
    if not vector:
        return
    if agreed := store.agreed(name):
        if store.has_average(name):  # one line beside an average only blurs it
            return
        store.add(name, vector, agreed, source)
        store.save()
    else:
        cache["once"].setdefault(name, []).append(vector)


def name_voice(cache: dict, number: int, name: str) -> None:
    """Match this recording against the average of one voice; naming it again replaces the name."""
    if not 1 <= number <= len(cache["groups"]):
        raise PipelineError(f"no voice {number}")
    vector = averages(cache)[number - 1]
    others = {who: [sample for sample in samples if sample != vector] for who, samples in cache["once"].items()}
    cache["once"] = {who: samples for who, samples in others.items() if samples}
    cache["once"].setdefault(name, []).append(vector)


def keep(cache: dict, name: str, agreed: str, store: voices.Store, source: str) -> None:
    """Remember someone by the average of their voice here, or by the lines picked when there is none."""
    people = known(cache, store)
    found = [average for average in averages(cache) if voices.match(average, people, voices.OWN_VOICE) == name]
    if not found and name not in cache["once"]:
        raise PipelineError(f"no sample of {name} in this recording")
    if found:
        store.add_averages(name, found, agreed, source)
    else:
        for vector in cache["once"][name]:
            store.add(name, vector, agreed, source)
    store.save()
    cache["once"].pop(name, None)


def command_line() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "relabel", "confirm", "name-voice", "keep", "add-voice", "finish"):
        command = commands.add_parser(name)
        command.add_argument("audio", type=Path)
        if name == "confirm":
            command.add_argument("start")
            command.add_argument("name")
            command.add_argument("--line", type=int, help="which one, when several lines start in that second")
        if name == "name-voice":
            command.add_argument("number", type=int)
            command.add_argument("name")
        if name == "keep":
            command.add_argument("name")
            command.add_argument("--agreed", default="", help="the date this person agreed; not needed when stored already")
        if name == "add-voice":
            for argument in ("name", "start", "end"):
                command.add_argument(argument)
            command.add_argument("--agreed", required=True, help="the date this person agreed, YYYY-MM-DD")
        if name != "finish":
            command.add_argument("--voices", type=Path, required=True)
        if name == "run":
            command.add_argument("--language", default="vi")
        if name == "relabel":
            command.add_argument("--once", nargs=3, action="append", default=[], metavar=("NAME", "START", "END"))
    return parser.parse_args()


def execute(args: argparse.Namespace) -> None:
    if not args.audio.is_file():
        raise PipelineError(f"no such recording: {args.audio}")
    if args.command == "finish":
        cache_path(args.audio).unlink(missing_ok=True)
        reading_path(args.audio).unlink(missing_ok=True)
        return
    if args.command == "run" and args.language not in runtime.LANGUAGES:
        raise PipelineError(f"language {args.language} is not supported; use one of {', '.join(runtime.LANGUAGES)}")
    if "name" in args:
        args.name = voices.person(args.name)
    store = voices.Store.load(args.voices)
    if store.model_mismatch:
        print("WARNING stored voices were made with another voice model and are not used")
    if args.command == "add-voice":
        if store.has_average(args.name):  # a short stretch beside an average only blurs it
            raise PipelineError(f"{args.name} already has a better sample, the average of a whole meeting; nothing stored")
        vector = Listener(decode(args.audio)).picked(args.start, args.end)
        store = voices.Store.load(args.voices)  # again: someone may have been removed while this was decoding
        store.add(args.name, vector, args.agreed, f"{args.audio.name} {args.start}")
        store.save()
        print(f"stored a sample of {args.name}")
        return
    cache = run(args.audio, args.language) if args.command == "run" else load_cache(args.audio)
    if args.command == "run":
        store = voices.Store.load(args.voices)  # again: that can take an hour
    if not cache or "vectors" not in cache:
        raise PipelineError("nothing cached for this recording; use `run` first")
    if "groups" not in cache:
        cache["groups"] = voices.group(cache["lines"], cache["vectors"])
    if (written := transcript_path(args.audio)).is_file():
        tr.adopt_names(written.read_text(encoding="utf-8"), cache["lines"])
    if args.command == "confirm":
        confirm(cache, args.start, args.name, store, f"{args.audio.name} {args.start}", args.line)
    elif args.command == "name-voice":
        name_voice(cache, args.number, args.name)
    elif args.command == "keep":
        keep(cache, args.name, args.agreed or store.agreed(args.name) or "", store, args.audio.name)
    elif args.command == "relabel" and args.once:
        listener = Listener(decode(args.audio))
        for name, start, end in args.once:
            cache["once"].setdefault(voices.person(name), []).append(listener.picked(start, end))
    finish_labels(args.audio, cache, store)


def main() -> int:
    args = command_line()
    speech = args.audio.is_file() and (
        args.command == "add-voice"
        or (args.command == "run" and not finished(args.audio, load_cache(args.audio)))
        or bool(getattr(args, "once", None))
    )
    if speech and Path(sys.prefix) != HOME / "venv":
        if runtime.status()["download_mb"]:
            print("ERROR runtime missing")
            return 2
        os.execv(runtime.python(), [str(runtime.python()), *sys.argv])
    HOME.mkdir(parents=True, exist_ok=True)
    HOME.chmod(0o700)  # the cache holds what everyone said
    with (HOME / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("BUSY another run is using the pipeline")
            return 3
        try:
            execute(args)
        except (PipelineError, ValueError) as error:
            print(f"ERROR {error}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
