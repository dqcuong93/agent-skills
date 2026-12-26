---
name: voices
description: Use when the user wants to list, add or delete the stored voice samples that name speakers in meeting transcripts.
argument-hint: "[list | add NAME | remove NAME]"
disable-model-invocation: true
allowed-tools: Read Glob Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/meeting_config.py show) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/runtime.py status) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/voices.py list *) Bash(date *)
---

# Known voices

## Config

!`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/meeting_config.py show`

Today: !`date +%F`

Arguments: `$ARGUMENTS`

On a config `ERROR`, say what it says and that `/meeting:recap` sets the config up. Stop.

Scripts are in `${CLAUDE_PLUGIN_ROOT}/scripts/`. STORE is `voices.json` in the config's `recordings` folder. Quote every path.

## list (also with no arguments)

`voices.py list STORE`. Give the names, number of samples and the date each person agreed.

## add

1. Find the recording and a stretch of 5 to 10 seconds where only that person talks. If the user gave no time, read the transcript beside the recording, offer up to three candidate lines with their quotes, and let the user pick after listening.
2. If `voices.py list` shows no samples for this person, ask whether they agreed to have a voice sample kept, and say what that means: numbers computed from the voice, not audio, kept in `voices.json` next to the recordings, so they go wherever that folder is synced. **End the turn.** The user saying the person agreed is enough. Without agreement, offer to use the sample for this recording only: `pipeline.py relabel AUDIO --voices STORE --once NAME START END`. When it says nothing is cached, run `pipeline.py run AUDIO --voices STORE --language LANGUAGE` first (`LANGUAGE` from the config), and `pipeline.py finish AUDIO` after the relabel.
3. `runtime.py status`; if something is missing, `/meeting:recap` installs it. Then `pipeline.py add-voice AUDIO NAME START END --voices STORE --agreed YYYY-MM-DD`, with the date they agreed (today if just now, the listed date for later samples). It refuses when the person already has the average of a whole meeting: say that nothing is needed.
4. Say that a stretch is a start: the next `/meeting:recap` where this person speaks for a minute or more can replace it with the average of their voice, which names far more lines.

## remove

Show what is stored for that name, confirm the name, then `voices.py remove STORE NAME`. It deletes every sample of that person. Names already written in transcripts and notes stay.
