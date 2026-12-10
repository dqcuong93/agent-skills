"""Entry points for the pre-commit hooks `git-commit-msg` and `git-branch-name`."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from git_conventions.rules import check_agent_commit, check_branch_name, check_commit_message

SCISSORS = "------------------------ >8 ------------------------"
ZERO_SHA = "0" * 40
AUTO_COMMENT_CHARS = "#;@!$%^&|:"  # the order git tries for core.commentChar=auto


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default=None, help="the repo's issue key, e.g. ABC")
    return parser


def _git_config(name: str) -> str:
    result = subprocess.run(["git", "config", "--get", name], capture_output=True, text=True, check=False)
    return result.stdout.strip()


def _is_template_line(line: str, comment: str) -> bool:
    """A line git's own editor template writes: the comment string alone or followed by a space/tab."""
    return line == comment or line.startswith((comment + " ", comment + "\t"))


def _comment_string(lines: list[str]) -> str:
    configured = _git_config("core.commentString") or _git_config("core.commentChar") or "#"
    if configured != "auto":
        return configured
    for char in AUTO_COMMENT_CHARS:
        if any(_is_template_line(line, char) for line in lines):
            return char
    return "#"


def _strip_comments(text: str) -> str:
    """Drop comment lines and everything after the scissors line, like git's default cleanup.

    `git commit -m "#42 Fix"` has no editor and keeps that line (cleanup=whitespace). A message
    whose every non-blank line is a comment but not one written by git's template is that case:
    it is returned whole so it gets checked instead of slipping through as empty.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    comment = _comment_string(lines)
    kept: list[str] = []
    for line in lines:
        if line == f"{comment} {SCISSORS}":
            break
        if not line.startswith(comment):
            kept.append(line)
    message = "\n".join(kept).strip("\n")
    if message.strip():
        return message
    if any(line.strip() and not _is_template_line(line, comment) for line in lines):
        return "\n".join(line for line in lines).strip("\n")
    return ""


def _report(title: str, violations: list[str]) -> int:
    if not violations:
        return 0
    print(title, file=sys.stderr)
    for violation in violations:
        print(f"  - {violation}", file=sys.stderr)
    return 1


def _current_branch() -> str:
    result = subprocess.run(
        ["git", "symbolic-ref", "--short", "-q", "HEAD"], capture_output=True, text=True, check=False
    )
    return result.stdout.strip()


def commit_msg_main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """commit-msg hook: argv is [--key KEY] MSG_FILE."""
    parser = _parser()
    parser.add_argument("msg_file")
    args = parser.parse_args(argv)
    env = os.environ if env is None else env

    message = _strip_comments(Path(args.msg_file).read_text(encoding="utf-8-sig"))
    if not message.strip():
        return 0  # git aborts an empty message itself
    violations = check_commit_message(message, args.key)
    if "CLAUDECODE" in env:
        violations += check_agent_commit(_current_branch(), message.split("\n", 1)[0])
    return _report("commit message rejected:", violations)


def branch_main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    """pre-push hook: checks the remote branch name pre-commit passes in the environment."""
    args = _parser().parse_args(argv)
    env = os.environ if env is None else env

    remote_ref = env.get("PRE_COMMIT_REMOTE_BRANCH", "")
    if env.get("PRE_COMMIT_TO_REF", "") == ZERO_SHA or not remote_ref.startswith("refs/heads/"):
        return 0  # deletes and tags are not branch names
    name = remote_ref.removeprefix("refs/heads/")
    return _report("branch name rejected:", check_branch_name(name, args.key))
