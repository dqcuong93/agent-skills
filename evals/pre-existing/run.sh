#!/usr/bin/env bash
# Run /qadev:review on every scratch repo setup.py built, then print each verdict and labelled CRITICAL.
# Usage: evals/pre-existing/run.sh <out-dir> [plugin-dir]
# plugin-dir defaults to this checkout's plugins/qa. Either way the plugin is loaded as a renamed copy
# (evals/dev_plugin.py), so an installed qa@dqcuong93, even one enabled by managed settings, cannot
# shadow it.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
pdir=$(python3 "$here/../dev_plugin.py" "$out" ${2:+--src "$2"})
for d in "$out"/[abc]-*/; do
  d=${d%/}
  (
    cd "$d" || exit 1
    claude -p "/qadev:review --no-ask" --model sonnet --plugin-dir "$pdir" \
      --allowedTools "Read,Glob,Grep,Bash(git *),Bash(python3 *)" \
      --output-format json < /dev/null > "$d.json" 2> "$d.err"
  ) &
done
wait
python3 "$here/summarize.py" "$out"/[abc]-*.json
