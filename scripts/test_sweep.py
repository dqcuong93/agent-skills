#!/usr/bin/env python3
"""Tests for plugins/qa/scripts/sweep.py, run against throwaway git repos."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "qa" / "scripts" / "sweep.py"

ADMIN = '''SIDEBAR = [
    {"label": "Old Reports", "view": old_report_view},
    {"label": "Users", "view": user_view},
]


def old_report_view(request):
    return render(request, "reports.html")


def user_view(request):
    return render(request, "users.html")
'''


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def commit(root: Path, msg: str) -> None:
    git(root, "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", msg)


def run(root: Path, *args: str) -> list[str]:
    out = subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args],
                         check=True, capture_output=True, text=True)
    return out.stdout.splitlines()


class SweepTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "proj"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        write(self.root / "app" / "admin.py", ADMIN)
        write(self.root / "docs" / "admin.md", 'The sidebar has "Old Reports" and "Users" groups.\n'
                                                "Reports are served by old_report_view.\n")
        write(self.root / "CHANGELOG.md", "- Added Old Reports\n")
        write(self.root / "app" / "urls.py", "# old_report_view is mounted at /reports/\nurls = []\n")
        commit(self.root, "base")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def rename(self) -> None:
        text = ADMIN.replace("Old Reports", "Reports").replace("old_report_view", "report_view")
        write(self.root / "app" / "admin.py", text)

    def test_uncommitted_rename_reports_docs_and_comments(self) -> None:
        self.rename()
        out = run(self.root)
        self.assertIn('SWEEP "Old Reports" docs/admin.md:1 (docs)', out)
        self.assertIn("SWEEP old_report_view docs/admin.md:2 (docs)", out)
        self.assertIn("SWEEP old_report_view app/urls.py:1 (comment)", out)

    def test_history_files_are_skipped(self) -> None:
        self.rename()
        self.assertFalse([line for line in run(self.root) if "CHANGELOG" in line])

    def test_names_still_in_code_are_not_reported(self) -> None:
        self.rename()
        out = run(self.root)
        # `request`, `render`, `label`, "Users" were on removed lines but are still in code.
        self.assertFalse([line for line in out if line.split()[1] in ("request", "render", "label", '"Users"')])

    def test_committed_branch_range(self) -> None:
        git(self.root, "switch", "-qc", "feature/x")
        self.rename()
        commit(self.root, "rename")
        out = run(self.root, "main...HEAD")
        self.assertIn('SWEEP "Old Reports" docs/admin.md:1 (docs)', out)
        self.assertEqual(run(self.root), ["SWEEP none (0 removed names checked)"])

    def test_untracked_code_keeps_a_name_alive(self) -> None:
        self.rename()
        write(self.root / "app" / "legacy.py", "from app.admin import old_report_view\n")
        out = run(self.root)
        self.assertFalse([line for line in out if "old_report_view" in line])

    def test_docs_fixed_means_none(self) -> None:
        self.rename()
        write(self.root / "docs" / "admin.md", 'The sidebar has "Reports" and "Users" groups.\n')
        write(self.root / "app" / "urls.py", "urls = []\n")
        out = run(self.root)
        self.assertEqual(len(out), 1)
        self.assertRegex(out[0], r"^SWEEP none \(\d+ removed names checked\)$")

    def test_removed_doc_and_comment_lines_give_no_candidates(self) -> None:
        write(self.root / "docs" / "admin.md", "Reports are served elsewhere.\n")
        write(self.root / "app" / "urls.py", "urls = []\n")
        self.assertEqual(run(self.root), ["SWEEP none (0 removed names checked)"])

    def test_name_of_an_existing_file_is_alive(self) -> None:
        self.rename()
        write(self.root / "app" / "old_report_view.py", "x = 1\n")
        self.assertFalse([line for line in run(self.root) if "old_report_view" in line])

    def test_plain_words_and_sql_comment_lines_are_not_candidates(self) -> None:
        write(self.root / "app" / "msg.py", 'MSG = "you"\nWORDS = "full"\n')
        write(self.root / "db.sql", "-- report_total is rebuilt nightly\nselect 1;\n")
        write(self.root / "docs" / "notes.md", "you full report_total\n")
        commit(self.root, "more")
        write(self.root / "app" / "msg.py", "")
        write(self.root / "db.sql", "select 1;\n")
        self.assertEqual(run(self.root), ["SWEEP none (0 removed names checked)"])


if __name__ == "__main__":
    unittest.main()
