#!/usr/bin/env python3
"""How the plugin's scripts read `.claude/project-profile.md`: sections, `<paths> — <text>` entries, path matching.

Used by `drift.py`, `finish_gate.py`, `visual_rules.py` and `visual_check.py`. Stdlib only, Python 3.10+.
"""

from __future__ import annotations

import fnmatch
import re

SEPARATOR = re.compile(r"\s+(?:—|--|-)\s+")


def section(profile_text: str, name: str) -> str | None:
    """The body of `## <name>` up to the next `## ` heading or the end of the file; None when it is absent."""
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", profile_text, re.S | re.M)
    return m.group(1) if m else None


def matches(pattern: str, path: str) -> bool:
    """The profile path rule: a path with `*` is a glob, otherwise a file or a directory prefix."""
    pattern = pattern.removeprefix("./")
    if "*" in pattern:
        return fnmatch.fnmatchcase(path, pattern)
    if pattern in ("", "."):
        return True
    return path == pattern or path.startswith(pattern.rstrip("/") + "/")
