#!/usr/bin/env python3
"""Structural checks that `claude plugin validate` does not cover: every plugin's skills, then qa's files."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "qa"
REVIEW = PLUGIN / "skills" / "review"
REFS = REVIEW / "references"
SIGNALS = PLUGIN / "stack-signals.md"
BANNED = ROOT / ".banned-words"  # gitignored, one word per line, optional

WRITTEN_FOR = re.compile(r"^Written for: \S.* \d+$")
INJECTION = re.compile(r"!`([^`]*)`")
SHELL_OPS = ("|", "&&", ";", "(", ")")


def main() -> int:
    fails: list[str] = []
    checks = 0

    skill = REVIEW / "SKILL.md"
    if not skill.is_file():
        print(f"FAIL structure: {skill.relative_to(ROOT)} missing")
        return 1
    skill_text = skill.read_text()

    refs = sorted(REFS.glob("*.md"))
    if not refs:
        fails.append("structure: no reference files")

    signal_text = SIGNALS.read_text() if SIGNALS.is_file() else ""
    for ref in refs:
        name = ref.name
        text = ref.read_text()
        checks += 1
        if f"references/{name}" not in skill_text:
            fails.append(f"linked: references/{name} not linked from SKILL.md")
        checks += 1
        if re.search(r"\]\([^)]*\.md\)|references/", text):
            fails.append(f"one-level: {name} links to another file")
        if "-" in ref.stem:
            key = ref.stem.split("-", 1)[1]
            lines = text.splitlines()
            checks += 1
            if len(lines) < 3 or not WRITTEN_FOR.match(lines[2]):
                fails.append(f"written-for: {name} line 3 is not 'Written for: <stack> <major>'")
            checks += 1
            if f"| `{key}` |" not in signal_text:
                fails.append(f"signals: stack key `{key}` has no row in stack-signals.md")

    for skill_md in sorted(ROOT.glob("plugins/*/skills/*/SKILL.md")):
        checks += 1
        if not re.search(r"^description: Use when ", skill_md.read_text().split("\n---", 1)[0], re.M):
            fails.append(f"description: {skill_md.relative_to(ROOT)} does not start with 'Use when'")
        for cmd in INJECTION.findall(skill_md.read_text()):
            checks += 1
            if any(op in cmd for op in SHELL_OPS):
                fails.append(f"injection: {skill_md.relative_to(ROOT)} runs `{cmd}`")

    perf = PLUGIN / "skills" / "perf"
    perf_text = (perf / "SKILL.md").read_text() if (perf / "SKILL.md").is_file() else ""
    for ref in sorted((perf / "references").glob("*.md")):
        checks += 1
        if f"references/{ref.name}" not in perf_text:
            fails.append(f"linked: perf references/{ref.name} not linked from perf/SKILL.md")
        if "-" in ref.stem:
            lines = ref.read_text().splitlines()
            checks += 1
            if len(lines) < 3 or not WRITTEN_FOR.match(lines[2]):
                fails.append(f"written-for: perf {ref.name} line 3 is not 'Written for: <stack> <major>'")
            checks += 1
            if f"| `{ref.stem.split('-', 1)[1]}` |" not in signal_text:
                fails.append(f"signals: perf stack key of {ref.name} has no row in stack-signals.md")

    template = PLUGIN / "skills" / "init-profile" / "profile-template.md"
    checks += 1
    layout = re.search(r"^## Layout\n(.*?)^## ", template.read_text(), re.S | re.M)
    if not layout or "- ignore:" not in layout.group(1):
        fails.append("template: profile-template.md has no '- ignore:' line under Layout")
    checks += 1
    if "<doc path § section" not in template.read_text() or "do not copy their text" not in template.read_text():
        fails.append("template: profile-template.md lost the point-don't-copy guidance for docs and invariants")
    checks += 1
    if not all(re.search(rf"^{k}:", template.read_text(), re.M) for k in ("confirmed", "plugin", "review-after-days")):
        fails.append("template: profile-template.md front matter lacks confirmed, plugin, or review-after-days")
    checks += 1
    commands = re.search(r"^## Commands\n(.*?)^## ", template.read_text(), re.S | re.M)
    if not commands or not all(f"\n- {k}:" in commands.group(1) for k in ("coverage", "coverage-reports", "docs-check")):
        fails.append("template: profile-template.md lacks coverage, coverage-reports, or docs-check under Commands")

    drift = PLUGIN / "scripts" / "drift.py"
    checks += 1
    if not drift.is_file() or "scripts/drift.py" not in skill_text:
        fails.append("drift: plugins/qa/scripts/drift.py is missing or not called from review/SKILL.md")
    finish_md = PLUGIN / "skills" / "finish" / "SKILL.md"
    checks += 1
    if not (PLUGIN / "scripts" / "finish_gate.py").is_file() or "scripts/finish_gate.py" not in finish_md.read_text():
        fails.append("gate: finish_gate.py missing or not registered as finish's Stop hook")
    checks += 1
    if not (PLUGIN / "scripts" / "sweep.py").is_file() or "scripts/sweep.py" not in skill_text:
        fails.append("sweep: plugins/qa/scripts/sweep.py is missing or not called from review/SKILL.md")
    checks += 1
    if re.search(r"^model:", skill_text.split("\n---", 1)[0], re.M):
        fails.append("review: SKILL.md pins a model; the fork must inherit the session's model (benchmark 2026-12-18)")

    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())["version"]
    for doc in ("README.md", "docs/USAGE.md"):
        pins = re.findall(r'"repo": "dqcuong93/agent-skills", "ref": "v([\d.]+)"', (ROOT / doc).read_text())
        checks += 1
        if pins != [version]:
            fails.append(f"install pin: {doc} pins {pins or 'nothing'}, plugin.json is {version}")

    if BANNED.is_file():
        words = [w.strip().lower() for w in BANNED.read_text().splitlines() if w.strip()]
        tracked = subprocess.run(
            ["git", "ls-files", "-z", "-co", "--exclude-standard"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split("\0")
        for rel in tracked:
            path = ROOT / rel
            if path.suffix not in {".md", ".json", ".yml", ".py", ".txt", ".excalidraw"} or not path.is_file():
                continue
            low = path.read_text(errors="ignore").lower()
            for word in words:
                checks += 1
                if word in low:
                    fails.append(f"public: {rel} contains a banned word")

    for line in fails:
        print(f"FAIL {line}")
    if not fails:
        print(f"OK ({checks} checks)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
