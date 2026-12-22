#!/usr/bin/env bash
# Run visual_check.py on the fixture pages in a scratch git repo and compare the reported checks with
# expected.json. Prints `eval: pass` or the differences. Needs uv and Playwright's Chromium.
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
(cd "$work" && uv run --no-project --with playwright==1.66.0 --with pillow python3 "$script" page.html clean.html canvas.html) > "$work/out.txt" || {
  cat "$work/out.txt"; exit 1; }
python3 "$here/compare.py" "$here/expected.json" "$(git -C "$work" rev-parse --absolute-git-dir)/qa-visual"
