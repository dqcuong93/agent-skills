#!/usr/bin/env python3
"""The meeting plugin's private config note: folders, language, glossary. Standard library only.

Usage: meeting_config.py show [ROOT] | next [ROOT] | override KEY PATH

ROOT (default: the current directory) is the notes vault. The config is the one note whose
frontmatter has `meeting-config: true`. Problems print as `ERROR <kind>: <detail>`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

AUDIO = {".m4a", ".mp3", ".wav", ".mp4", ".aac", ".ogg"}
FOLDER_KEYS = ("recordings", "notes", "people")
REQUIRED = ("recordings", "notes")
HOME = Path(os.environ.get("MEETING_PLUGIN_HOME") or "~/.local/share/meeting-plugin").expanduser()


class ConfigError(Exception):
    """kind: missing, multiple, invalid or folder-not-found."""

    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail


@dataclass
class Config:
    path: Path
    recordings: Path
    notes: Path
    index: Path | None
    people: Path | None
    language: str
    lunar_dates: bool
    account: str
    me: str
    glossary: list[tuple[str, str]]


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---(?:\n|$)", text, re.S)
    pairs = (line.split(":", 1) for line in match.group(1).splitlines() if ":" in line) if match else ()
    return {key.strip(): value.strip().strip("'\"") for key, value in pairs}


def _glossary(text: str) -> list[tuple[str, str]]:
    match = re.search(r"^## Glossary\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    rows = re.findall(r"^\|(.*)\|\s*$", match.group(1), re.M) if match else []
    cells = [[cell.strip() for cell in row.split("|")] for row in rows[2:]]  # after the header and the rule
    return [(row[0], row[1]) for row in cells if len(row) == 2 and all(row)]


def _find(root: Path) -> tuple[Path, str]:
    found = []
    for folder, subfolders, files in os.walk(root):
        subfolders[:] = sorted(name for name in subfolders if not name.startswith("."))
        for name in sorted(files):
            if name.endswith(".md"):
                path = Path(folder, name)
                text = path.read_text(encoding="utf-8-sig", errors="replace")
                if _frontmatter(text).get("meeting-config") == "true":
                    found.append((path, text))
    if not found:
        raise ConfigError("missing", f"no note with `meeting-config: true` under {root}")
    if len(found) > 1:
        raise ConfigError("multiple", ", ".join(str(path) for path, _ in found))
    return found[0]


def _existing(path: Path) -> Path | None:
    """The path as spelled, or in the other Unicode form when that is how the disk has it."""
    for form in (None, "NFC", "NFD"):
        candidate = Path(unicodedata.normalize(form, str(path))) if form else path
        if candidate.is_dir():
            return candidate
    return None


def _read_overrides(overrides: Path) -> dict[str, str]:
    return json.loads(overrides.read_text(encoding="utf-8")) if overrides.is_file() else {}


def load(root: Path, overrides: Path) -> Config:
    path, text = _find(root)
    values = _frontmatter(text)
    local = _read_overrides(overrides)
    folders: dict[str, Path | None] = {}
    for key in FOLDER_KEYS:
        value = local.get(key) or values.get(key)
        if not value:
            if key in REQUIRED:
                raise ConfigError("invalid", f"`{key}` is empty in {path}")
            folders[key] = None
            continue
        wanted = root / Path(value).expanduser()
        folders[key] = _existing(wanted)
        if folders[key] is None:
            raise ConfigError("folder-not-found", f"{key} = {wanted}")
    return Config(
        path=path,
        **folders,
        index=root / Path(values["index"]).expanduser() if values.get("index") else None,
        language=values.get("language") or "vi",
        lunar_dates=values.get("lunar-dates", "true") != "false",
        account=values.get("account", ""),
        me=values.get("me", ""),
        glossary=_glossary(text),
    )


def set_override(overrides: Path, key: str, path: Path) -> None:
    if key not in FOLDER_KEYS:
        raise ConfigError("invalid", f"no folder key `{key}`; use one of {', '.join(FOLDER_KEYS)}")
    values = _read_overrides(overrides) | {key: str(path)}
    overrides.parent.mkdir(parents=True, exist_ok=True)
    overrides.write_text(json.dumps(values, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def next_recording(cfg: Config) -> Path | None:
    """The newest recording no note mentions by its file name, extension included."""
    notes = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in cfg.notes.rglob("*.md"))
    notes = unicodedata.normalize("NFC", notes)
    audio = [path for path in cfg.recordings.iterdir() if path.suffix.lower() in AUDIO]
    new = []
    for path in sorted(audio, key=lambda path: len(path.name), reverse=True):  # "Zoom Weekly.m4a" before "Weekly.m4a"
        name = re.escape(unicodedata.normalize("NFC", path.name))
        notes, mentions = re.subn(rf"(?<!\w){name}(?!\w)", "", notes)
        if not mentions:
            new.append(path)
    return max(new, key=lambda path: path.stat().st_mtime, default=None)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("show", "next"):
        commands.add_parser(name).add_argument("root", nargs="?", type=Path, default=Path.cwd())
    override = commands.add_parser("override")
    override.add_argument("key")
    override.add_argument("path", type=Path)
    args = parser.parse_args()
    overrides = HOME / "paths.json"
    try:
        if args.command == "override":
            set_override(overrides, args.key, args.path)
        elif args.command == "next":
            print(next_recording(load(args.root, overrides)) or "NONE")
        else:
            print(json.dumps(asdict(load(args.root, overrides)), default=str, ensure_ascii=False, indent=2))
    except ConfigError as error:
        print(f"ERROR {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
