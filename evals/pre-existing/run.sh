#!/usr/bin/env bash
# Run /qa:review on every scratch repo setup.py built, then print each verdict and labelled CRITICAL.
# Usage: evals/pre-existing/run.sh <out-dir> [plugin-dir]
# plugin-dir defaults to this checkout's plugins/qa. The installed qa@dqcuong93 is disabled for
# these runs only (--settings), so the two copies do not both load.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
pdir=${2:-$here/../../plugins/qa}
pdir=$(cd "$pdir" && pwd)
for d in "$out"/[abc]-*; do
  (
    cd "$d" || exit 1
    claude -p "/qa:review --no-ask" --model sonnet --plugin-dir "$pdir" \
      --settings '{"enabledPlugins":{"qa@dqcuong93":false}}' \
      --allowedTools "Read,Glob,Grep,Bash(git *),Bash(python3 *)" \
      --output-format json < /dev/null > "$d.json" 2> "$d.err"
  ) &
done
wait
python3 "$here/summarize.py" "$out"/[abc]-*.json
