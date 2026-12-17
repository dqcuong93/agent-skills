#!/usr/bin/env bash
# Run /qadev:review on every scratch repo setup.py built, then print verdicts and the duplicate findings.
# Usage: evals/dry/run.sh <out-dir>
# The plugin under test is a renamed copy of this checkout's plugins/qa (evals/dev_plugin.py), so an
# installed qa@dqcuong93 cannot shadow it.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
pdir=$(python3 "$here/../dev_plugin.py" "$out")
for d in "$out"/[a-z]-*/; do
  d=${d%/}
  (
    cd "$d" || exit 1
    claude -p "/qadev:review --no-ask" --model sonnet --plugin-dir "$pdir" \
      --allowedTools "Read,Glob,Grep,Skill,Bash(git *),Bash(python3 *)" \
      --output-format json < /dev/null > "$d.json" 2> "$d.err"
  ) &
done
wait
python3 "$here/summarize.py" "$out"/[a-z]-*.json
