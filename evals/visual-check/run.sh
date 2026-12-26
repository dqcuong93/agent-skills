#!/usr/bin/env bash
# Run visual_check.py on the fixture pages in a scratch git repo and compare the reported checks with
# expected.json, then check that waivers survive the id change after 0.8.2 and a class rename (ids.py).
# Prints `eval: pass` or the differences, and `eval ids: pass` twice. Needs uv and Playwright's Chromium.
# Usage: evals/visual-check/run.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
script="$here/../../plugins/qa/scripts/visual_check.py"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -r "$here/fixture" "$work/site"
mkdir -p "$work/.claude"
cat > "$work/.claude/project-profile.md" <<PROFILE
# Project profile

## Visual

- paths: \`site/\`
- base-url: file://$work/site/
- themes:
  - light: media light
  - dark: media dark
PROFILE
git -C "$work" init -q
runs="$(git -C "$work" rev-parse --absolute-git-dir)/qa-visual"
check() {
  (cd "$work" && uv run --no-project --with playwright==1.66.0 --with pillow python3 "$script" "$@") > "$work/out.txt" || {
    cat "$work/out.txt"; exit 1; }
}
status=0
check page.html clean.html canvas.html
python3 "$here/compare.py" "$here/expected.json" "$runs" || status=1
python3 "$here/ids.py" old "$runs"
check page.html
python3 "$here/ids.py" check "$runs" || status=1
python3 "$here/ids.py" rename "$work/site/page.html"
check page.html
python3 "$here/ids.py" check "$runs" || status=1
exit $status
