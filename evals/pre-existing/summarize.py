"""Print, per run JSON, the qa plugin version loaded, the cost, the verdict lines and labelled CRITICAL lines.

Read the full results by hand too: this filter only shows what to compare with README.md.
"""
import json
import re
import sys
from pathlib import Path

VERDICT = re.compile(r"\b(PASS WITH WARNINGS|PASS|FAIL|NOT REVIEWED)\b|Pre-existing CRITICAL")
CRITICAL = re.compile(r"CRITICAL\W*\[(new|pre-existing)\]")

for path in sys.argv[1:]:
    msgs = json.loads(Path(path).read_text())
    msgs = msgs if isinstance(msgs, list) else [msgs]
    init = next((m for m in msgs if m.get("type") == "system" and m.get("subtype") == "init"), {})
    result = next((m for m in reversed(msgs) if m.get("type") == "result"), {})
    qa = [p.get("version") for p in init.get("plugins", []) if p.get("name") == "qa"]
    print(f"##### {Path(path).stem}  qa={qa}  cost={result.get('total_cost_usd')}")
    text = result.get("result", "")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "Verdict" in line:
            for nxt in lines[i : i + 4]:
                if VERDICT.search(nxt):
                    print("  ", nxt.strip()[:160])
            break
    for line in lines:
        if CRITICAL.search(line):
            print("  ", line.strip()[:200])
    if not text:
        print("   no result (see the .err file)")
