#!/usr/bin/env python3
"""Shared rules of the visual check: the profile's `## Visual` section, path matching, fault ids, waivers,
and the block decision the /qa:finish Stop hook makes.

Used by `finish_gate.py` (the hook) and `visual_check.py` (the Playwright runner). Runs live in
`<git common dir>/qa-visual/run-<timestamp>/manifest.json`, waivers in `<git common dir>/qa-visual/waivers.md`
(one line per waiver: `` `<fault id or url>` — <reason> ``, appended by `visual_check.py --waive`, because
Claude Code's Write tool refuses paths under `.git/`). The git common dir is the same for every
worktree and for both processes whatever `TMPDIR` each one sees.

A fault counts as fixed only when a later run re-checked the same url × width × theme and it is gone;
a page that did not render (`error`, `not run (auth)`) blocks like a fault until its url is waived.
Stdlib only, Python 3.10+.
"""

from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

NOT_RUN = "Visual check not run after the last frontend change."
SEPARATOR = re.compile(r"\s+(?:—|--|-)\s+")


@dataclass
class VisualConfig:
    paths: list[str] = field(default_factory=list)
    base_url: str = ""
    themes: dict[str, str] = field(default_factory=dict)
    pages: list[str] = field(default_factory=list)
    page_hints: list[str] = field(default_factory=list)
    auth_command: str | None = None


def _value(text: str) -> str:
    """Drop a trailing ` # comment` and backticks."""
    return re.sub(r"\s+#\s.*$", "", text).replace("`", "").strip()


def matches(pattern: str, path: str) -> bool:
    """The profile path rule: a path with `*` is a glob, otherwise a file or a directory prefix."""
    pattern = pattern.removeprefix("./")
    if "*" in pattern:
        return fnmatch.fnmatchcase(path, pattern)
    if pattern in ("", "."):
        return True
    return path == pattern or path.startswith(pattern.rstrip("/") + "/")


def parse_visual(profile_text: str) -> VisualConfig | None:
    """The profile's `## Visual` section, or None when it is absent."""
    sec = re.search(r"^## Visual\n(.*?)(?=^## |\Z)", profile_text, re.S | re.M)
    if not sec:
        return None
    cfg = VisualConfig()
    key = ""
    for line in sec.group(1).splitlines():
        top = re.match(r"-\s*([\w-]+):\s*(.*)$", line)
        sub = re.match(r"\s+-\s+(.*)$", line)
        if top:
            key, val = top.group(1), _value(top.group(2))
            if key == "paths":
                cfg.paths = [p.strip() for p in val.split(",") if p.strip()]
            elif key == "base-url":
                cfg.base_url = val
            elif key == "auth-command":
                cfg.auth_command = val or None
        elif sub and key in ("themes", "pages", "page-hints"):
            val = _value(sub.group(1))
            if key == "themes":
                name, _, how = val.partition(":")
                if name.strip() and how.strip():
                    cfg.themes[name.strip()] = how.strip()
            elif key == "pages":
                cfg.pages.append(val)
            else:
                cfg.page_hints.append(val)
    if not cfg.themes:
        cfg.themes = {"light": "media light"}
    return cfg


def fault_id(check: str, url: str, width: int, theme: str, selector: str) -> str:
    return hashlib.sha1(f"{check}|{url}|{width}|{theme}|{selector}".encode()).hexdigest()[:10]


def runs_root(root: Path) -> Path | None:
    """`<git common dir>/qa-visual`, absolute; None outside a git repository."""
    try:
        proc = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-common-dir"],
                              capture_output=True, text=True, check=False)
    except OSError:
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    common = Path(proc.stdout.strip())
    if not common.is_absolute():
        common = Path(root) / common
    return common.resolve() / "qa-visual"


def parse_waivers(text: str) -> dict[str, str]:
    """`{id or url: reason}` from lines `` `<key>` — <reason> `` (a leading `- ` is allowed)."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"\s*(?:-\s+)?`([^`]+)`(.*)$", line)
        if not m:
            continue
        parts = SEPARATOR.split(" " + m.group(2).strip(), maxsplit=1)
        reason = parts[1].strip() if len(parts) == 2 else ""
        if reason:
            out[m.group(1).strip()] = reason
    return out


def add_waiver(runs: Path, key: str, reason: str) -> None:
    """Append `` `<key>` — <reason> `` to `runs/waivers.md` (key = fault id or url)."""
    reason = " ".join(reason.split())
    if not key.strip() or not reason:
        raise ValueError("a waiver needs a fault id or url and a reason")
    runs.mkdir(parents=True, exist_ok=True)
    with (runs / "waivers.md").open("a", encoding="utf-8") as fh:
        fh.write(f"`{key.strip()}` — {reason}\n")

def load_runs(runs: Path) -> list[dict]:
    """Valid manifests under `runs`, oldest first. A missing, partial or malformed manifest is skipped."""
    found: list[dict] = []
    for path in sorted(runs.glob("run-*/manifest.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("finished"), (int, float)) \
                and isinstance(data.get("results"), list):
            found.append(data)
    return sorted(found, key=lambda d: d["finished"])


def iso_seconds(stamp: str) -> float | None:
    """Epoch seconds of a transcript timestamp such as `2026-12-17T10:00:01.000Z`, or None."""
    try:
        return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def _same_root(run: dict, root: Path | None) -> bool:
    if root is None:
        return True
    try:
        return Path(str(run.get("root"))).resolve() == Path(root).resolve()
    except (OSError, RuntimeError):
        return False


def block_reason(runs: Path | None, changed_mtime: float | None, since: float | None = None,
                 root: Path | None = None) -> str | None:
    """Why the finish must not end yet, or None.

    `changed_mtime` is the newest modification time of the changed files the visual check covers;
    None means nothing it covers changed. Only runs of this checkout (`root`; all worktrees share the
    runs directory) started after the finish invocation (`since`) count. At least one of them must have
    started after the change (an edit during a run is not checked by it), and each url × width × theme
    keeps the result of its latest run, so a fault on a page that was not re-checked after a fix still blocks.
    """
    if changed_mtime is None:
        return None
    scoped = [r for r in (load_runs(runs) if runs and runs.is_dir() else [])
              if _same_root(r, root) and (since is None or r.get("started", r["finished"]) >= since)]
    if not any(r.get("started", r["finished"]) > changed_mtime for r in scoped):
        return NOT_RUN
    latest: dict[tuple, dict] = {}
    for run in scoped:
        for res in run["results"]:
            if isinstance(res, dict):
                latest[(res.get("url"), res.get("width"), res.get("theme"))] = res
    try:
        waived = parse_waivers((runs / "waivers.md").read_text(encoding="utf-8"))
    except OSError:
        waived = {}
    faults: list[str] = []
    pages: list[str] = []
    for res in latest.values():
        if res.get("status", "ok") != "ok":
            url = str(res.get("url"))
            if url not in waived and url not in pages:
                pages.append(url)
            continue
        for f in res.get("faults") or []:
            fid = str(f.get("id"))
            if fid not in waived and fid not in faults:
                faults.append(fid)
    parts = []
    if faults:
        parts.append("Visual faults neither fixed nor waived: " + ", ".join(faults))
    if pages:
        parts.append("pages not rendered: " + ", ".join(pages))
    return ("; ".join(parts) + ".") if parts else None
