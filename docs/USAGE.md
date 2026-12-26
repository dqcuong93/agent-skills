# Using the `qa` plugin

The plugin reviews code for you. It knows how to review (workflow, severity, checklists per layer and stack). Your project tells it what to review and what must never break, through one file: `.claude/project-profile.md`.

## What you get

| Command | Use it when | What it does | Typical cost* |
|---|---|---|---|
| `/qa:init-profile` | A project has no profile, or its layout, stack, or rules changed | Detects the stack, asks you to confirm the layout, drafts the profile, asks before writing it | one short session |
| `/qa:review` | You are coding and want a review of what changed | Reviews uncommitted changes (or a commit, range, branch, path) against the layer checklists, stack packs, and your project's invariants; runs your lint and tests | $0.2–0.3 |
| `/qa:finish` | Coding is done and you are about to commit | Runs the review, the full verification commands, fixes clear-cut findings, checks for missing tests and stale docs, and prints a commit message. Never commits | $0.3–0.4 |
| `/qa:perf` | Something is slow, or you want a performance check | Measures first, then explains the likely causes and how to verify each fix | $0.2–0.3 |
| `/qa:review all` | Before a big release, or as a periodic audit | Reviews whole layers, not a diff, with one fresh reviewer per area | several dollars for a large backend |

\* Measured on small diffs with Claude Sonnet; yours will differ with diff size and model.

The review covers four layers: `backend`, `frontend`, `infra`, `docs`. Stack packs add rules for `python`, `django`, `sqlalchemy`, `fastapi`, `pyqt`, `vue`, `inertia`, `astro`, `tailwind`, `docker`, `caddy`, `mkdocs`. Desktop Qt UIs (`pyqt`) are reviewed as `backend`; `frontend` is for web pages.

## Install and update

```bash
claude plugin marketplace add dqcuong93/agent-skills
claude plugin install qa@dqcuong93
```

To make everyone on a repo use the same version, put this in the repo's `.claude/settings.json` and pin a tag:

```json
{
  "extraKnownMarketplaces": {
    "dqcuong93": { "source": { "source": "github", "repo": "dqcuong93/agent-skills", "ref": "v0.8.2" } }
  },
  "enabledPlugins": { "qa@dqcuong93": true }
}
```

Update with `claude plugin marketplace update dqcuong93`, then `claude plugin update qa@dqcuong93`. Check with `claude plugin list` (the `qa` entry shows its version). If you also load a working copy with `--plugin-dir`, disable the installed one first or two `qa` plugins load.

## First time in a project

1. Run `/qa:init-profile`. It reads your manifests, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/`, docs, and compose files.
2. It first asks about the layout: one numbered line per path or file with the role it proposes (`backend`, `frontend`, `infra`, `docs`, `tests`, or `ignore`). Odd cases (a `Dockerfile` inside the backend folder, a `scripts/` folder) get their own line. Answer `ok`, or e.g. `3 infra, 5 ignore`.
3. It then shows the draft profile with the invariants and critical areas it inferred, where each came from, and asks you to confirm or edit. Nothing is written before you confirm.
4. After you confirm it writes `.claude/project-profile.md`, stamps `confirmed:` and `plugin:`, and runs each command once to check it works.

If your setup protects `.claude/` and the write is refused, copy the draft into the file by hand.

Commit the profile. It is the only project-specific input the plugin reads.

## Daily use

### Review

```
/qa:review                      # uncommitted changes; on a clean branch, the branch against its base
/qa:review staged               # staged files
/qa:review feature/x            # a branch
/qa:review abc123               # a commit (judged as it was at that commit)
/qa:review main..HEAD           # a range
/qa:review be/app/billing       # a path
/qa:review backend              # only one layer: backend | frontend | infra | docs
/qa:review --no-ask             # never stop to ask (headless runs, other skills)
```

The review runs in a forked context on your session's model, so it cannot wait for your reply. When it has to ask (no profile: how is the repo laid out; `all`: which units), it ends with the question and tells the calling session to relay it and re-run the review with your answer (`--layout "<answer>"` or `--units <choice>`).

The report has six parts, always in this order:

1. **Verdict**: `NOT REVIEWED` when no file in scope was reviewed against a checklist (every changed file is ignored, in no layer, or dropped by a layer argument); it is never `PASS` for an empty review. Otherwise `PASS`, `PASS WITH WARNINGS`, or `FAIL` (any CRITICAL), counting `new` findings, plus old ones that break a profile invariant or are security holes (those must not ship again). Any other older CRITICAL bug on the change's path gets a second line `Pre-existing CRITICAL: <n> — fix in a separate ticket` and does not fail the change.
2. **Findings**: CRITICAL, WARNING, SUGGESTION, one per line as `SEVERITY [new|pre-existing] path:line — problem. Why it matters. Fix.` A finding cites the invariant, checklist item, or doc it comes from. `pre-existing` means the bug was reachable before the change; a change that adds a call to an old bug makes it `new`. The label never lowers the severity. A finding may sit in unchanged code on a changed line's path (the same block, a function it calls, or a direct caller of its function), written `changed line → old line`; the review reads that code even when the diff is cosmetic. When unsure, the label is `new`. `/qa:review all`, and a path with no changes, have no change to compare against, so they use no label and every finding counts.
3. **Profile drift**: records that the profile or the plugin needs attention (see below), then a `Packs:` line listing the packs the review should load.
4. **Commands run**: each command as `ran ✓`, `ran ✗`, or `not run (why)`. Silence is never a pass.
5. **Not checked**: files outside every layer, ignored files, layers it only assumed, anything it could not verify, and questions only you can answer.
6. **Reviewers**: each profile `reviewers:` skill whose paths matched a changed file, `ran` or `not run (why)`; `none required` otherwise.

How findings are graded: your profile's `Severity overrides` come first and fix the level; everything else uses the shared table (CRITICAL for broken invariants, data loss, security holes, broken main flows; WARNING for edge cases, missing tests or states, accessibility, docs drift; SUGGESTION for readability). Origin is a separate label, never a level: an old bug on the change's path is graded like a new one and marked `pre-existing`.

### Finish

```
/qa:finish                      # review, verify, fix, test gaps, docs, commit message
/qa:finish --no-ask             # leave decisions unfixed and list them instead of asking
```

It runs `/qa:review --no-ask --no-tests` once for the whole scope (the review runs in a fresh forked context on your session's model, so the session that wrote the code does not judge it; `--no-tests` because finish runs the full suite itself and two test runs on one test database collide), then runs your lint, format, typecheck, and test commands in full (not scoped to the diff, so it takes longer than a review). Clear-cut findings are fixed with the smallest edit. Anything that changes behavior or an API contract, touches money or irreversible data, or is a trade-off between valid designs is asked in one batch (or listed with `--no-ask`), and so is every `pre-existing` finding: fixing an old bug in this change is your call. Then it checks that changed code has tests: when the profile declares `coverage` and `coverage-reports`, it runs them and [diff-cover](https://github.com/Bachmann1234/diff_cover) (`pipx install diff-cover`) against the base branch, and every uncovered changed line becomes a test to write or a stated reason; it also checks behaviour coverage cannot see, and writes missing tests in the style of the nearest test. It walks `Docs to keep in sync` and the review's rename sweep (names and labels the diff removed from code that docs or comments still mention), and prints one commit message in the profile's `commit-format`, with the ticket taken from the branch name by `ticket-from-branch`. It never runs `git commit`, `git push`, or `git tag`; when the change is already committed on the branch, the message is printed as the squash message for before the push.

The `reviewers:` line of the profile's `Finish` section lets a project add other skills, such as an external UI review for the frontend: `` `fe/` — `ui-ux-pro-max` ``, several entries separated by `;` or written as sub-bullets. `/qa:review` runs each one whose paths match a changed file, last, and merges its findings (its **Reviewers** part says which ran). A `Stop` hook (`scripts/finish_gate.py`) blocks the end of the finish turn once while a required reviewer has not run; if it still cannot run, the reply starts with `NOT FINISHED: reviewer <name> not run (<why>)`. The hook waits while a background agent still runs, tells you when it was skipped because the project has no profile, never blocks twice in one finish and lets the stop through on any error.

With a `## Visual` section in the profile and a changed file under its `paths`, finish also runs the visual check: `scripts/visual_check.py` loads the pages the change touches from the running dev server at 375 and 1440 px in each theme, measures page and text overflow, a lone last word, contrast, text under 12 px, tap targets under 24×24 and clipped text, and saves full-page screenshots, a contact sheet per page and width, and a crop per fault. The agent reads every sheet, then fixes each fault and re-runs the page, or waives it with a reason (`visual_check.py --waive <id> "<reason>"`, `pre-existing: <why>` for a fault the change did not cause), which appends to `<git common dir>/qa-visual/waivers.md` (repeat `--waive` for several). A fault that already has a waiver is printed with `[waived: <reason>]`. A site that already has many faults gets a baseline once, from a clean checkout of the default branch with the dev server running: `uv run --no-project --with playwright==1.66.0 --with pillow python3 <plugin>/scripts/visual_check.py --baseline <every default page>`. It waives every fault found as `baseline <date>: pre-existing`, so later finishes block only on new ones; it refuses on another branch, with uncommitted changes, or with an untracked file under `paths`. Fault ids follow the element's place on the page (tags and positions, not classes), so renaming a class keeps the waivers, and adding or removing an element of the same tag before it can turn an old fault into a new id. The other way round, a new element with the same kind of fault in the exact place of a waived one inherits its waiver and the hook lets it pass; finish tells the agent to treat such a fault as new. Up to 0.8.2 the ids also contained the class: the first run of a page on a newer version carries its old waivers over (it only appends to `waivers.md`), so run the check on every baseline page once after the update, before the next class change. The baseline lives in the local `.git`, one per clone. It needs `uv` and Playwright's Chromium (`uv run --no-project --with playwright==1.66.0 playwright install chromium` once). On a system without `libatomic.so.1` (seen on WSL) the Node.js bundled with Playwright does not start, for the install command either: install the library (`sudo apt install libatomic1` on Debian and Ubuntu), or set `PLAYWRIGHT_NODEJS_PATH` to an installed `node` before starting Claude Code or in the `env` block of its settings. The same `Stop` hook blocks once while the check has not run after the last matching change, or while a fault or a page that did not render is neither fixed nor waived.

The report always ends with four lines: `Tests:` (each new branch and its test, or uncovered lines left), `Reviewers:` (each required reviewer, ran or not and why), `Reuse:` (helpers and sibling files checked, duplicates merged, or `none found`), and `Visual:` (pages checked, faults fixed or waived, or why it did not run). The review grades a duplicated business rule, calculation, price lookup, or user-facing string as WARNING and names what to reuse.

### Performance

```
/qa:perf                        # the profile's hot paths, else the changed files
/qa:perf backend be/app/billing # a layer and a path
/qa:perf frontend /pricing      # a page
```

The report has **Baseline** (measurements with the exact commands, or `not measured` and what to run), **Findings** ranked by expected effect with an evidence label (`measured`, `reasoned`, or `pattern`), **Not measured**, and the **Next measurement** that would most change the ranking. It never states a number no command produced, and it changes no code unless you ask. Put the measuring commands on the profile's `perf:` line.

### Review a whole layer

```
/qa:review all backend                         # asks which areas to review
/qa:review all backend --units critical        # only the profile's Critical areas (the default with --no-ask)
/qa:review all --units everything              # every unit of every layer
```

This is a different job from a diff review: bugs that never showed up in a diff are found by reading the code itself. The work is split into units (your `Critical areas` first, then one unit per remaining top-level directory) and one reviewer per unit runs in a fresh context, because one long pass reads the end of the code worse than the start. The report adds a **Coverage** line (units and files reviewed), and units not chosen or not reached are listed under **Not checked**.

It costs several times more than the alternatives. Start with `--units critical`. It needs the Agent tool; without it the review runs unit by unit in one context and stops after six units.

## The profile

One file per project, at the git root (a monorepo has one too; a profile in a subfolder is not supported), facts only. Documentation stays the source of truth: **point to it, do not copy it.** An invariant is one line plus the place that enforces it and the doc section that explains it.

```markdown
---
stacks: [python, django, vue]
confirmed: 2026-10-06        # set by /qa:init-profile
plugin: 0.5.2                # plugin version it was written with
review-after-days: 180
---

# Project profile

## Layout
- backend: be/ (Django, DRF)
- frontend: fe/
- infra: infras/, be/Dockerfile*      # paths or globs; the longest literal prefix wins
- docs: docs/, AGENTS.md
- tests: be/*/tests/, fe/src/**/*.test.ts
- ignore: scripts/legacy/             # never reviewed

## Commands
- lint: `cd be && uv run ruff check app`
- test: `cd be && uv run pytest app/`
- coverage: `cd be && uv run pytest app/ --cov=app --cov-report=xml`
- coverage-reports: be/coverage.xml
- perf: `cd fe && pnpm build`
- docs-check: `python3 scripts/check-doc-links.py`   # required by reviews whenever a docs file changes

## Invariants
- INV-001: No network I/O under `select_for_update()` — enforced by billing/services.py · docs/features/BILLING.md § Locks

## Critical areas
- be/app/billing/ — money, locks, refunds — INV-001

## Backend checks      # project-specific items added to the generic checklist
## Docs checks         # same, for documentation
## Performance         # budgets, hot paths, known traps (used by /qa:perf)
## Finish              # reviewers, commit-format, ticket-from-branch (used by /qa:finish)
## Visual              # paths, base-url, themes, pages, page-hints, auth-command (visual check in /qa:finish)
## Severity overrides
- CRITICAL: doc in docs/features/ states a route the code does not serve
## Docs to keep in sync
- billing, refunds — docs/features/BILLING.md
```

The full template is [`plugins/qa/skills/init-profile/profile-template.md`](../plugins/qa/skills/init-profile/profile-template.md). Keep the profile short (about 150 lines); a long one usually means generic rules or copied documentation leaked in. Rules that two or more projects need belong in a pack in this repo, not in profiles.

## Keeping a project current

The review reports drift and never fixes it. Each record in **Profile drift** says what to do:

| Record | Meaning | What to do |
|---|---|---|
| `STACK <key> (pack available)` | The project uses a stack that has a pack but `stacks` lacks it | Add the key, or re-run `/qa:init-profile` |
| `STACK <key> (no pack)` | A stack with no pack here | Add the key and put its rules under the profile's checks |
| `STACK <key> (unknown key)` | A key in `stacks` matches nothing | Fix or remove it |
| `STACK ? (no manifest found in …)` | No manifest anywhere and `stacks` is empty (a declared `stacks` silences it) | Add `stacks` to the profile, or a manifest |
| `PACK <key> (written for <n>, project uses <m>): may be stale` | The project is on a newer major version than the pack | Tell the plugin owner (or refresh the pack) |
| `LAYOUT <dir> (unmapped)` | Changed files that match no `Layout` or `ignore` entry | Run `/qa:init-profile` and assign or ignore them |
| `PROFILE (…)` | Never confirmed, confirmed too long ago, or written with an older plugin | Run `/qa:init-profile` to re-confirm |
| `GAP layer <role>` | A layer with neither a plugin checklist nor profile checks | Add checks to the profile |

`/qa:init-profile` on an existing profile updates it in place, keeps your invariants, and asks only about paths that are new or changed.

## Headless and CI

```bash
claude -p "/qa:review --no-ask" --model sonnet \
  --allowedTools "Read,Glob,Grep,Bash(git *)" --output-format json < /dev/null
```

Put the prompt first, then the flags, and redirect stdin. Grant only the commands you want run; any profile command that is not allowed is reported as `not run`, never as a pass. Add `Agent` to the allowed tools for `all`. The review reads the profile from the working directory.

## When it is unsure

It asks you, or, when it cannot ask (`--no-ask`, headless), it does not guess: the item goes under **Not checked** as a question that names the profile section where your answer belongs. The `Packs:` line says which packs a review should load, not that the model read them; if a review says it could not read a reference file, treat that review as weaker.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `/qa:review` not found | The plugin is not installed or enabled: `claude plugin list` |
| Two `qa` plugins loaded | A `--plugin-dir` copy plus the installed one; disable one |
| Version did not change after `update` | Run `claude plugin marketplace update dqcuong93` first; if still stale, uninstall and reinstall |
| Every review says `PROFILE (no confirmed date)` | The profile predates the field; run `/qa:init-profile` once |
| Commands show `not run (permission)` | Allow them (`--allowedTools` or your settings), or accept that they are unchecked |
| zsh breaks on `echo =====` or `${PIPESTATUS[0]}` | Known zsh quirks; the skills avoid them, so avoid them in your own profile commands |
| Cursor ignores the skills | Cursor does not read Claude plugins; `npx skills add dqcuong93/agent-skills -a cursor` is an untested option |

## Reporting a gap

If your project needs a stack, layer, or rule the plugin does not have, put it in your profile first. Open an issue or a pull request here once two projects need the same thing. This repo is public: no project names, hosts, credentials, or business rules in anything you contribute.
