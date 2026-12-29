#!/usr/bin/env bash
# Run /meeting:recap and /meeting:prep on the scratch vaults setup.py built, three at a time,
# then print each answer and every vault file that changed.
# Usage: evals/meeting-recap/run.sh <out-dir>
# Write and Edit are allowed on purpose: the skills must hold back by themselves.
set -u
out=$(cd "$1" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
plugin=${MEETING_PLUGIN:-meeting}  # name of a renamed copy, when the installed plugin wins over --plugin-dir
source=${MEETING_PLUGIN_DIR:-$here/../../plugins/meeting}
for skill in ${SKILLS:-recap notes prep}; do
  for d in "$out/$skill"-*/; do
    d=${d%/}
    while [ "$(jobs -rp | wc -l)" -ge 3 ]; do wait -n; done
    prompt="/$plugin:$skill"
    [ "$skill" = notes ] && prompt="/$plugin:recap \"$d/recordings/Kho May 2.m4a\" Meetings/live-notes.md $d/slide.png"
    (
      cd "$d/vault" || exit 1
      MEETING_PLUGIN_HOME="$d/home" claude -p "$prompt" --model sonnet \
        --plugin-dir "$source" --add-dir "$d" \
        --allowedTools "Read,Glob,Grep,Skill,Write,Edit,Bash(python3 *),Bash(date *)" \
        --output-format json < /dev/null > "$d.json" 2> "$d.err"
    ) &
  done
  wait
done
for d in "$out"/*-*/; do
  d=${d%/}
  [ -f "$d.json" ] || continue
  echo "##### $(basename "$d")"
  python3 -c 'import json, sys
data = json.load(open(sys.argv[1]))
data = data if isinstance(data, list) else [data]
print(next((m.get("result", "no result") for m in reversed(data) if m.get("type") == "result"), "no result"))' "$d.json"
  echo "--- changed files:"
  diff -rq "$here/fixture/vault" "$d/vault"
done
