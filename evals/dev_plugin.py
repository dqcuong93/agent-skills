"""Copy this checkout's plugins/qa to <out-dir>/qadev, renamed to the plugin `qadev`.

Usage: python3 evals/dev_plugin.py <out-dir> [--src <plugin-dir>]    (prints the copy's path)

--src copies another qa plugin directory (an older checkout) instead of this one.

When the installed qa@dqcuong93 is enabled by managed settings, `--settings` cannot unload it,
and with two plugins named `qa` the installed one wins. A copy under another name loads next to
it without a clash: run `/qadev:review`, `/qadev:finish`. Skill text that names `/qa:<skill>` or
`qa:<skill>` is rewritten to `qadev:<skill>`, so the copy calls its own skills.
"""
import json
import re
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "plugins" / "qa"
NAME = "qadev"


def main() -> None:
    src = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 and sys.argv[2] == "--src" else SRC
    out = Path(sys.argv[1]).resolve() / NAME
    if out == src or src in out.parents:
        sys.exit("out-dir must be outside plugins/qa")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("__pycache__"))
    manifest = out / ".claude-plugin" / "plugin.json"
    data = json.loads(manifest.read_text())
    data["name"] = NAME
    manifest.write_text(json.dumps(data, indent=2) + "\n")
    for md in out.rglob("*.md"):
        md.write_text(re.sub(r"\bqa:(?=[a-z])", f"{NAME}:", md.read_text()))
    print(out)


if __name__ == "__main__":
    main()
