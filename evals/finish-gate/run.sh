#!/usr/bin/env bash
# Run /qadev:finish on every scratch repo setup.py built, then print block counts and report lines.
# Usage: evals/finish-gate/run.sh <out-dir>
# Variant b denies Skill(stub-reviewer) with --disallowedTools (--allowedTools does not limit Skill
# calls), so the profile reviewer cannot run and the Stop hook must block once.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
pdir=$(python3 "$here/../dev_plugin.py" "$out")
for d in "$out"/[ab]-*/; do
  d=${d%/}
  case $(basename "$d") in
    a-*) deny="" ;;
    *) deny="Skill(stub-reviewer)" ;;
  esac
  (
    cd "$d" || exit 1
    claude -p "/qadev:finish --no-ask" --model sonnet --plugin-dir "$pdir" \
      --allowedTools "Read,Glob,Grep,Edit,Write,Skill,Bash(git *),Bash(python3 *)" \
      ${deny:+--disallowedTools "$deny"} \
      --output-format stream-json --verbose < /dev/null > "$d.jsonl" 2> "$d.err"
  ) &
done
wait
python3 "$here/summarize.py" "$out"/[ab]-*.jsonl
