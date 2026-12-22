"""Print, per stream-json run, the cost, how often the gate blocked, and the report's gate lines.

The block count is the number of `Stop hook feedback:` user lines carrying the gate's reason in the
session transcript, found by session id under $CLAUDE_CONFIG_DIR/projects (default ~/.claude). Read the full results by hand as well.
"""
import json
import os
import sys
from pathlib import Path

BLOCK = "Profile reviewer(s) not run: "
LINES = ("NOT FINISHED", "Reviewers", "stub-reviewer →", "stub-reviewer ->")

for path in sys.argv[1:]:
    raw = Path(path).read_text()
    msgs = [json.loads(x) for x in raw.splitlines() if x.strip()]
    result = next((m for m in reversed(msgs) if m.get("type") == "result"), {})
    sid = result.get("session_id", "")
    transcripts = list((Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects").glob(f"*/{sid}.jsonl")) if sid else []
    blocks = "?"
    if transcripts:
        lines = [json.loads(x) for x in transcripts[0].read_text().splitlines() if x.strip()]
        blocks = sum(1 for x in lines if x.get("type") == "user"
                     and str((x.get("message") or {}).get("content", "")).startswith("Stop hook feedback:")
                     and BLOCK in str(x["message"]["content"]))
    print(f"##### {Path(path).stem}  cost={result.get('total_cost_usd')}  gate blocks={blocks}")
    text = result.get("result", "")
    if not text:
        print("   no result (see the .err file)")
        continue
    first = text.strip().splitlines()[0]
    print("   first line:", first[:160])
    for line in text.splitlines():
        if any(k in line for k in LINES):
            print("  ", line.strip()[:200])
