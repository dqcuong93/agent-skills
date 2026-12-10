"""Branch-name and commit-message rules shared by the git hooks.

Pure functions: each returns a list of violation lines (empty = OK). The repo's
issue key (if it has one) is passed in by the caller, never hardcoded here.
"""

from __future__ import annotations

import re

MAX_SUBJECT = 72
RELEASE = re.compile(r"Release v\d+\.\d+\.\d+")
PASSTHROUGH = ("Merge ", 'Revert "', 'Reapply "', "fixup! ", "squash! ", "amend! ")
KEY_PREFIX = re.compile(r"([A-Z][A-Z0-9_]*)-\d+ ")
KEY_GLUED = re.compile(r"[A-Z][A-Z0-9_]*-\d+[^\w\s]")  # "ABC-1: Fix", "ABC-1- Fix"
AI_TOOLS = r"(claude|anthropic|copilot|cursor|chatgpt|openai|gemini|codex)"
CONVENTIONAL = re.compile(r"[a-z]+(\([^)]*\))?!?:\s")
AI_LINES = (
    re.compile(rf"^co-authored-by:.*{AI_TOOLS}", re.IGNORECASE),
    re.compile(r"^claude-session:", re.IGNORECASE),
    re.compile(rf"^\W*generated (with|by) .*{AI_TOOLS}", re.IGNORECASE),
)
PROTECTED = ("main", "master")
# what `git pull` / `git merge origin/<x>` write when they bring the remote into a local branch
PULL_MERGE = re.compile(r"Merge (branch '[^']+' of \S+|remote-tracking branch '[^']+')")


def _key_hint(key: str | None) -> str:
    return f"'{key}-<n> '" if key else "no key (this repo has none)"


def _check_subject(subject: str, key: str | None) -> list[str]:
    if subject.startswith(PASSTHROUGH):
        return []
    if subject.startswith("Release"):
        if RELEASE.fullmatch(subject):
            return []
        return [f"release subject must be exactly 'Release vX.Y.Z', got {subject!r}"]

    violations: list[str] = []
    summary = subject
    match = KEY_PREFIX.match(subject)
    if not match and KEY_GLUED.match(subject):
        violations.append("key must be followed by one space: 'KEY-n Summary', no ':' or '-'")
    if match:
        if match.group(1) != key:
            violations.append(f"key {match.group(1)!r} not allowed here; expected {_key_hint(key)}")
        summary = subject[match.end() :]
    if CONVENTIONAL.match(summary):
        violations.append("no 'type(scope):' / 'type:' prefix; write '[KEY-n ]<Summary>'")
    elif summary and not summary[0].isupper():
        violations.append("summary must start with an uppercase letter")
    if subject.endswith("."):
        violations.append("subject must not end with a period")
    if len(subject) > MAX_SUBJECT:
        violations.append(f"subject is {len(subject)} chars; max {MAX_SUBJECT} including the key")
    return violations


def check_commit_message(message: str, key: str | None) -> list[str]:
    """Check a comment-stripped commit message; return violation lines."""
    lines = message.replace("\r\n", "\n").split("\n")
    violations = _check_subject(lines[0], key)
    if len(lines) > 1 and lines[1].strip():
        violations.append("line 2 must be a blank line between subject and body")
    for line in lines[1:]:
        if any(p.search(line) for p in AI_LINES):
            violations.append(f"AI attribution line not allowed: {line.strip()!r}")
    return violations


def check_branch_name(name: str, key: str | None) -> list[str]:
    """Check a branch name (without refs/heads/); return violation lines."""
    if name in PROTECTED:
        return []
    key_part = rf"(?:{re.escape(key)}-\d+-)?" if key else ""
    if re.fullmatch(rf"(?:feature|bugfix)/{key_part}[a-z0-9]+(?:-[a-z0-9]+)*", name):
        return []
    return [
        f"branch {name!r} must be 'feature/<slug>' or 'bugfix/<slug>', slug ASCII kebab-case"
        + (f", optional '{key}-<n>-' prefix for a migrated card" if key else "")
    ]


def check_agent_commit(branch: str, subject: str) -> list[str]:
    """Agent sessions may not commit on main/master, except the release commit and a pull merge."""
    if branch in PROTECTED and not RELEASE.fullmatch(subject) and not PULL_MERGE.match(subject):
        return [f"agents may not commit on {branch!r}; use a feature/bugfix branch"]
    return []
