"""Entry points for the pre-commit hooks `git-commit-msg` and `git-branch-name`."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from git_conventions.rules import check_agent_commit, check_branch_name, check_commit_message

SCISSORS = "# ------------------------ >8 ------------------------"
ZERO_SHA = "0" * 40


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default=None, help="the repo's issue key, e.g. ABC")
    return parser


def _strip_comments(text: str) -> str:
    kept: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line == SCISSORS:
            break
        if not line.startswith("#"):
            kept.append(line)
    return "\n".join(kept).strip("\n")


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
