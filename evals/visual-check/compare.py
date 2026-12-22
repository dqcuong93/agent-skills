#!/usr/bin/env python3
"""Compare the latest visual-check run with expected.json: checks per page and `<width> <theme>`.

Also fails when a contrast value differs from the known one (the only test of the formula in visual_checks.js),
or when a contrast fault's box is the full-width block instead of its text: the crop is centred on it.
"""

import json
import sys
from pathlib import Path

expected = json.loads(Path(sys.argv[1]).read_text())
runs = sorted(Path(sys.argv[2]).glob("run-*/manifest.json"))
if not runs:
    sys.exit("eval: no run found")
manifest = json.loads(runs[-1].read_text())
got: dict[str, dict[str, list[str]]] = {}
for res in manifest["results"]:
    key = f"{res['width']} {res['theme']}"
    if res["status"] != "ok":
        got.setdefault(res["url"], {})[key] = [f"status {res['status']}: {res['detail']}"]
        continue
    got.setdefault(res["url"], {})[key] = sorted(f["check"] for f in res["faults"])
CONTRAST = {"body > p.grey": 4.48, "body > div.scroller > p": 1.61}  # #777 and #ccc on white
diffs = []
for page, cases in expected.items():
    for key, checks in cases.items():
        actual = got.get(page, {}).get(key)
        if actual != sorted(checks):
            diffs.append(f"{page} [{key}]\n  expected {sorted(checks)}\n  got      {actual}")
for res in manifest["results"]:
    for f in res["faults"]:
        if f["check"] == "contrast" and f["value"] != CONTRAST.get(f["selector"], f["value"]):
            diffs.append(f"{res['url']} [{res['width']} {res['theme']}] {f['selector']}: contrast {f['value']}")
        if f["check"] == "contrast" and res["width"] == 1440 and f["box"]["w"] > 400:
            diffs.append(f"{res['url']} [{res['width']} {res['theme']}] {f['selector']}: box {f['box']['w']}px wide, not the text")
if diffs:
    print("\n".join(diffs))
    for res in manifest["results"]:
        for f in res["faults"]:
            print(f"  {res['url']} {res['width']} {res['theme']} {f['check']} {f['selector']} {f['value']}")
    sys.exit(1)
print("eval: pass")
