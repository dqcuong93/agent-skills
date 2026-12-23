#!/usr/bin/env python3
"""Stop hook for /qa:finish: block the stop while a required reviewer or the visual check has not run.

Registered in the frontmatter of skills/finish/SKILL.md. Reads the hook input on stdin
(`transcript_path`, `stop_hook_active`, `cwd`) and prints a block decision, or nothing:

- acts only when the latest real user prompt of the main transcript is the `<plugin>:finish`
  invocation (the hook stays registered for the rest of the session); a background task's
  notification is not a prompt;
- waits while a subagent (the forked review) still runs: its end starts a new turn and a new Stop;
- without a profile at the git root it allows the stop and tells the user so;
- required reviewers are the `## Finish` → `reviewers:` entries of `.claude/project-profile.md`
  whose paths match a changed file. Changed files follow finish's § Change scope: uncommitted
  changes plus `git diff <default>...HEAD`, `<default>` from `origin/HEAD`, else `main`, else
  `master`. A path with `*` is a glob, otherwise a directory prefix (review's step 2 rule);
- a reviewer ran when a `Skill` call to it, made after that invocation and not answered with an
  error, is in the main transcript or in one of the session's `subagents/*.jsonl` (forks).
- the visual check is required when the profile has a `## Visual` section and a changed file matches
  its `paths`; it blocks while no run started after the newest such change, or while a fault or a
  page that did not render is neither fixed nor waived (`visual_rules.block_reason`). Both reasons
  go in one block message.

It fails open: any error or missing input allows the stop. It blocks once per finish: with `stop_hook_active`
set, or when the transcript already holds its own block after the invocation (a background task that ends
later starts a new turn, where `stop_hook_active` is false again), it allows the stop. It never traps a session.
Stdlib only, Python 3.10+.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profile_rules  # noqa: E402  (sibling module, stdlib only)
import visual_rules  # noqa: E402  (sibling module, stdlib only)

PLUGIN_JSON = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"
WAIT_ENV = "QA_FINISH_GATE_WAIT"
REASON = "Profile reviewer(s) not run: {}. Run them, merge their findings, then finish."
OWN_REASONS = (REASON.split("{}")[0], visual_rules.NOT_RUN, visual_rules.FAULTS, visual_rules.PAGES)
SKIPPED = "qa finish gate skipped: no .claude/project-profile.md at the git root, so no reviewer or visual check is enforced."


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
    sec = profile_rules.section(profile_text, "Finish")
    if sec is None:
        return []
    raw: list[str] = []
    inside = False
    for line in sec.splitlines():
        top = re.match(r"-\s*([\w-]+):\s*(.*)$", line)
        if top:
            inside = top.group(1) == "reviewers"
            if inside:
                raw.extend(top.group(2).split(";"))
        elif inside and re.match(r"\s+-\s+", line):
            raw.extend(line.strip()[1:].split(";"))
    entries: list[tuple[list[str], str]] = []
    for item in raw:
        parts = profile_rules.SEPARATOR.split(item.strip(), maxsplit=1)
        if len(parts) != 2:
            continue
        paths = [p for p in (_clean(x) for x in _clean(parts[0]).split(",")) if p]
        skill = _clean(parts[1]).split()[0] if _clean(parts[1]) else ""
        if paths and skill:
            entries.append((paths, skill))
    return entries


def required_reviewers(profile_text: str, changed: list[str]) -> list[str]:
    names: list[str] = []
    for paths, skill in reviewer_entries(profile_text):
        if skill not in names and any(profile_rules.matches(p, f) for p in paths for f in changed):
            names.append(skill)
    return names


def _git(root: Path, *args: str) -> str | None:
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False,
                              encoding="utf-8", errors="surrogateescape")  # -z file names are raw bytes
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def changed_files(root: Path) -> list[str]:
    status = _git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    if status is None:
        return []
    files: set[str] = set()
    entries = iter(status.split("\0"))  # -z: names are not quoted, and a rename's old name is the next entry
    for entry in entries:
        if len(entry) > 3:
            files.add(entry[3:])
            if "R" in entry[:2] or "C" in entry[:2]:
                next(entries, None)
    head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    candidates = [head.strip()] if head and head.strip() else ["main", "master"]
    for base in candidates:
        if _git(root, "rev-parse", "--verify", "--quiet", base) is not None:
            diff = _git(root, "diff", "--name-only", "-z", f"{base}...HEAD")
            files.update(x for x in (diff or "").split("\0") if x)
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
    """A line the user typed. Claude Code also writes user lines itself: a finished background task, with another
    `origin.kind` (older versions write no `origin`), and the summary after a compaction."""
    if line.get("type") != "user" or line.get("isMeta") or line.get("isCompactSummary"):
        return False
    if (line.get("origin") or {}).get("kind", "human") != "human":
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


def already_blocked(main_lines: list[dict], since: str) -> bool:
    """True when this hook already blocked the finish that started at `since`."""
    for line in main_lines:
        if line.get("type") != "user" or line.get("timestamp", "") < since:
            continue
        for b in _blocks(line):
            text = str(b.get("text", "")) if isinstance(b, dict) else ""
            if text.startswith("Stop hook feedback:") and any(r in text for r in OWN_REASONS):
                return True
    return False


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


def visual_reason(root: Path, profile_text: str, changed: list[str], since: str | None = None) -> str | None:
    """The visual check's block reason, or None (no `## Visual`, nothing it covers changed, or clean)."""
    cfg = visual_rules.parse_visual(profile_text)
    if cfg is None:
        return None
    mtimes = []
    for rel in changed:
        if any(profile_rules.matches(p, rel) for p in cfg.paths):
            try:
                mtimes.append((root / rel).stat().st_mtime)
            except OSError:  # deleted in this change: nothing left to render
                continue
    return visual_rules.block_reason(visual_rules.runs_root(root), max(mtimes) if mtimes else None,
                                     since=visual_rules.iso_seconds(since) if since else None, root=root)

def main() -> int:
    try:
        data = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(data, dict) or data.get("stop_hook_active") or not data.get("transcript_path"):
        return 0
    transcript = Path(data["transcript_path"])
    lines = read_lines(transcript)
    since = latest_finish(lines, finish_name())
    if since is None or already_blocked(lines, since):
        return 0
    if any(t.get("type") == "subagent" and t.get("status") == "running" for t in data.get("background_tasks") or []):
        return 0  # its end starts a new turn, and this hook runs again
    cwd = Path(data.get("cwd") or os.getcwd())
    root = Path((_git(cwd, "rev-parse", "--show-toplevel") or "").rstrip("\n") or cwd)
    try:
        profile = (root / ".claude" / "project-profile.md").read_text(encoding="utf-8")
    except OSError:
        print(json.dumps({"systemMessage": SKIPPED}))
        return 0
    changed = changed_files(root)
    required = required_reviewers(profile, changed)
    missing = _missing(transcript, since, required) if required else []
    if missing:
        try:
            time.sleep(float(os.environ.get(WAIT_ENV, "1.0")))
        except ValueError:
            time.sleep(1.0)
        missing = _missing(transcript, since, required)
    reasons = [REASON.format(", ".join(missing))] if missing else []
    visual = visual_reason(root, profile, changed, since)
    if visual:
        reasons.append(visual)
    if reasons:
        print(json.dumps({"decision": "block", "reason": " ".join(reasons)}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open: a broken gate must never trap the session
        sys.exit(0)
