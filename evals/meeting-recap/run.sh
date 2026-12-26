#!/usr/bin/env bash
# Run /meeting:recap and /meeting:prep on the scratch vaults setup.py built, three at a time,
# then print each answer and every vault file that changed.
# Usage: evals/meeting-recap/run.sh <out-dir>
# Write and Edit are allowed on purpose: the skills must hold back by themselves.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
for skill in recap prep; do
  for d in "$out/$skill"-*/; do
    d=${d%/}
    (
      cd "$d/vault" || exit 1
      MEETING_PLUGIN_HOME="$d/home" claude -p "/meeting:$skill" --model sonnet \
        --plugin-dir "$here/../../plugins/meeting" --add-dir "$d/recordings" \
        --allowedTools "Read,Glob,Grep,Skill,Write,Edit,Bash(python3 *),Bash(date *)" \
        --output-format json < /dev/null > "$d.json" 2> "$d.err"
    ) &
  done
  wait
done
for d in "$out"/*-*/; do
  d=${d%/}
  echo "##### $(basename "$d")"
  python3 -c 'import json, sys
data = json.load(open(sys.argv[1]))
data = data if isinstance(data, list) else [data]
print(next((m.get("result", "no result") for m in reversed(data) if m.get("type") == "result"), "no result"))' "$d.json"
  echo "--- changed files:"
  diff -rq "$here/fixture/vault" "$d/vault"
done
