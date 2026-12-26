# agent-skills — working notes

Public repo (`github.com/dqcuong93/agent-skills`) of generic skills as a Claude Code plugin marketplace. Layout and usage: `README.md`. Never put project/client names, hosts, credentials, or business rules here; those belong in each project's `.claude/project-profile.md`.

State: `main` is published on GitHub. Release `v0.8.2` makes the finish gate block once per finish, survive a compaction and non-UTF-8 file names, and see files inside a new folder. Release `v0.8.1` fixes the finish gate switching itself off (background notifications, subfolder, non-ASCII names). Release `v0.8.0` adds the visual check to `/qa:finish` (profile `## Visual`, `scripts/visual_check.py`, the Stop hook also blocks on it). Release `v0.7.1` follows a benchmark on a real change (forced Sonnet found 3 of 7 real bugs, Opus 6): the review fork inherits the session's model, `scripts/sweep.py` does the rename sweep, third-party docs claims need the installed source, a framework runtime warning from new code is WARNING, `/qa:finish` calls the review with `--no-tests`, a docs change requires the profile's `docs-check`, and finish prints a squash message for an already-committed change. Release `v0.7.0` makes `/qa:finish` the single review gate: `/qa:review` runs forked and runs the profile `reviewers:`, a reuse/DRY check grades duplicated rules, calculations and copy WARNING, `finish_gate.py` is a `Stop` hook in finish's frontmatter, `coverage`/`coverage-reports` feed diff-cover, and the report ends with `Tests:`/`Reviewers:`/`Reuse:`. Release `v0.6.3` fixes the hook minors (glued key, `Reapply`, pull merge on main, `core.commentChar`, `-m "#…"`, non-AI `Generated with`, min pre-commit 3.2.0). `v0.6.2` accepts a UTF-8 BOM in commit messages. `v0.6.1` adds hook tests and `default_stages` in the README snippet. `v0.6.0` adds the pre-commit hooks `git-commit-msg` / `git-branch-name` (`git_conventions/`, README § Git conventions hook). `v0.5.4` gives `/qa:review` a `NOT REVIEWED` verdict when no file was reviewed, treats root `*.py` without a manifest as assumed backend under `--no-ask`, and stops `STACK ?` when the profile declares `stacks`. `v0.5.3` labels each `/qa:review` finding `new` or `pre-existing` (origin never lowers severity; the verdict counts `new` plus old invariant/security breaks; eval in `evals/pre-existing/`). `v0.5.2` makes `/qa:review` read path-scoped `.claude/rules/` and adds two rule-scope docs checks. `v0.5.1` adds two backend checks (stable stored keys, failure paths). `v0.5.0` adds the PyQt pack. `v0.4.1` carries wave 2 plus the doc-claim and unresolved-state checks (see Open work).

## Layout

```
.claude-plugin/marketplace.json            marketplace "dqcuong93"
plugins/qa/.claude-plugin/plugin.json      plugin "qa", version 0.8.2
plugins/qa/stack-signals.md                manifests + dependency → stack key (parsed by scripts/drift.py)
plugins/qa/scripts/drift.py                STACK/PACK/PROFILE/GAP records and the Packs: line (unit-tested)
plugins/qa/scripts/profile_rules.py        shared profile reader: `## ` sections, path matching, entry separator
plugins/qa/scripts/finish_gate.py          Stop hook of /qa:finish: blocks once while a required profile reviewer has not run
plugins/qa/scripts/sweep.py                rename sweep: names/labels removed from code that docs or comments still mention
plugins/qa/scripts/visual_rules.py         visual check, stdlib: profile `## Visual`, fault ids, waivers, the hook's block decision
plugins/qa/scripts/visual_check.py         visual check runner (Playwright): screenshots, contact sheets, manifest.json
plugins/qa/scripts/visual_checks.js        in-page measurements the runner evaluates
plugins/qa/skills/review/                  SKILL.md + references/<layer>.md, <layer>-<stack>.md packs, scope.md (all)
plugins/qa/skills/perf/                    SKILL.md + references/<layer>.md, <layer>-<stack>.md
plugins/qa/skills/finish/                  SKILL.md (calls /qa:review, reads the profile's Finish section)
plugins/qa/skills/init-profile/            SKILL.md + profile-template.md
plugins/meeting/.claude-plugin/plugin.json plugin "meeting", version 0.1.0, not released
plugins/meeting/scripts/pipeline.py        recording -> named transcript; the only file that imports speech packages, inside functions
plugins/meeting/scripts/transcript.py      line format, finding lost speech, merging retries, the shorter text for reading (stdlib, unit-tested)
plugins/meeting/scripts/voices.py          voice store, matching thresholds, grouping unknown voices (stdlib, unit-tested)
plugins/meeting/scripts/meeting_config.py  the private config note, next recording without a note
plugins/meeting/scripts/runtime.py         virtualenv and models in ~/.local/share/meeting-plugin, pinned; finds the graphics card
plugins/meeting/scripts/lunar.py           solar <-> Vietnamese lunar dates
plugins/meeting/data/                      stock sentences Whisper invents, one file per language (for transcripts made elsewhere)
plugins/meeting/skills/{recap,prep,voices} SKILL.md files; recap also has recap-template.md and config-template.md
scripts/test_meeting_*.py                  unit tests for the meeting scripts, no speech package needed (also in CI)
scripts/check-plugin.py                    structural checks (also in CI); reads optional local .banned-words
scripts/test_drift.py                      unit tests for drift.py (also in CI)
scripts/test_finish_gate.py                unit tests for finish_gate.py (also in CI)
scripts/test_sweep.py                      unit tests for sweep.py (also in CI)
scripts/test_visual_rules.py               unit tests for visual_rules.py (also in CI)
git_conventions/                           pre-commit hooks: rules.py (pure checks) + cli.py (entry points)
.pre-commit-hooks.yaml + pyproject.toml    hook manifest + packaging (pre-commit installs the repo with pip); ruff config
scripts/test_git_conventions.py            unit tests for git_conventions (also in CI)
.github/workflows/validate.yml             claude plugin validate --strict, check-plugin.py, ruff, unit tests on Python 3.11 and 3.14
evals/pre-existing/                        regression eval for new/pre-existing labels (fixture, setup.py, run.sh)
evals/dry/                                 eval: duplicated copy and calculation graded WARNING
evals/finish-gate/                         eval: reviewer gate passes when the reviewer ran, blocks once when not
evals/visual-check/                        local eval: one fault per check on a fixture page, none on its clean twin; waivers survive a class rename (ids.py)
evals/meeting-recap/                       eval: recap and prep on an invented meeting with planted traps
evals/dev_plugin.py                        renamed copy (qadev) of plugins/qa for headless runs
docs/USAGE.md                              user guide for qa (README links to it)
docs/MEETING.md                            user guide for meeting
docs/ROADMAP.md                            planned work and known debt (visual check waivers)
docs/acceptance.md                         headless acceptance results and what is still unverified
```

## Before changing a skill

1. `claude plugin validate . --strict`, `claude plugin validate ./plugins/<name> --strict` for both plugins, `python3 scripts/check-plugin.py`, and `uvx ruff@0.17.8 check .` (same version as CI).
2. Behaviour changes need a real run, not just a read-through (see "Testing").
3. Bump `version` in `plugin.json` when a release should reach users; tag `vX.Y.Z` for `qa`, `meeting-vX.Y.Z` for `meeting`.

## Gotchas found while building

- **`!` command injection goes through the permission check.** Pipes, `||`, `&&`, `( … )` groups are rejected in headless mode ("cannot be checked in advance"). Use single commands and list them in the skill's `allowed-tools`. A non-zero exit fails the whole skill, so `cat missing || echo X` was needed once; prefer commands that cannot fail.
- **`!` cannot `ls` the plugin directory** (outside the session's working dirs). Use `Glob`/`Read` on `${CLAUDE_PLUGIN_ROOT}` / `${CLAUDE_SKILL_DIR}` instead; both resolve in skill content.
- **`claude -p` argument order:** put the prompt first, then flags, and redirect stdin (`< /dev/null`); `--allowedTools "A,B,C"` as the last positional swallows the prompt.
- **Skill model compliance:** a skill that says "ask the user to confirm" still wrote the file in one test; the fix was an explicit "end the turn with the question; the file is written in a later step". Verify such gates by running them 3 times.
- **zsh:** `--include=*.py` in grep and `echo =====` break (glob / `=cmd` expansion). Use `-F`, `printf`.
- **Descriptions** start with "Use when…" and describe triggers only, never the workflow.

- **Forked skills (`context: fork`).** The fork runs as a subagent on the frontmatter `model`; its tool calls are recorded in `<project dir>/<sessionId>/subagents/agent-*.jsonl`, not in the main transcript. It cannot read a user reply: a question ends the fork, so `/qa:review` adds a relay line and takes the answer back as an argument (`--layout`, `--units`).
- **A skill invoked through `Skill` takes over the turn.** The caller's remaining steps get dropped unless the skill text says to return. That is why `/qa:review` runs profile reviewers last, one at a time, with an explicit "convert, merge, then continue" instruction.
- **The visual gate reads files, never the report.** `finish_gate.py` decides from `manifest.json` runs and `waivers.md` under `git rev-parse --git-common-dir` (the same path for every worktree, and for both the Bash tool and the hook, whose `TMPDIR` differ), only runs of this checkout (`root` in the manifest) started after the finish invocation count, at least one must start after the newest matching change (files inside an untracked directory included), and per url × width × theme the latest of those runs wins, so a page not re-checked after a fix still blocks. A fault id hashes tags and positions (`path`), never a class: up to 0.8.2 a class rename gave 60 old faults new ids. `legacy_id` is the old id; `carry_waivers` appends a `` [was `<old id>`] `` line and never rewrites `waivers.md`, so going back to 0.8.2 still works, and a carried old id no longer counts, so it cannot hide a second fault. Playwright is pinned because each version wants its own Chromium build.
- **Why the visual check looks like this** (2026-12-22): agents handed over UI they had never looked at, and a "measure, don't eyeball" prose rule was ignored like the reviewer rule was. The agent picks the URLs from the diff (a fixed page list is slow and blind to other pages, a file-to-page mapping goes stale silently). A fault blocks until it is fixed or waived with a reason: a report alone gets ignored, and a hard block would trap the finish on a false positive. Tap targets are 24px, not 44, and thresholds are chosen so a clean page reports nothing: noise teaches the agent to waive by reflex. Out of scope: pixel diffs, starting the dev server, installing browsers, scoring beauty (the contact sheet is for the eye).
- **Hooks in skill frontmatter** (`hooks: Stop:`) stay registered until the session ends or `/clear`, and `${CLAUDE_PLUGIN_ROOT}` expands in their command. `finish_gate.py` therefore checks that the latest user prompt is the finish invocation. A user line is a prompt only when its `origin.kind` is `human` or missing: Claude Code writes a `task-notification` user line when the forked review ends, and until 0.8.1 that switched the gate off in every interactive run while headless runs (no background fork) passed. While a subagent runs, the Stop input lists it in `background_tasks` (`type: subagent`, `status: running`) and Stop fires again after it ends, so the hook waits; `cwd` follows a `cd`, so the root comes from git (probed on Claude Code 2.1.355). A `{"decision":"block"}` comes back to the model as a meta user line (`isMeta: true`) starting `Stop hook feedback:`, and the next stop has `stop_hook_active: true`; a later `task-notification` starts a turn where it is false again, so the hook also looks for its own feedback line. The summary after a compaction is a user line marked only by `isCompactSummary: true`.
- **Why the gate design** (2026-12-17): the owner kept asking "enough tests? reviewers run? DRY?" after `/qa:finish`, and prose rules to run the profile reviewer were ignored. So the reviewer check is deterministic (the hook), and the review runs in a fresh fork instead of the session that wrote the code. Rejected: more CLAUDE.md rules, a copy-paste detector (jscpd), whose threshold misses the real 2–3 line duplicates. The fork has no `model:` (it inherits the session's): a 2026-12-18 benchmark on a real change found 3 of 7 real bugs with the fork forced to Sonnet and 6 of 7 on Opus, at about 0.6.3's cost; `check-plugin.py` fails if a `model:` comes back.
- **`drift.py` parses `stack-signals.md` and each pack's line 3.** The `STACK`/`PACK` records and the `Packs:` line of `/qa:review` come from `plugins/qa/scripts/drift.py`, not from the model. Change the signals table format or the `Written for:` line only together with the script and `scripts/test_drift.py`. File-based keys (`docker`, `caddy`) are hard-coded in the script.

- **Why Cohere Transcribe 2 and not Whisper** (`meeting`, 2026-12-25). Whisper large-v3-turbo dropped real speech and wrote "subscribe to the channel" in its place, and a recap written on top of that had two wrong conclusions. On 150 Vietnamese clips with a reference it missed 6% of the words, large-v3 as many, Cohere 1%; the nano version on the processor is also faster than turbo there. Rejected: Gipformer (fewest errors, but no English terms), the Vietnamese MOSS (its authors report 11.1% errors on the same clips, no better than Cohere), Qwen3-ASR (invents text on silence), ChunkFormer (drops speech). Numbers: `docs/acceptance.md`.
- **Speech can still be missing without a word.** `transcript.find_lost` flags stretches of speech with no text, `pipeline.py` listens again (same cut, wider, narrower), and what still fails is written as `(lost: N s)`. Everything is listened to, not only what the speech detector finds: it misses short remarks, and Cohere writes nothing on silence.
- **Memory.** On the processor pieces go one at a time, about 25 seconds each: 3.4 GB (4.1 GB for the whole run), against 5.4 GB for eight at once, and an 8 GB laptop has to manage. bfloat16 halves that again but was five times slower. Two transcriptions at once also fill it, hence the lock. The card's free memory is checked first, because under WSL a full card gets slow instead of failing.
- **No network while transcribing.** `quiet()` sets `HF_HUB_OFFLINE` and `DISABLE_KERNEL_MAPPING`; without the second, transformers downloads compiled code when the model loads on a card.
- **Speakers: one voice vector per transcript line.** Automatic clustering found 48 speakers in one meeting, and automatic turns merged two people. `voices.group` therefore only suggests voices to name: lines of 3 seconds or more, voices of a minute or more, and groups whose averages are alike are put together. A name given to a voice becomes a sample to match lines against, never a confirmed name. `voices.settle` compares lines with the average of each voice in the recording, not with single stored lines, and voices nobody named compete too, so their lines stay `?` instead of taking the nearest name. The thresholds in `voices.match` only hold for `MODEL_ID`. Asking how many people attended was rejected by the owner: attendees are not speakers, and some say only a line or two.
- **Who talks when comes from Nemotron 3 Diarization** (2026-12-26). `pipeline.Talking` runs it once over the whole recording, before the speech model, and gets up to eight numbered speakers, 100 times a second. That is used four ways: `transcript.at_turns` cuts lines, the voice vector is taken only where one person talks, `cache["speakers"]` holds the speaker of each line, and `voices.follow` gives lines without a name the one of their speaker. On four labelled meetings right names rose from 88.4% to 97.4% of the words and wrong ones fell from 4.2% to 2.6%; with one of the four people left unknown, their words got someone's name 2.9% of the time instead of 17.1%. The name still comes from comparing voices line by line, because the model can put two people under one number: a name spreads only when 70% of that speaker's words have it, and never over a name a line has of its own. It replaced pyannote segmentation 3.0, which heard 10 seconds at a time. Rejected: one name per speaker number without looking at the lines, and models that write text and speaker together (more word errors in Vietnamese).
- **Import order in `pipeline.py`.** `quiet()` runs before anything imports transformers: the library reads `HF_HUB_OFFLINE` and `DISABLE_KERNEL_MAPPING` once. The other way round it asked the network and failed on the card with "Failed to find C compiler", and fell back to the processor.
- **Transcript times have tenths** (2026-12-25). After `finish` the transcript is all that is left, so a later `run` compares voices from its times. With whole seconds every line took in some of its neighbour, and names were lost and written over the good ones. The text for reading keeps whole seconds, because recaps quote it.
- **Why the voice model stayed** (2026-12-25). Fifteen others were tried, up to 580M parameters on the card. SimAM-ResNet100 is clearly better on short clips of public Vietnamese speech, but inside the plugin it names only 2 to 3 more words in 100, for about eight times the work on the processor and new samples for everybody. The card cannot get its own model: the store is shared between machines and vectors of two models do not compare. Numbers: `docs/acceptance.md`.
- **Why `meeting` is a plugin here** (2026-12-24, picked by the owner): it reuses the marketplace, CI and the "generic plugin + private config" split. Rejected: a standalone app (the hard part is judgement, not UI), an existing meeting app (audio goes to a third party and it knows no earlier notes), skill files inside the notes vault (no history, no tests), a separate repo (another marketplace for one plugin). Out of scope: formal minutes, sending messages, live transcription, cloud speech services, native Windows. The config is an ordinary note because a vault's sync may skip hidden folders.

## Testing

The deterministic script (`plugins/qa/scripts/drift.py`) has unit tests: `python3 -m unittest discover -s scripts -p 'test_*.py'`. Skills themselves have no unit tests; they are tested by running them headless against fake or cloned projects and reading the output (regex scoring over-counts; read results by hand).

- Kept evals (each README has the commands and expected results): `evals/pre-existing/` after changing review's Finding rules, Severity, or Output; `evals/dry/` after changing the DRY sections or the Severity table; `evals/finish-gate/` after changing `finish_gate.py`, review step 11, or finish steps 1 and 8; `evals/visual-check/run.sh` after changing `visual_check.py`, `visual_checks.js` or `visual_rules.py`; `evals/meeting-recap/` after changing the `meeting` skills or what `pipeline.py` prints.
- If the installed `qa@dqcuong93` is enabled by managed settings, `--settings` cannot disable it and it shadows `--plugin-dir ./plugins/qa`. Load a renamed copy instead: `claude -p "/qadev:review" --plugin-dir "$(python3 evals/dev_plugin.py <scratch>)"` (the new evals' `run.sh` do this).
- `--allowedTools` does not limit which skills `Skill` may call; deny one with `--disallowedTools "Skill(<name>)"`.
- Fake project: `git init`, a profile, a small uncommitted change, then
  `claude -p "/qa:review" --model sonnet --plugin-dir ./plugins/qa --allowedTools "Read,Glob,Grep,Bash(git *)" --output-format json < /dev/null`.
- If `qa@dqcuong93` is also installed and enabled, two `qa` plugins load; disable the installed one while testing the working copy (`claude plugin disable qa@dqcuong93`, re-enable after).
- Real project: `git clone --no-hardlinks` it to a scratch dir (plain `--local` fails across filesystems), copy in the profile, plant bugs as uncommitted edits, and first record what the project's own tools catch (ground truth).
- Tools that live in the real repo's `.venv` are editable installs pointing at the real source. In a clone, set `PYTHONPATH=$PWD/src` or tests exercise the wrong code.
- Scratch clones must not live under a `.claude/` folder (e.g. `~/.claude/jobs/...`): Claude Code treats those paths as sensitive and refuses `Edit`/`Write`, so `/qa:finish` cannot fix or add tests there.
- Do not touch a shared dev database. Start a throwaway Postgres on another port and rewrite the port in the clone's profile and docs only.
- Compare against the skill being replaced under identical model, tools, and prompt; run each at least twice.

## Open work (priority order)

New items go to `docs/ROADMAP.md`; the list below is the older part.

1. Update installs to `v0.8.2` with `claude plugin update qa@dqcuong93`. Tags `v0.3.0` and `v0.3.1` were pushed on earlier commits whose `plugin.json` says 0.2.0 and 0.3.0 and that lack the docs, perf, finish, and all work; do not move them. Wave 1 acceptance is in `docs/acceptance.md`.
2. Remove the old in-repo QA skills from those projects once Cursor's handling of plugin skills is confirmed; repoint their `finish-change`, agent instructions, and AI docs to `/qa:review`.
3. Wave 2 (layout confirmation, `infra`, `docs`, `/qa:perf`, `all`, profile lifecycle, `/qa:finish`) is implemented. The record and the open holes are in `docs/acceptance.md`. Not yet verified: a first-run `/qa:init-profile` write from scratch (the update path wrote once, with `bypassPermissions`), a layout line that joins paths with `·` or whose notes contain commas, `all` on frontend/infra/docs and `--units critical`, `/qa:finish`'s interactive question, test-writing, `reviewers:` lines, and `/qa:perf` offer, and `/qa:perf`'s `measured` label. `ui-ux-pro-max` stays an external plugin, named only in a profile.
4. Packs the owner's repos need: `nuxt`, infra `k8s`. (`pyqt` has one headless run, 3 of 3 planted bugs; a second run is still open.)
5. Profiles for the other projects, porting their project-specific rules out of their in-repo skills.
6. Community release: React/Next and Node packs, validate `init-profile` research on unfamiliar repos, example output in `docs/USAGE.md`.
