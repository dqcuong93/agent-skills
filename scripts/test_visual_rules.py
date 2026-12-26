#!/usr/bin/env python3
"""Tests for plugins/qa/scripts/visual_rules.py: profile parsing, fault ids, waivers, block decision."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "qa" / "scripts" / "visual_rules.py"

VISUAL = """# Project profile

## Finish

- reviewers:

## Visual

- paths: `fe/src/**`              # changed files that make the visual check required
- base-url: http://localhost:8080  # running dev server
- themes:
  - light: cookie theme=light
  - dark: cookie theme=dark
- pages:
  - / — landing
  - /pricing/ — pricing (shared chrome: any nav/footer change)
  - /account/ (auth) — needs login
- page-hints:
  - fe/src/components/Footer/** — every page
- auth-command: `make visual-session`

## Severity overrides
"""


def load_module():
    spec = importlib.util.spec_from_file_location("visual_rules", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look the module up while building the class
    spec.loader.exec_module(mod)
    return mod


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def result(url: str = "/", width: int = 375, theme: str = "light", status: str = "ok",
           faults: tuple[str, ...] = ()) -> dict:
    return {"url": url, "width": width, "theme": theme, "status": status, "detail": "",
            "faults": [{"id": f, "check": "contrast", "selector": "p", "box": {}, "text": "",
                        "value": 2.0, "threshold": 4.5} for f in faults]}


class VisualRulesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.m = load_module()
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.runs = self.tmp / "qa-visual"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_dir(self, name: str, finished: float, results: list[dict]) -> None:
        d = self.runs / f"run-{name}"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps(
            {"root": "/x", "started": finished - 1, "finished": finished, "results": results, "unverified": 0}))

    def waive(self, text: str) -> None:
        self.runs.mkdir(parents=True, exist_ok=True)
        (self.runs / "waivers.md").write_text(text)

    # profile

    def test_parse_visual_absent(self) -> None:
        self.assertIsNone(self.m.parse_visual("## Finish\n- reviewers:\n"))

    def test_parse_visual_full(self) -> None:
        cfg = self.m.parse_visual(VISUAL)
        self.assertEqual(cfg.paths, ["fe/src/**"])
        self.assertEqual(cfg.base_url, "http://localhost:8080")
        self.assertEqual(cfg.themes, {"light": "cookie theme=light", "dark": "cookie theme=dark"})
        self.assertEqual(cfg.pages[2], "/account/ (auth) — needs login")
        self.assertEqual(cfg.page_hints, ["fe/src/components/Footer/** — every page"])
        self.assertEqual(cfg.auth_command, "make visual-session")

    def test_parse_visual_default_theme(self) -> None:
        cfg = self.m.parse_visual("## Visual\n\n- paths: fe/\n- base-url: http://localhost:5000\n")
        self.assertEqual(cfg.themes, {"light": "media light"})
        self.assertIsNone(cfg.auth_command)

    # pure helpers

    def test_fault_id_stable(self) -> None:
        a = self.m.fault_id("contrast", "/", 375, "light", "main > p")
        self.assertEqual(a, self.m.fault_id("contrast", "/", 375, "light", "main > p"))
        self.assertRegex(a, r"^[0-9a-f]{10}$")
        self.assertNotEqual(a, self.m.fault_id("contrast", "/", 375, "dark", "main > p"))

    def test_parse_waivers(self) -> None:
        text = "- `a1b2c3d4e5` — pre-existing: footer\n`/account/` — auth server down\nnoise\n"
        self.assertEqual(self.m.parse_waivers(text),
                         {"a1b2c3d4e5": "pre-existing: footer", "/account/": "auth server down"})

    def test_parse_waivers_drops_an_id_that_was_carried_over(self) -> None:
        text = "`old` — footer\n`new` — footer [was `old`]\n"
        self.assertEqual(self.m.parse_waivers(text), {"new": "footer"})

    def test_runs_root_in_worktree(self) -> None:
        main = self.tmp / "main"
        main.mkdir()
        git(main, "init", "-q", "-b", "main")
        (main / "a").write_text("x")
        git(main, "add", "a")
        git(main, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
        git(main, "worktree", "add", "-q", str(self.tmp / "wt"), "-b", "side")
        root = self.m.runs_root(main)
        self.assertTrue(root.is_absolute())
        self.assertEqual(root, self.m.runs_root(self.tmp / "wt"))
        self.assertEqual(root.name, "qa-visual")

    def test_runs_root_outside_git(self) -> None:
        self.assertIsNone(self.m.runs_root(self.tmp))

    # block decision

    def test_nothing_changed_passes(self) -> None:
        self.assertIsNone(self.m.block_reason(self.runs, None))

    def test_no_run_after_change_blocks(self) -> None:
        self.run_dir("1", 100, [result()])
        self.assertIn("not run after the last frontend change", self.m.block_reason(self.runs, 200))

    def test_missing_runs_dir_blocks(self) -> None:
        self.assertIn("not run after the last frontend change", self.m.block_reason(None, 200))

    def test_unwaived_fault_blocks(self) -> None:
        self.run_dir("1", 300, [result(faults=("abc",))])
        self.assertIn("abc", self.m.block_reason(self.runs, 200))

    def test_waived_fault_passes(self) -> None:
        self.run_dir("1", 300, [result(faults=("abc",))])
        self.waive("`abc` — pre-existing: footer contrast\n")
        self.assertIsNone(self.m.block_reason(self.runs, 200))

    def test_rerun_same_page_clears(self) -> None:
        self.run_dir("1", 300, [result(faults=("abc",))])
        self.run_dir("2", 400, [result()])
        self.assertIsNone(self.m.block_reason(self.runs, 200))

    def test_rerun_of_other_page_does_not_clear(self) -> None:
        self.run_dir("1", 300, [result(url="/pricing/", faults=("abc",))])
        self.run_dir("2", 400, [result(url="/")])
        self.assertIn("abc", self.m.block_reason(self.runs, 200))

    def test_errored_page_blocks_unless_waived_by_url(self) -> None:
        self.run_dir("1", 300, [result(url="/x/", status="error")])
        self.assertIn("/x/", self.m.block_reason(self.runs, 200))
        self.waive("`/x/` — staging data missing, checked by hand\n")
        self.assertIsNone(self.m.block_reason(self.runs, 200))

    def test_auth_not_run_blocks(self) -> None:
        self.run_dir("1", 300, [result(url="/account/", status="not run (auth)")])
        self.assertIn("/account/", self.m.block_reason(self.runs, 200))

    def test_corrupt_manifest_skipped(self) -> None:
        self.run_dir("1", 300, [result()])
        bad = self.runs / "run-2"
        bad.mkdir()
        (bad / "manifest.json").write_text('{"finished":')
        self.assertEqual(len(self.m.load_runs(self.runs)), 1)
        self.assertIsNone(self.m.block_reason(self.runs, 200))

    def test_runs_before_change_ignored(self) -> None:
        self.run_dir("1", 100, [result(faults=("abc",))])
        self.run_dir("2", 300, [result()])
        self.assertIsNone(self.m.block_reason(self.runs, 200))


    # waivers written by the runner (the Write tool cannot write under .git/)

    def test_add_waiver_appends_and_blocks_no_more(self) -> None:
        self.run_dir("1", 300, [result(faults=("abc", "def"))])
        self.m.add_waiver(self.runs, "abc", "pre-existing: footer contrast")
        self.m.add_waiver(self.runs, "def", "pre-existing: icon button")
        self.assertEqual(self.m.parse_waivers((self.runs / "waivers.md").read_text()),
                         {"abc": "pre-existing: footer contrast", "def": "pre-existing: icon button"})
        self.assertIsNone(self.m.block_reason(self.runs, 200))

    def test_add_waiver_needs_a_reason(self) -> None:
        with self.assertRaises(ValueError):
            self.m.add_waiver(self.runs, "abc", "  ")

    def test_cli_waive_without_playwright(self) -> None:
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        cli = SCRIPT.parent / "visual_check.py"
        proc = subprocess.run([sys.executable, "-I", str(cli), "--waive", "abc", "pre-existing: nav"],
                              cwd=repo, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        runs = self.m.runs_root(repo)
        self.assertEqual(self.m.parse_waivers((runs / "waivers.md").read_text()), {"abc": "pre-existing: nav"})

    def test_cli_waive_repeated_keeps_every_waiver(self) -> None:
        repo = self.tmp / "repo-many"
        repo.mkdir()
        git(repo, "init", "-q")
        cli = SCRIPT.parent / "visual_check.py"
        proc = subprocess.run([sys.executable, "-I", str(cli), "/x/", "--waive", "abc", "one", "--waive", "def", "two"],
                              cwd=repo, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        runs = self.m.runs_root(repo)
        self.assertEqual(self.m.parse_waivers((runs / "waivers.md").read_text()), {"abc": "one", "def": "two"})

    # review fixes

    def test_fault_on_page_not_rechecked_after_edit_blocks(self) -> None:
        self.run_dir("1", 100, [result(url="/x/", faults=("abc",))])
        self.run_dir("2", 300, [result(url="/y/")])
        self.assertIn("abc", self.m.block_reason(self.runs, 200))

    def test_edit_while_the_run_was_going_blocks(self) -> None:
        self.run_dir("1", 300, [result()])  # started at 299
        self.assertIn("not run", self.m.block_reason(self.runs, 299.5))

    def test_runs_before_finish_invocation_ignored(self) -> None:
        self.run_dir("1", 100, [result(url="/x/", faults=("old",))])
        self.run_dir("2", 300, [result(url="/y/")])
        self.assertIsNone(self.m.block_reason(self.runs, 200, since=150))

    def test_run_from_other_worktree_ignored(self) -> None:
        d = self.runs / "run-1"
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({"root": "/elsewhere", "started": 299, "finished": 300,
                                                    "results": [result()], "unverified": 0}))
        self.assertIn("not run", self.m.block_reason(self.runs, 200, root=Path("/here")))
        self.assertIsNone(self.m.block_reason(self.runs, 200, root=Path("/elsewhere")))

    def test_iso_seconds(self) -> None:
        self.assertEqual(self.m.iso_seconds("1970-01-01T00:01:00.000Z"), 60.0)
        self.assertIsNone(self.m.iso_seconds("nope"))


def load_runner():
    spec = importlib.util.spec_from_file_location("visual_check", SCRIPT.parent / "visual_check.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class RunnerPureTests(unittest.TestCase):
    def test_cookie_jar_site_wide(self) -> None:
        jar = load_runner().cookie_jar("http://localhost:8080/a/b/?q=1", [("theme", "dark")],
                                       [{"name": "sid", "value": "1"}, {"name": "x", "value": "2", "domain": "localhost"}])
        for c in jar:
            self.assertEqual(c["path"], "/", c)
            self.assertEqual(c["domain"], "localhost", c)
            self.assertNotIn("url", c)

    def test_cookie_jar_keeps_given_path(self) -> None:
        jar = load_runner().cookie_jar("http://h/", [], [{"name": "a", "value": "1", "domain": "h", "path": "/api"}])
        self.assertEqual(jar[0]["path"], "/api")

    def test_cookie_jar_file_url_has_none(self) -> None:
        self.assertEqual(load_runner().cookie_jar("file:///x/page.html", [("theme", "dark")], []), [])

    def repo(self, tmp: Path, branch: str = "main") -> Path:
        root = tmp / "repo"
        root.mkdir()
        git(root, "init", "-q", "-b", branch)
        (root / "a.txt").write_text("x\n")
        git(root, "add", "a.txt")
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
        return root

    def test_baseline_allowed_on_clean_default_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(load_runner().baseline_blocker(self.repo(Path(tmp)), ["fe/"]))

    def test_baseline_refused_with_uncommitted_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.repo(Path(tmp))
            (root / "a.txt").write_text("changed\n")
            self.assertIn("uncommitted", load_runner().baseline_blocker(root, ["fe/"]))

    def test_baseline_refused_with_untracked_file_under_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.repo(Path(tmp))
            (root / "notes.md").write_text("x\n")
            self.assertIsNone(load_runner().baseline_blocker(root, ["fe/"]))
            (root / "fe").mkdir()
            (root / "fe" / "New.vue").write_text("x\n")
            self.assertIn("fe/New.vue", load_runner().baseline_blocker(root, ["fe/"]))

    def test_baseline_refused_on_feature_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.repo(Path(tmp))
            git(root, "checkout", "-q", "-b", "feature/x")
            self.assertIn("main", load_runner().baseline_blocker(root, ["fe/"]))

    def test_baseline_waivers_cover_every_fault(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "qa-visual"
            results = [result(url="/", faults=("a1", "a2")), result(url="/x/", status="error"),
                       result(url="/y/", faults=("a1",))]
            n = load_runner().write_baseline(runs, results, "2026-12-22")
            self.assertEqual(n, 2)
            waived = load_module().parse_waivers((runs / "waivers.md").read_text())
            self.assertEqual(set(waived), {"a1", "a2"})
            self.assertTrue(all(r.startswith("baseline 2026-12-22: pre-existing") for r in waived.values()))

    def carried(self, waivers: str, faults: list[tuple[str, str]]) -> tuple[int, dict[str, str]]:
        """carry_waivers on one page whose faults are (id, legacy id); returns its count and the waivers after it."""
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            (runs / "waivers.md").write_text(waivers)
            res = result(faults=tuple(new for new, _ in faults))
            for f, (_, legacy) in zip(res["faults"], faults, strict=True):
                f["legacy_id"] = legacy
            n = load_runner().carry_waivers(runs, [res], load_module().parse_waivers(waivers))
            return n, load_module().parse_waivers((runs / "waivers.md").read_text())

    def test_old_waiver_is_carried_to_the_new_id_once(self) -> None:
        n, waived = self.carried("`old` — baseline 2026-12-22\n", [("new", "old"), ("other", "nope")])
        self.assertEqual((n, waived), (1, {"new": "baseline 2026-12-22"}))
        n, waived = self.carried("`old` — x\n`new` — x [was `old`]\n", [("moved", "old")])
        self.assertEqual((n, waived), (0, {"new": "x"}))  # a carried id does not cover a second fault

    def test_unchanged_id_is_not_carried(self) -> None:
        self.assertEqual(self.carried("`same` — x\n", [("same", "same")]), (0, {"same": "x"}))

    def test_crop_box_stays_inside_the_image(self) -> None:
        crop = load_runner().crop_box
        self.assertEqual(crop({"x": 16, "y": 500, "w": 100, "h": 20}, 1440, 900), (0, 360, 400, 660))
        self.assertEqual(crop({"x": 1400, "y": 890, "w": 30, "h": 10}, 1440, 900), (1040, 600, 1440, 900))
        self.assertEqual(crop({"x": 10, "y": 10, "w": 10, "h": 10}, 375, 200), (0, 0, 375, 200))

    def test_crop_box_outside_the_image_is_skipped(self) -> None:
        crop = load_runner().crop_box
        self.assertIsNone(crop({"x": 2900, "y": 10, "w": 100, "h": 20}, 1440, 900))
        self.assertIsNone(crop({"x": 10, "y": 5000, "w": 100, "h": 20}, 1440, 900))

    def test_needs_auth_matches_every_form_of_the_url(self) -> None:
        needs_auth = load_runner().needs_auth
        base, pages = "http://localhost:8080", ["/ — landing", "/account/ (auth) — needs login"]
        for url in ("/account/", "account/", "/account", "/account/?tab=x", "http://localhost:8080/account/"):
            self.assertTrue(needs_auth(base, pages, url), url)
        for url in ("/", "/accounts/", "http://other.example/account/"):
            self.assertFalse(needs_auth(base, pages, url), url)

    def test_page_key_tells_a_redirect_from_the_same_page(self) -> None:
        key = load_runner().page_key
        self.assertEqual(key("http://h/account"), key("http://h/account/?tab=x#top"))
        self.assertNotEqual(key("http://h/account/"), key("http://h/login/?next=/account/"))

    def test_summary_is_clean_only_when_every_page_rendered(self) -> None:
        summary = load_runner().summary
        self.assertEqual(summary(0, 0, 0), "visual: clean")
        self.assertEqual(summary(3, 1, 0), "visual: 3 fault(s), 1 already waived")
        self.assertEqual(summary(0, 0, 2), "visual: 2 page render(s) failed")

    def test_slug_differs_per_url(self) -> None:
        slug = load_runner().slug
        self.assertEqual(len({slug(u) for u in ("/p?tab=a", "/p?tab=b", "/a/b", "/a-b")}), 4)

    def test_theme_options_rejects_bad_lines(self) -> None:
        options = load_runner().theme_options
        self.assertEqual(options("media dark")[0], {"color_scheme": "dark"})
        self.assertEqual(options("cookie theme=dark")[1], [("theme", "dark")])
        for how in ("class dark", "media drak", "cookie theme", "localStorage"):
            with self.assertRaises(ValueError, msg=how):
                options(how)

    def test_bad_theme_exits_2_with_the_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.repo(Path(tmp))
            (root / ".claude").mkdir()
            (root / ".claude" / "project-profile.md").write_text(
                "## Visual\n\n- paths: `fe/`\n- base-url: file:///x/\n- themes:\n  - dark: class dark\n")
            proc = subprocess.run([sys.executable, "-I", str(SCRIPT.parent / "visual_check.py"), "/"],
                                  cwd=root, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("class dark", proc.stderr)

    def test_fault_line_marks_waived(self) -> None:
        res = result(faults=("a1",))
        line = load_runner().fault_line(res, res["faults"][0], {"a1": "baseline"})
        self.assertTrue(line.startswith("a1 contrast / 375 light p"), line)
        self.assertTrue(line.endswith("[waived: baseline]"), line)
        self.assertNotIn("waived", load_runner().fault_line(res, res["faults"][0], {}))

    def test_driver_that_does_not_start_exits_2_with_the_fix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = self.repo(Path(tmp))
            (root / ".claude").mkdir()
            (root / ".claude" / "project-profile.md").write_text("## Visual\n\n- paths: `fe/`\n- base-url: file:///x/\n")
            fake = Path(tmp) / "fake" / "playwright"
            fake.mkdir(parents=True)
            (fake / "__init__.py").write_text("")
            (fake / "sync_api.py").write_text(
                "class Error(Exception): pass\n"
                "class sync_playwright:\n"
                "    def start(self): raise Exception('Connection closed while reading from the driver')\n")
            proc = subprocess.run([sys.executable, str(SCRIPT.parent / "visual_check.py"), "/"], cwd=root,
                                  env={**os.environ, "PYTHONPATH": str(fake.parent)}, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("Connection closed", proc.stderr)
            self.assertIn("PLAYWRIGHT_NODEJS_PATH", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)

    def test_command_never_syncs_the_project(self) -> None:
        root = SCRIPT.parent.parent.parent.parent
        cmd = load_runner().COMMAND
        self.assertIn("uv run --no-project ", cmd)
        for rel in ("plugins/qa/skills/finish/SKILL.md", "docs/USAGE.md", "evals/visual-check/run.sh"):
            text = (root / rel).read_text()
            self.assertNotRegex(text, r"uv run --with playwright", rel)


if __name__ == "__main__":
    unittest.main()
