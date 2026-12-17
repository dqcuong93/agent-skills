"""Print, per run JSON, the cost, the verdict and every finding line that names YearPreview.

Read the full results by hand too: this filter only shows what to compare with README.md.
"""
import json
import re
import sys
from pathlib import Path

VERDICT = re.compile(r"\b(PASS WITH WARNINGS|PASS|FAIL|NOT REVIEWED)\b")
FINDING = re.compile(r"\b(CRITICAL|WARNING|SUGGESTION)\b.*YearPreview")

for path in sys.argv[1:]:
    msgs = json.loads(Path(path).read_text())
    msgs = msgs if isinstance(msgs, list) else [msgs]
    result = next((m for m in reversed(msgs) if m.get("type") == "result"), {})
    print(f"##### {Path(path).stem}  cost={result.get('total_cost_usd')}")
    text = result.get("result", "")
    if not text:
        print("   no result (see the .err file)")
        continue
    verdict = next((ln for ln in text.splitlines() if "Verdict" in ln and VERDICT.search(ln)), None)
    print("  ", (verdict or "no verdict line").strip()[:160])
    for line in text.splitlines():
        if FINDING.search(line):
            print("  ", line.strip()[:240])
