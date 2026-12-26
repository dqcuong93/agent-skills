#!/usr/bin/env python3
"""Fault ids of the visual check: a waiver written by 0.8.2 still counts, also after every class is renamed.

    ids.py old <qa-visual dir>      write waivers.md the way 0.8.2 did, for each fault of the latest run
    ids.py rename <page.html>       rename every class of the page, in the markup and in its <style>
    ids.py check <qa-visual dir>    the latest run: each fault has its own id and a waiver
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins" / "qa" / "scripts"))
import visual_rules  # noqa: E402

mode, target = sys.argv[1], Path(sys.argv[2])
if mode == "rename":
    html = target.read_text()
    for name in {c for attr in re.findall(r'class="([^"]*)"', html) for c in attr.split()}:
        html = re.sub(rf"(?<=\.){re.escape(name)}(?![\w-])", f"re-{name}", html)
    target.write_text(re.sub(r'class="([^"]*)"',
                             lambda m: 'class="' + " ".join(f"re-{c}" for c in m[1].split()) + '"', html))
    sys.exit()
faults = [f for res in visual_rules.load_runs(target)[-1]["results"] for f in res["faults"]]
if mode == "old":
    for f in faults:
        visual_rules.add_waiver(target, f["legacy_id"], "pre-existing")
    sys.exit()
waived = visual_rules.parse_waivers((target / "waivers.md").read_text())
missing = [f["selector"] for f in faults if f["id"] not in waived]
if not faults or missing or len({f["id"] for f in faults}) != len(faults):
    sys.exit(f"eval ids: {len(faults)} faults, {len({f['id'] for f in faults})} ids, not waived: {missing}")
print(f"eval ids: pass ({len(faults)} faults)")
