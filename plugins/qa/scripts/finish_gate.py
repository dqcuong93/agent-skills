#!/usr/bin/env python3
"""Stop hook for /qa:finish: block the stop while a required profile reviewer has not run.

Registered in the frontmatter of skills/finish/SKILL.md. Reads the hook input on stdin
(`transcript_path`, `stop_hook_active`, `cwd`) and prints a block decision, or nothing:

- acts only when the latest real user prompt of the main transcript is the `<plugin>:finish`
  invocation (the hook stays registered for the rest of the session);
- required reviewers are the `## Finish` → `reviewers:` entries of `.claude/project-profile.md`
  whose paths match a changed file. Changed files follow finish's § Change scope: uncommitted
  changes plus `git diff <default>...HEAD`, `<default>` from `origin/HEAD`, else `main`, else
  `master`. A path with `*` is a glob, otherwise a directory prefix (review's step 2 rule);
- a reviewer ran when a `Skill` call to it, made after that invocation and not answered with an
  error, is in the main transcript or in one of the session's `subagents/*.jsonl` (forks).

It fails open: any error or missing input allows the stop, and with `stop_hook_active` set
(it already blocked once) it allows the stop, so it never traps a session.
Stdlib only, Python 3.10+.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

PLUGIN_JSON = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"
WAIT_ENV = "QA_FINISH_GATE_WAIT"
REASON = "Profile reviewer(s) not run: {}. Run them, merge their findings, then finish."
SEPARATOR = re.compile(r"\s+(?:—|--|-)\s+")


def finish_name() -> str:
    try:
        return json.loads(PLUGIN_JSON.read_text())["name"] + ":finish"
    except (OSError, ValueError, KeyError):
        return "qa:finish"


def same_skill(a: str, b: str) -> bool:
    """Equal names, or equal after the plugin prefix (`ui` and `p:ui` are the same reviewer)."""
    return a == b or a.rsplit(":", 1)[-1] == b.rsplit(":", 1)[-1]


def _clean(text: str) -> str:
    return re.sub(r"\([^)]*\)", "", text).replace("`", "").strip()


def reviewer_entries(profile_text: str) -> list[tuple[list[str], str]]:
    """`(paths, skill)` for each `reviewers:` entry of the profile's `## Finish` section."""
    sec = re.search(r"^## Finish\n(.*?)(?=^## |\Z)", profile_text, re.S | re.M)
    if not sec:
        return []
    raw: list[str] = []
    inside = False
    for line in sec.group(1).splitlines():
        top = re.match(r"-\s*([\w-]+):\s*(.*)$", line)
        if top:
            inside = top.group(1) == "reviewers"
            if inside:
                raw.extend(top.group(2).split(";"))
        elif inside and re.match(r"\s+-\s+", line):
            raw.extend(line.strip()[1:].split(";"))
    entries: list[tuple[list[str], str]] = []
    for item in raw:
        parts = SEPARATOR.split(item.strip(), maxsplit=1)
        if len(parts) != 2:
            continue
        paths = [p for p in (_clean(x) for x in _clean(parts[0]).split(",")) if p]
        skill = _clean(parts[1]).split()[0] if _clean(parts[1]) else ""
        if paths and skill:
            entries.append((paths, skill))
    return entries


def _matches(pattern: str, path: str) -> bool:
    pattern = pattern.removeprefix("./")
    if "*" in pattern:
        return fnmatch.fnmatchcase(path, pattern)
    if pattern in ("", "."):
        return True
    return path == pattern or path.startswith(pattern.rstrip("/") + "/")


def required_reviewers(profile_text: str, changed: list[str]) -> list[str]:
    names: list[str] = []
    for paths, skill in reviewer_entries(profile_text):
        if skill not in names and any(_matches(p, f) for p in paths for f in changed):
            names.append(skill)
    return names


def _git(root: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def changed_files(root: Path) -> list[str]:
    status = _git(root, "status", "--porcelain", "--untracked-files=normal")
    if status is None:
        return []
    files = {line[3:].split(" -> ")[-1].strip('"') for line in status.splitlines() if len(line) > 3}
    head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    candidates = [head.strip()] if head and head.strip() else ["main", "master"]
    for base in candidates:
        if _git(root, "rev-parse", "--verify", "--quiet", base) is not None:
            diff = _git(root, "diff", "--name-only", f"{base}...HEAD")
            files.update(x for x in (diff or "").splitlines() if x)
            break
    return sorted(files)


def read_lines(path: Path) -> list[dict]:
    lines: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return lines
    for raw in text.splitlines():
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            lines.append(obj)
    return lines


def _blocks(line: dict) -> list:
    content = (line.get("message") or {}).get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content if isinstance(content, list) else []


def _skill_uses(line: dict) -> list[dict]:
    if line.get("type") != "assistant":
        return []
    return [b for b in _blocks(line) if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "Skill"]


def _is_prompt(line: dict) -> bool:
    if line.get("type") != "user" or line.get("isMeta"):
        return False
    blocks = [b for b in _blocks(line) if isinstance(b, dict)]
    return bool(blocks) and not any(b.get("type") == "tool_result" for b in blocks)


def latest_finish(main_lines: list[dict], name: str = "qa:finish") -> str | None:
    """Timestamp of the latest finish invocation when it is the latest real user prompt (or follows it)."""
    tag = f"<command-name>/{name}</command-name>"
    found: str | None = None
    for line in main_lines:
        if _is_prompt(line):
            texts = " ".join(str(b.get("text", "")) for b in _blocks(line) if isinstance(b, dict))
            found = line.get("timestamp", "") if tag in texts else None
        elif any((u.get("input") or {}).get("skill") == name for u in _skill_uses(line)):
            found = line.get("timestamp", "")
    return found


def skills_called(lines: list[dict], since: str) -> set[str]:
    """Names of Skill calls at or after `since` whose tool result is not an error."""
    errors = {b.get("tool_use_id") for line in lines for b in _blocks(line)
              if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error")}
    called: set[str] = set()
    for line in lines:
        if line.get("timestamp", "") < since:
            continue
        for use in _skill_uses(line):
            skill = (use.get("input") or {}).get("skill")
            if skill and use.get("id") not in errors:
                called.add(skill)
    return called


def _missing(transcript: Path, since: str, required: list[str]) -> list[str]:
    called = skills_called(read_lines(transcript), since)
    for sub in sorted(transcript.with_suffix("").joinpath("subagents").glob("*.jsonl")):
        called |= skills_called(read_lines(sub), since)
    return [r for r in required if not any(same_skill(r, c) for c in called)]


def main() -> int:
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(data, dict) or data.get("stop_hook_active") or not data.get("transcript_path"):
        return 0
    transcript = Path(data["transcript_path"])
    since = latest_finish(read_lines(transcript), finish_name())
    if since is None:
        return 0
    root = Path(data.get("cwd") or os.getcwd())
    try:
        profile = (root / ".claude" / "project-profile.md").read_text(encoding="utf-8")
    except OSError:
        return 0
    required = required_reviewers(profile, changed_files(root))
    if not required:
        return 0
    missing = _missing(transcript, since, required)
    if missing:
        try:
            time.sleep(float(os.environ.get(WAIT_ENV, "1.0")))
        except ValueError:
            time.sleep(1.0)
        missing = _missing(transcript, since, required)
    if missing:
        print(json.dumps({"decision": "block", "reason": REASON.format(", ".join(missing))}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open: a broken gate must never trap the session
        sys.exit(0)
