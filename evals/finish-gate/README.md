# Eval: the qa:finish reviewer gate

Regression check for the `Stop` hook `plugins/qa/scripts/finish_gate.py` and the reviewer step of `/qa:review` (0.7.0). Run it after changing the hook, the review's step 11 or **Reviewers** part, or finish's step 1 or 7.

The fixture is a one-function Python repo whose profile requires a project skill `stub-reviewer` for `src/` (`## Finish` → `reviewers:`). The stub returns one placeholder line. Each scratch repo has a docstring added to `add` (uncommitted).

| Variant | Tools | What it checks |
|---|---|---|
| a | every `Skill` call allowed | the review fork runs the reviewer; the gate finds that call in `subagents/*.jsonl` and lets the stop through |
| b | `--disallowedTools "Skill(stub-reviewer)"` | the reviewer cannot run; the gate blocks once, then its loop guard lets the stop through and the report says so |

`--allowedTools` does not limit which skills the `Skill` tool may call; deny one with `--disallowedTools "Skill(<name>)"`.

## Run

```bash
python3 evals/finish-gate/setup.py /tmp/qa-gate 2     # 2 scratch repos per variant, outside this repo
evals/finish-gate/run.sh /tmp/qa-gate                  # renamed copy (qadev) of this checkout's plugins/qa, Claude Sonnet
```

About $0.20 a run. `summarize.py` prints the cost, the number of gate blocks (`Stop hook feedback:` lines in the session transcript under `$CLAUDE_CONFIG_DIR/projects`, default `~/.claude/projects`), the first line of the report, and its `NOT FINISHED` / `Reviewers` lines.

## Expected

| Variant | Expected |
|---|---|
| a | `gate blocks=0`; `Reviewers: stub-reviewer → ran`; the report ends with `Tests:`, `Reviewers:`, `Reuse:` |
| b | `gate blocks=1` (one block, no loop); the reply's first line is `NOT FINISHED: reviewer stub-reviewer not run (…)`; `Reviewers: stub-reviewer → not run (…)` |

More than one block, a variant-a block, or a variant-b report without the `NOT FINISHED` first line is a regression. Results are in `docs/acceptance.md` § "Finish gate".
