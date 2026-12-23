#!/usr/bin/env python3
"""Tests for plugins/qa/scripts/finish_gate.py, run against fake projects and fake transcripts."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "qa" / "scripts" / "finish_gate.py"

PROFILE = """---
stacks: [vue]
---

# Project profile

## Commands

- test:

## Finish

- reviewers: `fe/` — `ui-ux-pro-max:ui-ux-pro-max`; `docs/**` — `doc-review`
- commit-format:

## Severity overrides
"""


def write(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def project(tmp: Path, changed: list[str], profile: str | None = PROFILE) -> Path:
    """A git repo on `main` with one commit; `changed` files are left uncommitted."""
    root = tmp / "proj"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root / "README.md", "x\n")
    if profile is not None:
        write(root / ".claude" / "project-profile.md", profile)
    git(root, "add", "README.md")
    if profile is not None:
        git(root, "add", ".claude/project-profile.md")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
    for rel in changed:
        write(root / rel, "changed\n")
    return root


def ts(n: int) -> str:
    return f"2026-12-17T10:00:{n:02d}.000Z"


def prompt(text: str, n: int) -> dict:
    return {"type": "user", "timestamp": ts(n), "message": {"role": "user", "content": text}}


def finish_cmd(n: int, args: str = "") -> dict:
    text = f"<command-message>qa:finish</command-message>\n<command-name>/qa:finish</command-name>\n<command-args>{args}</command-args>"
    return prompt(text, n)


def meta(n: int) -> dict:
    return {"type": "user", "isMeta": True, "timestamp": ts(n),
            "message": {"role": "user", "content": [{"type": "text", "text": "Base directory for this skill: x"}]}}


def feedback(reason: str, n: int) -> dict:
    """The line Claude Code writes when a Stop hook blocks."""
    return {**prompt(f"Stop hook feedback:\n{reason}", n), "isMeta": True}


def skill_call(name: str, n: int, call_id: str) -> dict:
    return {"type": "assistant", "timestamp": ts(n), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": call_id, "name": "Skill", "input": {"skill": name}}]}}


def skill_result(call_id: str, n: int, is_error: bool = False) -> dict:
    return {"type": "user", "timestamp": ts(n), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": call_id, "is_error": is_error, "content": "ok"}]}}


def ran(name: str, n: int, call_id: str) -> list[dict]:
    return [skill_call(name, n, call_id), skill_result(call_id, n)]


def transcript(path: Path, lines: list[dict], garbage: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [json.dumps(line) for line in lines]
    if garbage:
        rows.insert(1, "{not json")
    path.write_text("\n".join(rows) + "\n")
    return path


def run_gate(cwd: Path, transcript_path: Path, active: bool = False, **extra) -> tuple[int, str]:
    payload = {"transcript_path": str(transcript_path), "stop_hook_active": active, "cwd": str(cwd),
               "hook_event_name": "Stop", **extra}
    env = {**os.environ, "QA_FINISH_GATE_WAIT": "0"}
    proc = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, cwd=cwd)
    return proc.returncode, proc.stdout.strip()


def load_module():
    spec = importlib.util.spec_from_file_location("finish_gate", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.main = self.tmp / "projects" / "sess.jsonl"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def passes(self, root: Path, active: bool = False) -> None:
        code, out = run_gate(root, self.main, active)
        self.assertEqual((code, out), (0, ""))

    def blocks(self, root: Path, *names: str, absent: tuple[str, ...] = ()) -> None:
        code, out = run_gate(root, self.main)
        self.assertEqual(code, 0)
        self.assertTrue(out, "expected a block decision, got no output")
        decision = json.loads(out)
        self.assertEqual(decision["decision"], "block")
        self.assertTrue(decision["reason"].startswith("Profile reviewer(s) not run: "), decision["reason"])
        self.assertTrue(decision["reason"].endswith("Run them, merge their findings, then finish."))
        for name in names:
            self.assertIn(name, decision["reason"])
        for name in absent:
            self.assertNotIn(name, decision["reason"])

    def test_no_finish_passes(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [prompt("fix the button", 1)])
        self.passes(root)

    def test_reviewer_in_main_transcript_passes(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), meta(1), *ran("ui-ux-pro-max:ui-ux-pro-max", 2, "c1")])
        self.passes(root)

    def test_reviewer_only_in_subagent_passes(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        transcript(self.tmp / "projects" / "sess" / "subagents" / "agent-1.jsonl",
                   ran("ui-ux-pro-max:ui-ux-pro-max", 3, "c2"))
        self.passes(root)

    def test_missing_reviewer_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        self.blocks(root, "ui-ux-pro-max")

    def test_stop_hook_active_passes(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        self.passes(root, active=True)

    def test_later_prompt_after_finish_passes(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1"), prompt("thanks", 3)])
        self.passes(root)

    def test_errored_reviewer_call_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), skill_call("ui-ux-pro-max:ui-ux-pro-max", 2, "c1"),
                               skill_result("c1", 2, is_error=True)])
        self.blocks(root, "ui-ux-pro-max")

    def test_qualified_name_matches_bare_name(self) -> None:
        bare = PROFILE.replace("`ui-ux-pro-max:ui-ux-pro-max`", "`ui-ux-pro-max`")
        cases = [(bare, "ui-ux-pro-max:ui-ux-pro-max"), (PROFILE, "ui-ux-pro-max")]
        for i, (profile, called) in enumerate(cases):
            with self.subTest(called=called):
                sub = self.tmp / f"q{i}"
                sub.mkdir()
                root = project(sub, ["fe/a.vue"], profile)
                transcript(self.main, [finish_cmd(1), *ran(called, 2, "c1")])
                self.passes(root)

    def test_call_before_latest_finish_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("ui-ux-pro-max:ui-ux-pro-max", 2, "c1"),
                               finish_cmd(3), *ran("qa:review", 4, "c2")])
        self.blocks(root, "ui-ux-pro-max")

    def test_unmatched_path_passes(self) -> None:
        root = project(self.tmp, ["be/x.py", "fe2/a.vue"])
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        self.passes(root)

    def test_two_reviewers_one_missing_names_it(self) -> None:
        root = project(self.tmp, ["fe/a.vue", "docs/guide/x.md"])
        transcript(self.main, [finish_cmd(1), *ran("ui-ux-pro-max:ui-ux-pro-max", 2, "c1")])
        self.blocks(root, "doc-review", absent=("ui-ux-pro-max",))

    def test_committed_branch_change_counts(self) -> None:
        root = project(self.tmp, [])
        git(root, "checkout", "-q", "-b", "feature/x")
        write(root / "fe" / "a.vue", "x\n")
        git(root, "add", "fe/a.vue")
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "fe")
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        self.blocks(root, "ui-ux-pro-max")

    def test_model_started_finish_counts(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [prompt("finish it", 1), *ran("qa:finish", 2, "c0"), *ran("qa:review", 3, "c1")])
        self.blocks(root, "ui-ux-pro-max")

    def test_background_notification_after_finish_still_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        note = {**prompt("<task-notification>\n<status>completed</status>", 4), "origin": {"kind": "task-notification"}}
        transcript(self.main, [{**finish_cmd(1), "origin": {"kind": "human"}}, *ran("qa:review", 2, "c1"), note])
        self.blocks(root, "ui-ux-pro-max")

    def test_blocks_once_even_after_a_later_notification(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        note = {**prompt("<task-notification>", 4), "origin": {"kind": "task-notification"}}
        gate = load_module()
        for reason in (gate.REASON.format("x"), gate.visual_rules.NOT_RUN, gate.visual_rules.FAULTS + "ab12.",
                       gate.visual_rules.PAGES + "http://x/."):
            with self.subTest(reason):
                transcript(self.main, [finish_cmd(1), feedback(reason, 3), note])
                self.passes(root)
        with self.subTest("another hook's feedback does not count"):
            transcript(self.main, [finish_cmd(1), feedback("Run the linter.", 3), note])
            self.blocks(root, "ui-ux-pro-max")
        with self.subTest("a block in an earlier finish does not count"):
            transcript(self.main, [finish_cmd(1), feedback(gate.REASON.format("x"), 2), finish_cmd(3)])
            self.blocks(root, "ui-ux-pro-max")

    def test_new_folder_above_the_reviewer_path_still_blocks(self) -> None:
        root = project(self.tmp, ["web/src/a.vue"], PROFILE.replace("`fe/`", "`web/src/`"))
        transcript(self.main, [finish_cmd(1)])
        self.blocks(root, "ui-ux-pro-max")

    def test_compaction_during_finish_still_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        summary = {**prompt("This session is being continued from a previous conversation", 3), "isCompactSummary": True}
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1"), summary])
        self.blocks(root, "ui-ux-pro-max")

    def test_profile_in_a_subfolder_does_not_replace_the_root_one(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        write(root / "app" / ".claude" / "project-profile.md", "# Project profile\n")
        transcript(self.main, [finish_cmd(1)])
        self.blocks(root / "app", "ui-ux-pro-max")

    @unittest.skipUnless(sys.platform == "linux", "needs a file system that keeps raw bytes in names")
    def test_file_name_that_is_not_utf8_still_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        with open(os.fsencode(root) + b"/caf\xe9.txt", "w") as f:
            f.write("x")
        transcript(self.main, [finish_cmd(1)])
        self.blocks(root, "ui-ux-pro-max")

    def test_running_subagent_defers_the_block(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1)])
        task = {"id": "a1", "type": "subagent", "status": "running"}
        self.assertEqual(run_gate(root, self.main, background_tasks=[task]), (0, ""))
        for other in ({**task, "status": "completed"}, {**task, "type": "shell"}):
            self.assertIn("block", run_gate(root, self.main, background_tasks=[other])[1], other)

    def test_session_in_a_subfolder_still_blocks(self) -> None:
        root = project(self.tmp, ["fe/a.vue"])
        transcript(self.main, [finish_cmd(1)])
        self.blocks(root / "fe", "ui-ux-pro-max")

    def test_no_profile_says_the_gate_was_skipped(self) -> None:
        root = project(self.tmp, ["fe/a.vue"], profile=None)
        transcript(self.main, [finish_cmd(1)])
        out = json.loads(run_gate(root, self.main)[1])
        self.assertNotIn("decision", out)
        self.assertIn("project-profile.md", out["systemMessage"])

    def test_changed_files_non_ascii_rename_and_committed(self) -> None:
        root = project(self.tmp, ["fe/hồ sơ.vue"])
        git(root, "mv", "README.md", "ĐỌC.md")
        self.assertEqual(load_module().changed_files(root), ["fe/hồ sơ.vue", "ĐỌC.md"])
        git(root, "checkout", "-q", "-b", "feature/x")
        git(root, "add", "fe/hồ sơ.vue")
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x")
        self.assertIn("fe/hồ sơ.vue", load_module().changed_files(root))

    def test_fail_open_inputs(self) -> None:
        with self.subTest("missing transcript"):
            root = project(self.tmp, ["fe/a.vue"])
            self.passes(root)
        with self.subTest("garbage line is skipped, the rest is read"):
            transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")], garbage=True)
            self.blocks(root, "ui-ux-pro-max")
        with self.subTest("empty reviewers"):
            sub = self.tmp / "empty-reviewers"
            sub.mkdir()
            root = project(sub, ["fe/a.vue"], PROFILE.replace(
                "`fe/` — `ui-ux-pro-max:ui-ux-pro-max`; `docs/**` — `doc-review`", ""))
            transcript(self.main, [finish_cmd(1)])
            self.passes(root)
        with self.subTest("not a git repo"):
            plain = self.tmp / "plain"
            write(plain / ".claude" / "project-profile.md", PROFILE)
            write(plain / "fe" / "a.vue", "x")
            transcript(self.main, [finish_cmd(1)])
            self.passes(plain)
        with self.subTest("stdin not json"):
            proc = subprocess.run([sys.executable, str(SCRIPT)], input="nope", capture_output=True, text=True)
            self.assertEqual((proc.returncode, proc.stdout), (0, ""))


VISUAL_PROFILE = PROFILE.replace("## Severity overrides", """## Visual

- paths: `fe/`
- base-url: http://localhost:8080

## Severity overrides""")


def write_run(root: Path, finished: float, faults: tuple[str, ...] = ()) -> None:
    """A visual-check manifest under `<git common dir>/qa-visual`, one result for `/` at 375 light."""
    run = root / ".git" / "qa-visual" / f"run-{finished}"
    res = {"url": "/", "width": 375, "theme": "light", "status": "ok", "detail": "",
           "faults": [{"id": f, "check": "contrast"} for f in faults]}
    write(run / "manifest.json", json.dumps({"root": str(root), "started": finished - 1, "finished": finished,
                                             "results": [res], "unverified": 0}))


class VisualGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.main = self.tmp / "projects" / "sess.jsonl"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def reviewed(self, changed: list[str], profile: str = VISUAL_PROFILE) -> Path:
        root = project(self.tmp, changed, profile)
        transcript(self.main, [finish_cmd(1), *ran("ui-ux-pro-max:ui-ux-pro-max", 2, "c1")])
        return root

    def reason(self, root: Path, active: bool = False) -> str:
        code, out = run_gate(root, self.main, active)
        self.assertEqual(code, 0)
        return json.loads(out)["reason"] if out else ""

    def test_visual_absent_section_passes(self) -> None:
        self.assertEqual(self.reason(self.reviewed(["fe/a.vue"], PROFILE)), "")

    def test_visual_no_run_blocks(self) -> None:
        self.assertIn("Visual check not run", self.reason(self.reviewed(["fe/a.vue"])))

    def test_visual_clean_run_passes(self) -> None:
        root = self.reviewed(["fe/a.vue"])
        write_run(root, time.time() + 60)
        self.assertEqual(self.reason(root), "")

    def test_visual_unwaived_fault_blocks(self) -> None:
        root = self.reviewed(["fe/a.vue"])
        write_run(root, time.time() + 60, ("abc123",))
        self.assertIn("abc123", self.reason(root))

    def test_visual_and_reviewer_one_message(self) -> None:
        root = project(self.tmp, ["fe/a.vue"], VISUAL_PROFILE)
        transcript(self.main, [finish_cmd(1), *ran("qa:review", 2, "c1")])
        reason = self.reason(root)
        self.assertIn("ui-ux-pro-max", reason)
        self.assertIn("Visual check not run", reason)

    def test_visual_unmatched_path_passes(self) -> None:
        root = project(self.tmp, ["be/x.py"], VISUAL_PROFILE)
        transcript(self.main, [finish_cmd(1)])
        self.assertEqual(self.reason(root), "")

    def test_deleted_changed_file_ignored(self) -> None:
        root = self.reviewed([])
        write(root / "fe" / "gone.vue", "x\n")
        git(root, "add", "fe/gone.vue")
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "add")
        (root / "fe" / "gone.vue").unlink()
        self.assertEqual(self.reason(root), "")

    def test_visual_edit_inside_untracked_dir_counts(self) -> None:
        root = self.reviewed([])
        new = root / "fe" / "new" / "A.vue"
        write(new, "x\n")
        write_run(root, time.time() + 60)
        os.utime(new, (time.time() + 120, time.time() + 120))
        self.assertIn("Visual check not run", self.reason(root))

    def test_visual_ignored_file_in_untracked_dir_does_not_count(self) -> None:
        root = self.reviewed([])
        write(root / "fe" / ".gitignore", "cache/\n")
        write(root / "fe" / "A.vue", "x\n")
        write(root / "fe" / "cache" / "dep.js", "x\n")
        write_run(root, time.time() + 60)
        os.utime(root / "fe" / "cache" / "dep.js", (time.time() + 120, time.time() + 120))
        self.assertEqual(self.reason(root), "")

    def test_visual_stop_hook_active_passes(self) -> None:
        self.assertEqual(self.reason(self.reviewed(["fe/a.vue"]), active=True), "")


class PureFunctionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gate = load_module()

    def test_reviewer_entries_inline_shapes(self) -> None:
        text = "## Finish\n\n- reviewers: `frontend/js/**`, `frontend/css/**` — `ui-ux-pro-max` (UI note, a11y)\n\n## X\n"
        self.assertEqual(self.gate.reviewer_entries(text), [(["frontend/js/**", "frontend/css/**"], "ui-ux-pro-max")])
        text = "## Finish\n\n- reviewers: `fe/` — `a:b`; docs/ - doc-review\n\n## X\n"
        self.assertEqual(self.gate.reviewer_entries(text), [(["fe/"], "a:b"), (["docs/"], "doc-review")])

    def test_reviewer_entries_sub_bullets(self) -> None:
        text = "## Finish\n\n- reviewers:\n  - `fe/` — `ui`\n  - `docs/` -- `doc`\n- commit-format: x\n"
        self.assertEqual(self.gate.reviewer_entries(text), [(["fe/"], "ui"), (["docs/"], "doc")])

    def test_reviewer_entries_empty(self) -> None:
        self.assertEqual(self.gate.reviewer_entries("## Finish\n\n- reviewers:\n- commit-format:\n"), [])
        self.assertEqual(self.gate.reviewer_entries("# no finish section\n"), [])

    def test_same_skill(self) -> None:
        self.assertTrue(self.gate.same_skill("a", "p:a"))
        self.assertTrue(self.gate.same_skill("p:a", "a"))
        self.assertTrue(self.gate.same_skill("p:a", "p:a"))
        self.assertFalse(self.gate.same_skill("a", "b"))
        self.assertFalse(self.gate.same_skill("p:a", "p:b"))

    def test_required_reviewers_path_rules(self) -> None:
        text = "## Finish\n\n- reviewers: `fe` — `ui`; `docs/**/*.md` — `doc`\n"
        self.assertEqual(self.gate.required_reviewers(text, ["fe/a.vue"]), ["ui"])
        self.assertEqual(self.gate.required_reviewers(text, ["fe2/a.vue"]), [])
        self.assertEqual(self.gate.required_reviewers(text, ["docs/x/y.md", "fe/b"]), ["ui", "doc"])


if __name__ == "__main__":
    unittest.main()
