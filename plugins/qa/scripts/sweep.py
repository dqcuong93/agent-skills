#!/usr/bin/env python3
"""Rename sweep for /qa:review (step 9): names and labels the diff removed that docs still mention.

Usage: sweep.py [--root DIR] [GIT_DIFF_ARGS...]

GIT_DIFF_ARGS select the change as `git diff` would: nothing = uncommitted changes (`git diff HEAD`),
`--cached` = staged, `main...HEAD` = a branch, `<commit>^!` = one commit, `A..B` = a range.

From the removed lines of code files (comment lines skipped) it takes identifiers of 4 or more
characters that look like code names (snake_case, camelCase, or with a digit) and string literals of
3 or more characters that look like a label, route, or name (a space, a capital first letter, or one
of `_ / . - : @`). A candidate is gone when no code line in the working tree (tracked and untracked,
not ignored) still contains it as a whole word and no file or directory there is named after it. For each gone candidate it prints every line that
still names it: in a docs file, or in a code comment (shebang lines excluded).

Output, one record per line:
  SWEEP <candidate> <path>:<line> (docs|comment)
  SWEEP none (<n> removed names checked)
The script never edits anything. It reads the working tree, so for an old commit the hits describe
the current files, not the files at that commit.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DOC_EXTS = {".md", ".mdx", ".rst", ".txt", ".adoc"}
HISTORY = re.compile(r"^(changelog|changes|history|news|releases?)\b", re.I)
COMMENT = ("#", "//", "/*", "*", "<!--", "{#", "{{!--", "--", ";", '"""', "'''")
STRING = re.compile(r"\"((?:[^\"\\\n]|\\.){3,}?)\"|'((?:[^'\\\n]|\\.){3,}?)'")
IDENT = re.compile(r"[^\W\d]\w{3,}")
# Only names that look like code: snake_case, camelCase/PascalCase with two humps, or with a digit.
# Plain words (`bash`, `scripts`) on removed docstring or echo lines would flood the output.
CODE_NAME = re.compile(r"_|[a-z][A-Z]|\d")
LABEL = re.compile(r"\s|^[^\W\d_]*[A-Z]|[_/.\-:@]")
MAX_CANDIDATES = 2000
MAX_HITS_PER_NAME = 20


def is_doc(path: str) -> bool:
    p = Path(path)
    return p.suffix.lower() in DOC_EXTS or "docs" in p.parts[:-1]


def is_history(path: str) -> bool:
    return bool(HISTORY.match(Path(path).name))


def is_comment(text: str) -> bool:
    return text.lstrip().startswith(COMMENT)


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if out.returncode not in (0, 1):  # git grep exits 1 when nothing matched
        sys.stderr.write(out.stderr.decode("utf-8", "replace"))
        raise SystemExit(2)
    return out.stdout.decode("utf-8", "replace")


def removed_lines(diff: str) -> list[tuple[str, str]]:
    """(path, text) for each `-` line of a unified diff."""
    lines: list[tuple[str, str]] = []
    path, header = "", False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            path, header = "", True
        elif header and line.startswith("--- "):
            path = line[4:].strip()
            path = path[2:] if path.startswith("a/") else ""
        elif line.startswith("@@"):
            header = False
        elif not header and line.startswith("-") and path:
            lines.append((path, line[1:]))
    return lines


def candidates(removed: list[tuple[str, str]]) -> list[str]:
    found: dict[str, None] = {}
    for path, text in removed:
        if is_doc(path) or is_history(path) or is_comment(text):
            continue
        for m in STRING.finditer(text):
            lit = (m.group(1) or m.group(2)).strip()
            if (len(lit) >= 3 and re.search(r"[^\W\d_]", lit) and LABEL.search(lit)
                    and "{" not in lit and "%" not in lit):
                found.setdefault(lit)
        for m in IDENT.finditer(STRING.sub(" ", text)):
            if CODE_NAME.search(m.group(0)):
                found.setdefault(m.group(0))
    return list(found)[:MAX_CANDIDATES]


def word_re(name: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)")


def sweep(root: Path, diff_args: list[str]) -> list[str]:
    diff = git(root, "diff", "--no-color", "--no-ext-diff", "--unified=0", *(diff_args or ["HEAD"]))
    names = candidates(removed_lines(diff))
    if not names:
        return ["SWEEP none (0 removed names checked)"]
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as fh:
        fh.write("\n".join(names) + "\n")
        patterns = fh.name
    try:
        grep = git(root, "grep", "-n", "-I", "-F", "--untracked", "--no-color", "-f", patterns)
    finally:
        Path(patterns).unlink()
    regexes = {n: word_re(n) for n in names}
    in_code: set[str] = set()
    for f in git(root, "ls-files", "--cached", "--others", "--exclude-standard").splitlines():
        for part in Path(f).parts:
            in_code.add(part)
            in_code.add(Path(part).stem)
    hits: dict[str, list[str]] = {}
    for line in grep.splitlines():
        parts = line.split(":", 2)
        if len(parts) < 3 or not parts[1].isdigit():
            continue
        path, num, text = parts
        if is_history(path):
            continue
        if text.startswith("#!"):
            continue
        kind = "docs" if is_doc(path) else "comment" if is_comment(text) else "code"
        for name, rx in regexes.items():
            if name in text and rx.search(text):
                if kind == "code":
                    in_code.add(name)
                else:
                    hits.setdefault(name, []).append(f"{path}:{num} ({kind})")
    out: list[str] = []
    for name in names:
        if name in in_code or name not in hits:
            continue
        shown = name if " " not in name else f'"{name}"'
        out += [f"SWEEP {shown} {h}" for h in hits[name][:MAX_HITS_PER_NAME]]
    return out or [f"SWEEP none ({len(names)} removed names checked)"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=".", help="project root (default: current directory)")
    args, diff_args = ap.parse_known_args()
    print("\n".join(sweep(Path(args.root).resolve(), diff_args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
