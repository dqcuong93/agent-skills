#!/usr/bin/env python3
"""Tests for git_conventions (commit message, branch name and agent rules, plus the hook entry points)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from git_conventions.rules import (  # noqa: E402
    check_agent_commit,
    check_branch_name,
    check_commit_message,
)


class CommitMessageTests(unittest.TestCase):
    def ok(self, message: str, key: str | None = "ABC") -> None:
        self.assertEqual(check_commit_message(message, key), [], message)

    def bad(self, message: str, fragment: str, key: str | None = "ABC") -> None:
        violations = check_commit_message(message, key)
        self.assertTrue(any(fragment in v for v in violations), f"{message!r} -> {violations}")

    def test_plain_and_keyed_subjects(self) -> None:
        self.ok("Drop Jira ID requirement from commit format")
        self.ok("ABC-603 Add login flow")

    def test_release_subject(self) -> None:
        self.ok("Release v3.11.0")
        self.bad("Release 3.11.0", "Release vX.Y.Z")
        self.bad("Release v3.11", "Release vX.Y.Z")

    def test_body_needs_blank_line(self) -> None:
        self.ok("Fix login\n\nBody says why.")
        self.bad("Fix login\nno blank line", "blank line")

    def test_crlf(self) -> None:
        self.ok("Fix login\r\n\r\nBody.\r\n")

    def test_keys(self) -> None:
        self.bad("XYZ-12 Fix login", "ABC")
        self.bad("ABC-1 Fix login", "key", key=None)

    def test_uppercase(self) -> None:
        self.bad("fix login", "uppercase")
        self.bad("ABC-603 add flow", "uppercase")

    def test_conventional_prefix(self) -> None:
        self.bad("feat(qa): Add x", "type(scope)")
        self.bad("chore: Bump", "type(scope)")
        self.bad("ABC-41 release: v1.8.1", "type(scope)", key="ABC")

    def test_trailing_period(self) -> None:
        self.bad("Fix login.", "period")

    def test_length(self) -> None:
        self.bad("A" * 73, "72")
        self.ok("ABC-1 " + "A" * 66)  # exactly 72
        self.bad("ABC-1 " + "A" * 67, "72")

    def test_passthrough(self) -> None:
        for subject in ["Merge branch 'x'", 'Revert "Fix login"', "fixup! whatever", "squash! x", "amend! x"]:
            self.ok(subject)

    def test_ai_trailers(self) -> None:
        self.bad("Fix x\n\nCo-Authored-By: Claude <noreply@anthropic.com>", "AI")
        self.bad("Fix x\n\nco-authored-by: GitHub Copilot <x@y>", "AI")
        self.bad("Fix x\n\nClaude-Session: abc", "AI")
        self.bad("Fix x\n\n🤖 Generated with [Claude Code](https://claude.com)", "AI")

    def test_prose_and_human_coauthor_allowed(self) -> None:
        self.ok("Fix x\n\nExplain how claude handles retries.")
        self.ok("Fix x\n\nCo-Authored-By: Jane Doe <jane@example.com>")


class BranchNameTests(unittest.TestCase):
    def test_valid(self) -> None:
        for name in ["main", "feature/add-login", "bugfix/fix-2", "feature/ABC-603-add-login"]:
            self.assertEqual(check_branch_name(name, "ABC"), [], name)

    def test_invalid(self) -> None:
        for name in ["feature/đăng-nhập", "feature/Add-Login", "hotfix/x", "feature/a--b", "feature/XYZ-1-x", "wip"]:
            self.assertNotEqual(check_branch_name(name, "ABC"), [], name)

    def test_key_without_repo_key(self) -> None:
        self.assertNotEqual(check_branch_name("feature/ABC-1-x", None), [])


class AgentCommitTests(unittest.TestCase):
    def test_main_blocked_except_release(self) -> None:
        self.assertNotEqual(check_agent_commit("main", "Fix x"), [])
        self.assertNotEqual(check_agent_commit("master", "Fix x"), [])
        self.assertEqual(check_agent_commit("main", "Release v3.11.0"), [])

    def test_feature_branch_allowed(self) -> None:
        self.assertEqual(check_agent_commit("feature/x", "Fix x"), [])


class CommitMsgHookTests(unittest.TestCase):
    def run_hook(self, text: str, argv: list[str], env: dict[str, str] | None = None, cwd: Path | None = None) -> tuple[int, str]:
        from git_conventions.cli import commit_msg_main

        with tempfile.TemporaryDirectory() as tmp:
            msg = Path(tmp) / "COMMIT_EDITMSG"
            msg.write_bytes(text.encode())
            err = StringIO()
            old = os.getcwd()
            os.chdir(cwd or tmp)
            try:
                with redirect_stderr(err):
                    code = commit_msg_main([*argv, str(msg)], env=env or {})
            finally:
                os.chdir(old)
        return code, err.getvalue()

    def test_comments_and_scissors_ignored(self) -> None:
        text = "Fix x\n# Please enter the commit message\n# ------------------------ >8 ------------------------\ndiff --git a b\n"
        self.assertEqual(self.run_hook(text, ["--key", "ABC"])[0], 0)

    def test_empty_message_left_to_git(self) -> None:
        self.assertEqual(self.run_hook("# only comments\n", ["--key", "ABC"])[0], 0)

    def test_crlf_file(self) -> None:
        self.assertEqual(self.run_hook("Fix x\r\n\r\nWhy.\r\n# comment\r\n", ["--key", "ABC"])[0], 0)

    def test_utf8_bom(self) -> None:
        self.assertEqual(self.run_hook("﻿Fix x\n", ["--key", "ABC"])[0], 0)

    def test_leading_blank_lines(self) -> None:
        self.assertEqual(self.run_hook("\n\nFix x\n", ["--key", "ABC"])[0], 0)
        self.assertEqual(self.run_hook("\n\nfix x\n", ["--key", "ABC"])[0], 1)

    def test_ai_trailer_in_file(self) -> None:
        code, err = self.run_hook("Fix x\n\nCo-Authored-By: Claude <noreply@anthropic.com>\n", ["--key", "ABC"])
        self.assertEqual(code, 1)
        self.assertIn("AI", err)

    def test_violation_exits_1(self) -> None:
        code, err = self.run_hook("fix x\n", ["--key", "ABC"])
        self.assertEqual(code, 1)
        self.assertIn("uppercase", err)

    def test_agent_on_main(self) -> None:
        with tempfile.TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
            cwd = Path(repo)
            self.assertEqual(self.run_hook("Fix x\n", [], env={"CLAUDECODE": "1"}, cwd=cwd)[0], 1)
            self.assertEqual(self.run_hook("Fix x\n", [], env={}, cwd=cwd)[0], 0)
            self.assertEqual(self.run_hook("Release v1.0.0\n", [], env={"CLAUDECODE": "1"}, cwd=cwd)[0], 0)


class BranchHookTests(unittest.TestCase):
    def run_hook(self, remote_branch: str, to_ref: str = "abc") -> int:
        from git_conventions.cli import branch_main

        with redirect_stderr(StringIO()):
            return branch_main(
                ["--key", "ABC"],
                env={"PRE_COMMIT_REMOTE_BRANCH": remote_branch, "PRE_COMMIT_TO_REF": to_ref},
            )

    def test_bad_branch(self) -> None:
        self.assertEqual(self.run_hook("refs/heads/feature/Bad"), 1)

    def test_good_branch(self) -> None:
        self.assertEqual(self.run_hook("refs/heads/feature/ok-name"), 0)

    def test_tag_skipped(self) -> None:
        self.assertEqual(self.run_hook("refs/tags/v1.0.0"), 0)

    def test_delete_skipped(self) -> None:
        self.assertEqual(self.run_hook("refs/heads/feature/Bad", to_ref="0" * 40), 0)


if __name__ == "__main__":
    unittest.main()
