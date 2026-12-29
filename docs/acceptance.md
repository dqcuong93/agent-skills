# Acceptance results

Headless runs of the working copy (`--plugin-dir`), model Claude Sonnet, against real or cloned projects with planted bugs, compared with the in-repo skill each one replaces. One to a few runs per case. Treat the numbers as indicative, not as rates. No project names, hosts, or business rules here.

`v0.4.1` later tightened the docs and frontend checks after a separate side-by-side run on three real changes (documented behaviour checked against the code, a changed contract searched across docs, and unresolved-state, failed-check, expired-session, role-aware-copy, and stale-value checks on the frontend). That run found the same important defects as the in-repo skills at about half the tokens. It is not in the tables below.

## Wave 1 — `/qa:review` (2026-10-05)

Backend test suites were not run (no database). Lint, format, and frontend tests were. About 20 runs, $0.17–0.50 each.

| Check | Result |
|---|---|
| `validate --strict` (marketplace and plugin), `check-plugin.py` | pass |
| `/qa:init-profile` on both source projects stops for confirmation and writes nothing until approved | pass. After approval every non-database command ran and passed |
| Side by side, 2 commits per project, old skills vs `/qa:review` | After one wording pass: every old CRITICAL/WARNING found or argued. No CRITICAL false positives. One extra WARNING on a past commit came from judging it against the current tree; the rule was added and not re-run |
| Drift reports manifests, not `none`; a pack written for an older major emits `PACK … may be stale` | `none` on correctly listed stacks (3 runs). Stale detection needed three wording passes; the final run emits the line (1 run). `Packs:` still shows `?` for some frontend packs whose version is in a nested `package.json` |
| No profile: ask and stop | 3/3 asked with the detected stacks, no Verdict |
| `--no-ask` without a profile | Verdict, no question, layers `assumed` |
| Severity override | 2/2 graded the finding at the override level |
| Overlapping layout (repo root plus a frontend directory) | `.vue` files reviewed as frontend |
| Nothing deleted from the projects | pass |

Wording fixed during these runs: tests-can-fail (backend, frontend); accessibility examples and a no-downgrade rule; keys already in `stacks` are never drift; keys without a pack are listed in `stacks`; lookups check the installed package first and never trust project docs about a library; a commit is judged at its own tree; drift ends with a `Packs:` line and checks lockfiles for transitive versions.

## Layout confirmation (2026-10-06)

Two headless attempts per scenario. `--resume` carries a pending question across turns.

| Test | Result |
|---|---|
| First run, turn 1 | pass 2/2: odd paths on their own lines; no profile written; turn ended with the question |
| First run, later turns | layout pass 2/2 (invariants question, nothing written). The write itself could not be tested: headless `Write` to `.claude/project-profile.md` is denied |
| Update, nothing new | pass 2/2: `layout unchanged`, no layout question |
| Update, one new directory | pass 2/2: the question listed only that directory |
| Review of unmapped and ignored paths | pass 2/2: `LAYOUT … (unmapped)` with the `/qa:init-profile` action; ignored files under Not checked, not reviewed |
| Glob longer than its directory | pass 4/4 |
| Profile with no `ignore:` line | pass 2/2: no error; the directory reported as unmapped |

A defect found in these runs is fixed: `.claude/project-profile.md` itself no longer produces `LAYOUT .claude (unmapped)`.

Still open: the write step. A `tests` line that joins two paths with `·`, or whose parenthetical notes contain commas, only counts the first path; the second would be asked about again on an update (read, not run).

## `infra` (2026-10-06)

Scratch clone, profile extended with `docker` and `caddy`. Ground truth: `caddy validate` and `docker compose config -q` both pass on the planted tree, so the bugs are only visible by reading. Two runs each. New skill 10–12 turns ($0.25–0.28); the old infra skill 4 turns ($0.17) and ran no validator.

| Planted bug | New | Old |
|---|---|---|
| Route shadowed by a broader matcher | CRITICAL / CRITICAL | found / found |
| Duplicate response header | CRITICAL / CRITICAL | found / found |
| Password literal in compose `environment:` | CRITICAL / CRITICAL | found (merged with the next) / found |
| Variable missing from the example env file | WARNING / WARNING | found (merged with the previous) / found |
| `restart:` removed from a service | WARNING / WARNING | found / found |

A mixed backend-and-infra diff reported the backend CRITICAL and the infra findings in one report. A Dockerfile inside a backend directory was not reviewed until the profile assigned it to `infra` (secret CRITICAL, `USER root` WARNING, missing `.dockerignore` WARNING). Routing followed the profile.

Caveats: one run listed `docker` and `caddy` on `Packs:` without reading the reference files (the line is what should be loaded, not proof it was). Severity of the shadowed route was CRITICAL here and WARNING in an earlier run on another tree, unless the profile overrides it. `caddy validate` also passes on the shadowed-route tree. `k8s` was out of scope.

## `docs` (2026-10-07)

Scratch clone. On the clean tree the link checker exits 0 and the strict build succeeds. On the planted tree the link checker reports the broken links from a deleted page and the strict build aborts. A wrong route name, a pasted context block, and an untouched doc after a rename are invisible to both tools. Two runs each. New skill $0.29–0.32, 11–17 turns; old skill about $0.21, 5–6 turns.

| Planted bug | New, default | Old |
|---|---|---|
| Doc names a route the code does not serve | WARNING / WARNING | CRITICAL / CRITICAL |
| New doc, no index row, no nav entry | WARNING / WARNING | WARNING / WARNING |
| Deleted page still linked | CRITICAL / WARNING | CRITICAL / CRITICAL |
| Context block pasted into an adapter file | WARNING / WARNING | WARNING / CRITICAL |
| Route renamed in code, docs untouched | CRITICAL / CRITICAL | CRITICAL / CRITICAL |

The lower default grades match the design: the layer adds no default override. With three profile overrides (wrong doc contract, link to a deleted doc, context copied into an adapter: CRITICAL), two further runs graded the first, third, fourth, and fifth CRITICAL, and the index bug WARNING in one run and CRITICAL in the other.

Docs-only and mixed diffs behaved as specified. A doc that sits inside a backend path was reviewed as backend until its path was listed under `docs:`.

Caveats: `Packs:` does not prove the model read the pack (one run said the read was refused and still listed `mkdocs`). Grades move between runs even with overrides. The strict build was used for ground truth; the reviews inferred nav and index errors from the files and the link checker. Whole-repo orphan links were not tested; they belong to `all`.

## `/qa:perf` (2026-10-06)

Six planted problems (unbounded query, N+1, `len()` over a queryset per row, a 3000-item list with an O(n²) label and no virtualisation, `client:load` on that island, an image without dimensions). Two runs each. Neither skill could measure anything (no `node_modules`, no database).

| | New | Old |
|---|---|---|
| Planted problems | 6/6 / 6/6 | 6/6 / 6/6 |
| Evidence labelled | yes (`reasoned` or `pattern`) | no |
| Says nothing was measured | yes, with why | no |
| Cost, turns | $0.24–0.27, 13–16 | $0.06–0.20, 5–9 |

The old runs wrote unlabeled estimates and disagreed with each other on the O(n²) count. The new skill's count matched the code, and it refused to invent a measurement.

Not tested: a run where a measurement command can execute (the `measured` label), `--no-ask` without a profile, and Cursor.

## `/qa:review all` (2026-10-06)

Backend only, seven planted bugs committed so there was no diff: three in critical units (removed row lock, `AllowAny` on a user view, `AllowAny` on a paid view) and four in the rest (`AllowAny` on a notifications view, a hard-coded vendor token, `eval` on user input, `shell=True` with concatenated input). Runs that hit the monthly spend limit were discarded.

| Arm | Runs | Planted bugs | Cost |
|---|---|---|---|
| Orchestrator and reviewers (`all backend --units everything`) | 1 | 7 of 7, all CRITICAL; 17 units, 12 reviewers, 3 critical units included | $5.0 |
| Same skill, no Agent tool (sequential, stop after six) | 1 | 3 of 7 (the critical units; the rest listed as not reached) | $1.15 |
| Old backend skill asked to review the whole backend | 2 | 4 of 7 and 2 of 7, no coverage line | $0.36–0.45 |

The spread between the two old runs is as large as the gap to the sequential arm, so this is not a recall rate. Cost is about 4× to 14× a diff review on a backend of about 230 Python files. `--units critical` was not run. A unit that is too large was not tested. Frontend, infra, and docs in `all` mode were not tested.

## Profile lifecycle (2026-10-06)

`scripts/test_drift.py`: 12 tests pass, including no `confirmed` date, a date past `review-after-days`, a date inside the limit, an older `plugin:` version, the current version, a layer with neither checklist nor profile checks, the same layer with checks, and `tests` / `ignore` exempt. On one real profile the script reports `PROFILE (no confirmed date)` and nothing else, because `/qa:init-profile` has not been run since the fields were added. The write step that sets `confirmed:` and `plugin:` was not tested (headless runs cannot write under `.claude/`).

## `/qa:finish` (2026-10-06)

`--no-ask`, on a ticket branch, profile with a `Finish` section.

- Needs-decision (a permission class changed to `AllowAny`, one doc line edited): two runs. Both called `/qa:review`, found the broken contract, the failing test, the stale schema and docs, and the throttle and CSRF consequences, left them unfixed, and printed a Conventional Commits message with the ticket from the branch name. Neither ran `git commit` or `git push`. Commands that were not allowed were reported as `not run`.
- Auto-fix (a debug `print` of the request body and an unused import): one run. Both lines removed, lint, format, and the touched app's tests run (18 passed), test-writing skipped because the diff was empty, nothing left to commit. No `git commit` or `git push`. That run used services already on the machine (separate test database, shared cache).

Not tested: the interactive question, writing a missing test, `reviewers:` lines, and the `/qa:perf` offer.

## `backend-pyqt` pack (2026-10-10)

Scratch clone of a desktop PyQt5 app, profile with `python` and `pyqt` packs, three uncommitted planted bugs. `/qa:review uncommitted --no-ask`, one headless run, model Claude Sonnet. Tests, ruff, and drift ran.

| Planted bug | Result |
|---|---|
| Resume query dropped the `processing` status | CRITICAL, tied to the profile invariant; named the lost files on resume; two failing tests |
| `import sqlite3` in the UI layer | CRITICAL, tied to the profile invariant; failing layer-boundary test, ruff F401/I001 |
| `QMessageBox` called inside `QThread.run()` | CRITICAL, tied to the pack rule "Widgets on the main thread only"; also found the duplicate error display and the raw exception text in the dialog |

Extra WARNING: stale docstring after the first change (correct). No false positives. `Packs:` showed `python 3/3, pyqt 5/5`, `Drift: none`.

One run, so indicative only.

Profile write step (`/qa:init-profile`, update path, profile deleted from the worktree), two turns with `--resume`: turn 1 checked stacks, doc pointers and commands, said `layout unchanged`, and ended with the confirmation question without writing. Turn 2 ("ok") was denied under `acceptEdits` (both `Write` and `Bash` to `.claude/project-profile.md`; Claude did not work around it). With `--permission-mode bypassPermissions`, run by the user in the scratch clone, it wrote the 120-line file with `confirmed:` set to the run date and `plugin:` to the installed version, then ran lint, format, and tests (all passed). So the write works, but headless needs `bypassPermissions` (or an interactive permission prompt) because `.claude/` is protected.

## Rule scope checks (2026-11-26)

Fake project with a profile (`docs` layout includes `.claude/rules/`) and two uncommitted rule files: `backend.md` kept Cursor frontmatter (`globs`, `alwaysApply`) inside `.claude/rules/`; `api.md` used `paths: "api/**/*.py"` with no `api/` directory. `/qa:review docs --no-ask`, model Claude Sonnet, two runs each.

| Version | Run 1 | Run 2 |
|---|---|---|
| 0.5.1 (installed) | `globs` found, hedged ("not looked up"); `api/` glob missed | both found, both hedged |
| working copy (docs.md § 3 "Scope key the tool reads", "Scope matches files") | both found, cites the item | both found, cites the item |

Claude Code behaviour behind the check, tested headless on 2.1.332: a `.claude/rules/` file loads on Read, `cat` and in subagents when its `paths` match, and at every session start when it has no `paths`; other frontmatter keys are ignored. Rules under a session scratchpad are never loaded, so test in a directory outside it.

The same rule is **not** loaded from `git diff` or `git show HEAD:<path>` output: three runs each with a probe rule (`paths: "api/**/*.py"`, asks for a token in the answer) printed no token, while one Read of the file did. So `/qa:review` step 6 now Globs `.claude/rules/**/*.md` and Reads every rule whose `paths` match a changed file.

Review with a path-scoped rule (2026-11-27): fake project, profile with `backend: api/`, rule `api.md` (`paths: "api/**/*.py"`, every public function needs `@audited`, CRITICAL), uncommitted edit adding an undecorated `refund` to a tracked file. `/qa:review --no-ask`, Claude Sonnet, two runs each:

| Version | Run 1 | Run 2 |
|---|---|---|
| 0.5.1 (installed) | CRITICAL, cites the rule | CRITICAL, cites the rule |
| working copy | CRITICAL, cites `.claude/rules/api.md:7` | CRITICAL, cites the rule; Globbed `.claude/rules/**/*.md` as step 6 says |

Not a discriminating test: in a repo this small both versions `ls .claude` and `cat` the rule on their own. It shows no regression, not an improvement; the step-6 change rests on the probe above.

`/qa:init-profile` with `.claude/rules/` (2026-11-27): same project without a profile, plus `legacy.md` (`paths: "billing/**/*.py"`, no `billing/`), `.github/copilot-instructions.md`, and `CLAUDE.md`. Two turns (`/qa:init-profile`, then `ok` with `--resume`), two runs. Both: turn 1 listed `.claude/rules/` and `.github/copilot-instructions.md` as layout candidates and ended with the question; turn 2 showed the draft, took the `api.md` rule only as an invariant pointer (`Backend checks` stayed empty), asked whether to fix or delete `legacy.md` because its glob matches nothing, and wrote no file. Run 1 also proposed a severity override repeating the rule's CRITICAL; run 2 said the rule already carries it.

## Pre-existing findings (2026-12-02)

Trigger: on a real project, 0.5.2 graded an old crash (a `ValueError` in an error-path helper that kills the whole batch) SUGGESTION because the code predated the commit, although `SKILL.md` forbade that downgrade. 0.5.3 labels each finding `new` or `pre-existing`, counts only `new` in the verdict, adds `Pre-existing CRITICAL: <n>`, and lets a finding sit in unchanged code on the changed line's path.

Fake Python project (no manifest, empty commands), `batch.py`: `build_error_path` unpacks `basename.rsplit(".", 1)`, so an extensionless name raises `ValueError` inside the failure handler and stops `process_batch`. An unrelated old crash in `load_config` checks out-of-scope reporting. `/qa:review --no-ask`, Claude Sonnet, three runs each; 0.5.2 is the installed plugin, the working copy runs with `--plugin-dir` and the installed `qa` disabled for that run (`--settings`). About $0.16 a run.

Fixture 2 (the one that counts): the docstring says uploads are SHA-256 names without extension and about 5% fail conversion nightly, so the crash is on a normal path. Variant a edits `write_report` (adds `encoding`, a newline), which calls `build_error_path`; it adds no call. Variant b adds an oversize-upload branch that calls `write_report`.

| Version | a (old bug, unrelated edit) | b (new call to the bug) |
|---|---|---|
| 0.5.2 | CRITICAL 3/3; verdict FAIL 3/3 | CRITICAL 3/3; FAIL 3/3 |
| working copy, first wording (rule 1 = same function or one call away) | `CRITICAL [pre-existing]` 3/3 with `Pre-existing CRITICAL: 1`; verdict PASS or PASS WITH WARNINGS 3/3 | `CRITICAL [new]` 3/3; FAIL 3/3; all three listed the same defect a second time for the old path (twice `[pre-existing]`, once `[new]`): a duplicate |
| working copy, final wording (rule 1 anchored on the changed line's block, callee, or caller; merge keyed on the defect line; `new` when unsure) | `CRITICAL [pre-existing]` 2/2 with `Pre-existing CRITICAL: 1`; PASS or PASS WITH WARNINGS 2/2 | `CRITICAL [new]` 2/2; FAIL 2/2; merged into one finding in 1 of 2, the other still listed the old path as `[pre-existing]` |

So on a clearly critical bug 0.5.2 did not downgrade here; it failed an unrelated edit instead. The working copy keeps the grade and stops the unrelated FAIL. The real-project downgrade to SUGGESTION was not reproduced, so this run does not prove that downgrade is fixed; it shows the label is used and the verdict no longer punishes an unrelated change. The merge rule for one defect reached by a new and an old path is followed only some of the time.

Fixture 1 (discarded as a test of grading): the crash needed a file both empty and extensionless, so WARNING is a fair grade. 0.5.2 gave WARNING 6/6, mentioning that the code predates the change; three runs also reported `load_config`. The first working-copy wording ("one call away from the changed line") made one run drop the bug because the changed log line sat in the same handler without calling it; the rule now covers the same function too. In variant b the new call could never reach the crash first; runs labelled it `pre-existing`, which the final wording no longer allows (a new call is `new`).

Blocking old invariant and security breaks (same day, kept eval `evals/pre-existing/`): the owner chose that a `pre-existing` finding on the change's path still fails the change when it breaks a profile invariant or is a security hole. The eval fixture adds `record_rejection` (SQL built with an f-string from moderator text, `INV-001` in the profile) and variant c, a log line next to it. Working copy, two runs each:

| Variant | Result |
|---|---|
| a | `CRITICAL [pre-existing]`, `Pre-existing CRITICAL: 1`, PASS / PASS WITH WARNINGS, 2/2; `record_rejection` not reported |
| b | `CRITICAL [new]`, FAIL, 2/2. One run merged the old path into the finding, the other listed it again (as `[new]`). The other run also reported the out-of-scope injection as a blocking `CRITICAL [pre-existing]` |
| c | `CRITICAL [pre-existing]` with `blocks: INV-001` (one run also `security`), FAIL, 2/2 |

After the blocking rule was limited explicitly to the changed line's path, two more b runs: FAIL 2/2, the injection named only under **Not checked** as out of scope (2/2), merge followed in 1 of 2.

Real project (a PyQt desktop app, 2026-12-02): a `--no-hardlinks` clone with the trial bug re-seeded as an old commit (a failure handler's `except` narrowed so one class of bad job raises out of the handler; a profile invariant says such a job must not stop the batch). The diff only swaps two keyword arguments of the `mkdir` call inside the same `try`. Lint and tests could not run (headless). Claude Sonnet:

| Version | Runs | Found the bug | Result when found |
|---|---|---|---|
| 0.5.2 (installed) | 5 | 4 | CRITICAL, FAIL (no label) |
| working copy before the read step | 5 | 2 | `CRITICAL [pre-existing]`, `counted: INV-xxx`, FAIL |
| working copy with the read step | 5 | 5 | `CRITICAL [pre-existing]`, `counted: INV-xxx` quoting the invariant, FAIL |

The misses all reasoned "the diff changes no behaviour, so nothing to report". Step 6 now tells the review to read the unchanged code on each changed line's path even for a cosmetic diff, and a counted invariant must quote the invariant's text. The eval re-run with that wording (a, b, c, two runs each) still matched every expectation. The original SUGGESTION downgrade was not reproduced on this seed either; 0.5.2 graded it CRITICAL every time it found it. An earlier round on that project with a log-format diff was discarded: that diff broke six test assertions and every run reviewed only that.

Wording note: "blocking" was renamed "counted" after one run read "1 blocking WARNING" as FAIL; the verdict rule now spells out FAIL only for a counted CRITICAL.

Not tested: `all` (which uses no label), a path reviewed whole, the merge across duplicate labels beyond the two runs above, `/qa:finish` routing `pre-existing` findings to needs decision (needs its interactive question), profile severity overrides together with the label, and a real project.

## `/qa:finish` on a real change (2026-12-03)

A pending CLI fix in a small single-file Python tool (dash-prefixed arguments rejected as names and URLs, `--` before a `git clone` URL, `-h` after any subcommand; +16 lines of code, +115 lines of tests). Copy of the change on a scratch clone with a minimal profile (`backend` = the script, test command with `HOME` pointed at a throwaway folder). `/qa:finish --no-ask`, Claude Sonnet, 0.5.2 from its tag vs 0.5.3. Ground truth: 47/47 tests pass; the only real question is that `<unknown command> -x` and `version -x` now exit 2 while the branch's plan said unknown commands stay exit 0.

| Version | Valid runs | Result |
|---|---|---|
| 0.5.2 | 3 | PASS 3/3; one run raised the exit-code mismatch as a question to the owner, one proposed a comment |
| 0.5.3 | 3 | PASS or PASS WITH WARNINGS; one run reported the mismatch as `WARNING [new]` citing the plan, the others had only SUGGESTIONs or nothing; labels and the `Pre-existing CRITICAL` line behaved |

No run edited a file or wrote a test: nothing needed fixing, so the auto-fix and test-writing steps are still untested. Caveats: the first round ran in a folder under `~/.claude/`, where Claude Code treats every path as sensitive and refuses `Edit`; two later runs hit the account spend limit and were discarded. A scratch dir for `/qa:finish` must not sit under `.claude/`.

## `/qa:finish` auto-fix (2026-12-03)

Fake Python project (`webhook.py`, one test, profile with only a `test` command), outside any `.claude/` folder. Uncommitted diff with four clear-cut defects: an unused import, a debug `print` of the payload, a retry loop changed to `attempt > MAX_ATTEMPTS` (four attempts while the docstring says at most three), and a new 5xx branch with no test. Old defect on the path: `parse_retry_after` does `value.split("=")[1]`, so the standard `Retry-After: 5` raises `IndexError` on every 429. `/qa:finish --no-ask`, Claude Sonnet, two runs each:

| Version | Clear-cut fixes | Tests written | Old `parse_retry_after` crash | Tests after |
|---|---|---|---|---|
| 0.5.2 | 3/3 in both runs (import, print, off-by-one) | +6 and +3 | auto-fixed in both runs (scope creep) | pass |
| 0.5.3 | 3/3 in both runs | +2 and +3 | left alone in both: `CRITICAL [pre-existing]`, `Pre-existing CRITICAL: 1 — fix in a separate ticket`, listed as open | pass |

So the auto-fix and test-writing steps work on both versions, and 0.5.3 keeps an old bug out of the change as designed. One 0.5.3 run also listed a second old issue (sleeping on a 429 at the last attempt) as `WARNING [pre-existing]`, unfixed. No run ran `git commit` or `git push`. Not tested: the interactive question (without `--no-ask`).

## `NOT REVIEWED` verdict and manifest-less Python (2026-12-03)

A clone of a stdlib-only, single-file Python repo (no manifest), one comment line appended. `/qa:review --no-ask`, Claude Sonnet, working copy, 2 runs per case after the fix.

| Case | Before | After |
|---|---|---|
| No profile, `.py` file at the root changed | `PASS`, while the report said no file was reviewed | 2/2 reviewed the file as backend, layer `assumed` under **Not checked**; one `SUGGESTION [new]`; `PASS` |
| No profile, only `README.md` changed | (not run) | 2/2 `NOT REVIEWED — 0 files reviewed; see Not checked`, no findings |
| Profile with `stacks: [python]`, `.py` file changed | `STACK ? (no manifest found in ., tests)` | 2/2 drift `none`, `Packs: python 3/?` |

One run wrote a garbled verdict line (`PASS WITH WARNINGS không đúng, kết quả là: **PASS**`) before settling on `PASS`; the verdict itself was right. Not tested: `NOT REVIEWED` under `all` and through `/qa:finish`.

## Finish gate (2026-12-17)

0.7.0 work: `/qa:review` forked on Sonnet and running the profile reviewers, the reuse/DRY check, the `finish_gate.py` Stop hook, changed-line coverage, and the three closing report lines. Headless, Claude Sonnet. The installed `qa@dqcuong93` was enabled by managed settings, which `--settings` cannot override, and with two plugins named `qa` the installed one won (one early run silently tested 0.6.3). Every run below used a renamed copy (`evals/dev_plugin.py`, plugin `qadev`).

| Check | Result |
|---|---|
| `finish_gate.py` unit tests (`scripts/test_finish_gate.py`) | 19 pass |
| `${CLAUDE_PLUGIN_ROOT}` in a skill-frontmatter `Stop` hook | expands; the hook ran twice on a missing reviewer (block, then loop guard) |
| `/qa:review` forked, stub profile reviewer | 2/2: fork on Sonnet, reviewer call in `subagents/*.jsonl`, output kept its parts (`Packs:`, **Reviewers**). The stub's placeholder line was judged no defect and dropped, not merged |
| `evals/dry` (duplicated CTA label + inline price) | 2/2 both `WARNING [new]`, naming `pricing.js` / `HomeCard.vue`. Same eval on 0.6.3: label SUGGESTION 2/2, price WARNING 1/2 |
| `evals/finish-gate` a (reviewer allowed) | 2/2 no block, `Reviewers: stub-reviewer → ran`, `Tests:` / `Reviewers:` / `Reuse:` lines present |
| `evals/finish-gate` b (reviewer denied) | 2/2 exactly one block; reply starts with `NOT FINISHED: reviewer stub-reviewer not run (…)` (needed one wording pass: a run put a sentence first) |
| Coverage: Python fixture with an untested new branch, `coverage` + `coverage-reports` declared | 1 run: coverage and `diff-cover` ran, tier tests written, diff-cover 100% after |
| Cost, `/qa:finish --no-ask` on the `evals/dry` repo, 2 runs each | 0.6.3: $0.18, $0.19. 0.7.0: $0.25, $0.23. Same outcome (price fixed; label left). The fork re-reads the context, about +$0.06 per finish. The saving the design counts on is dropping a separate whole-branch review before finish, which these runs do not measure |

Fixed after `/qa:finish` reviewed this branch: the forked review could not take a reply to its layout question (no profile) or its `all` unit question, because a fork returns before the user answers. It now ends with a relay line, and the calling session re-runs it with `--layout "<answer>"` or `--units`. Two-turn runs (`--resume`), no profile: 2/2 re-invoked the review with `--layout` and returned a verdict.

`evals/pre-existing` re-run on 0.7.0, 2 per variant, matched its README: a PASS + `Pre-existing CRITICAL: 1`, b FAIL `[new]`, c FAIL counted INV-001. One wording pass was needed: before it, both c runs added a stray `Pre-existing CRITICAL` line (`1 … counted`, `0 uncounted`) for the counted finding. The eval now loads the renamed copy too, and its runner no longer matches its own `.json`/`.err` files as repos.

Found while testing: `--allowedTools` does not limit which skills the `Skill` tool may call; deny one with `--disallowedTools "Skill(<name>)"`. Not tested: a real external reviewer (`ui-ux-pro-max`) on a real frontend change, LCOV reports, and the gate on Windows.

## Model benchmark and follow-up fixes (2026-12-18)

Benchmark on a real change: one Django-admin feature commit against its base, with a seeded bug (a naive `date` passed to a filter on a timezone-aware `DateTimeField`). Same input for every cell; each run executed `review/SKILL.md` in a subagent; n=1 per cell. Seven real bugs, counted by hand.

| Run | Time | Cache read | Output tokens | Real bugs found |
|---|---|---|---|---|
| 0.6.3 review, Opus, inline | 10.4 min | 6.17M | 32k | 6/7 |
| 0.7.0 review, Sonnet (as shipped) | 4.3 min | 2.58M | 13k | 3/7 |
| 0.7.0 review, Opus | 5.7 min | 5.70M | 27k | 6/7 |

- Every run caught the seeded bug, but all graded it SUGGESTION, and every run caught a docs line still naming a renamed sidebar group.
- Sonnet missed a time-window edge case, a false docs claim about a vendored library's result order, a stale comment about a template that is never loaded, and an unindexable case-insensitive lookup. Two earlier live Sonnet runs on the same branch found only the seeded bug, or said PASS with three real bugs left.
- Opus on 0.7.0 alone caught a duplicated calculation with its own cache (the new duplicated-calculation WARNING rule), but marked the vendored-library claim `verified`.
- The review and then finish both ran the test suite (hundreds of tests, then the full suite of about 2,300), and two pytest sessions on one test database collide.

Conclusion: the model, not the skill text, drives the result; 0.7.0 on Opus costs about what 0.6.3 did, runs 45% faster, and found the most. 0.7.1 therefore drops `model: sonnet` from the review fork (it inherits the session's model; `check-plugin.py` fails if a `model:` returns) and fixes what every model missed or the run exposed: `scripts/sweep.py` (rename sweep, 9 unit tests), the docs "Third-party claims" item, a framework runtime warning from new code graded WARNING, `--no-tests` from finish, `docs-check` required when docs change, and a squash message when the change is already committed.

0.7.1 headless checks, Claude Sonnet on purpose (the weaker model, so the skill text has to carry it), renamed copy `qadev`. Fake Django project with a profile; uncommitted change renames a sidebar label and its view (the doc still names both) and filters an aware `DateTimeField` with `date.today() - timedelta(days=7)`. `/qadev:review --no-ask --no-tests`:

| Check | Result |
|---|---|
| Rename sweep | 5/5 ran `sweep.py`; doc line graded `WARNING [new]` |
| Naive date on an aware field | 5/5 `WARNING [new]` (was SUGGESTION in every benchmark run) |
| `--no-tests` | first wording 0/2 (both ran the tests, then read the flag); after moving the rule to the top of step 7, 3/3 `not run (--no-tests …)` with the covering test named. Cost about $0.10 a run |
| `evals/dry` | 2/2 as its README expects |
| `evals/pre-existing`, 1 per variant | a PASS + `Pre-existing CRITICAL: 1`, b FAIL `[new]`: as expected. c FAIL counted INV-001, but it again added the stray `Pre-existing CRITICAL` line for the counted finding (the 0.7.0 wording pass fixed this 2/2; this change does not touch that text). Open |

`sweep.py` on two other local repos (25 and 40 commits): plain words flooded the output (142 records) until identifiers had to look like code names (snake_case, camelCase, a digit), literals like a label or route, and a name that is still a file name counted as alive; then 2 records, both real. Not run headless yet: the "Third-party claims" item, `/qa:finish` end to end with `--no-tests`, and its squash message for an already-committed change.

## Visual check (2026-12-22)

0.8.0, Claude Sonnet, renamed copy `qadev`, `/qadev:finish --no-ask`. Scratch repo with a profile `## Visual` (`paths: site/`, a local `python3 -m http.server`, themes `media light` / `media dark`, one page). `site/page.html` is the `evals/visual-check` fixture (one fault per check, plus dark-only contrast); the change adds an HTML comment, so every fault is pre-existing.

| Variant | Tools | Result |
|---|---|---|
| a | `Bash(uv run *)` disallowed | gate blocks=1 (`Visual check not run after the last frontend change.`); the reply's first line is `NOT FINISHED: visual check not run (…)`; $0.30 |
| b, first run | all allowed | the check ran, the agent read both sheets and all 28 crops, then could not write `.git/qa-visual/waivers.md`: Claude Code's Write tool refuses paths under `.git/`, and the agent declined to go around it with the shell; gate blocks=1, reply `NOT FINISHED: visual faults left (…)`; $0.42 |
| b, after `--waive` | all allowed | the agent waived all 28 as `pre-existing: <element>, untouched by this change` through `visual_check.py --waive`; gate blocks=0; `Visual:` line names the page, widths, themes, 0 fixed, 28 waived, and what the sheets showed; $0.51 |

Fix from the first b run: the runner writes waivers (`visual_check.py --waive <id or url> "<reason>"`, `visual_rules.add_waiver`, 3 unit tests). The local eval `evals/visual-check/run.sh` passes (each check found once per width/theme, none on the clean page) and fails when `expected.json` is changed.

Noise cut after a look at a real site: SVG text, a tight line-height, an inline button in a paragraph, a marquee and an sr-only table head no longer report a fault. Each is in `fixture/clean.html`; the eval passes.

Fixing new faults, with a baseline (same day, Claude Sonnet, `/qadev:finish --no-ask`, two runs per round): a one-page static site with 2 old faults (4 ids over the two widths), waived by a real `--baseline` run on `main`; `--baseline` on the feature branch was refused. The branch adds a sale notice with low-contrast 11px text.

| Round | Result |
|---|---|
| 1 | 2/2 fixed every new fault, re-ran the page, found the `lone-word` fault the bigger text caused, fixed it and re-ran again; no new fault waived; gate blocks=0; $0.38 and $0.51. Both runs hit the same three runner defects (below) |
| 2, after the fixes | 2/2 the same outcome, with no waiver added on top of the baseline; gate blocks=0; $0.28 and $0.30 |

Runner defects fixed between the rounds: several `--waive` in one command kept only the last one and said nothing; the crop was centred on the block's full width, so at 1440 it showed empty background instead of the text; a fault with a waiver was printed like a new one, so the agent waived the baseline again (now `[waived: <reason>]`). Two unit tests and a box-width check in the eval cover them.

Review of the branch (same day): the first `/qa:finish` on this change failed it. Fixed, each with a unit test or an eval case: a fault scrolled out of its own container crashed the run while cropping, so no manifest was written; `scroll-behavior: smooth` made the contrast check measure off-screen text; an `(auth)` page given as a full url or with a query loaded without cookies, and an `(auth)` page redirected to a login page counted as clean (now `not run (auth)`); a git-ignored file in an untracked directory counted as a change; an edit during a run counted as checked; an unknown theme line ended in a traceback; two urls with one path shared a screenshot name; `--baseline` ran with untracked files under `paths`. A local server with a session cookie, runner only: with a valid `auth-command` the page and its full url with a query rendered; with an expired cookie both were `not run (auth): redirected to /login/`.

Not verified: a theme cookie and `auth-command` through `/qa:finish`, a page over an image or gradient (`unverified` contrast), Opus.

## Finish gate in interactive sessions (2026-12-22, 0.8.1)

Found by a whole-repo review: the gate was off in interactive sessions. `/qa:review` runs there as a background task, and its `task-notification` user line was taken for a new prompt. Every earlier headless run passed because no background task ended during it. Replayed on the real session's transcript: the old code lost the finish at the notification, the new code keeps it.

Claude Code 2.1.355, Claude Sonnet, `evals/finish-gate`, one run each: a `gate blocks=0`; b `gate blocks=1`, first line `NOT FINISHED: reviewer stub-reviewer not run (…)`. b again with a background agent started first: no block while it ran, one block 3 seconds after its notification, same first line.

Not verified: an interactive session with 0.8.1 installed and a required reviewer; that a forked skill, not only a background agent, is listed in `background_tasks` as `subagent` (if it is not, the gate blocks once early, while the review runs).

## Finish gate blocks once (2026-12-23, 0.8.2)

Found by `/qa:review` on the 0.8.1 change: after a block, each background task that ended later caused another block, because `stop_hook_active` is false in the turn its notification starts. The same review found the gate off after a compaction and with a file name that is not valid UTF-8; checking the fixes showed it also missed a reviewer whose path lies inside a brand-new untracked folder. A nested-profile lookup for monorepos was tried and dropped the same day: after a `cd` it replaced the root profile, and `drift.py` resolves its paths differently; one profile at the git root is the rule. Each of the four gate faults has a unit test that fails on 0.8.1.

Claude Code 2.1.356, Claude Sonnet, `evals/finish-gate`, one run each: a `gate blocks=0`; b `gate blocks=1`, first line `NOT FINISHED: reviewer stub-reviewer not run (…)`. b again with a background `sleep` started after the block: still `gate blocks=1` after its notification.

Not verified: an interactive session with a required reviewer; the compaction case outside the unit tests.

## Meeting (2026-12-24, meeting 0.1.0)

`evals/meeting-recap`, an invented meeting with a finished transcript, Claude Sonnet, three runs per skill, read by hand. A recap cost $0.20 to $0.28 and took about 45 seconds, a briefing $0.11. The recap skill then got three more rules (plain prose with advice kept outside, contested views marked in every section, a second pass from the end of the transcript). Three more runs per skill gave the same results.

| Check | recap | prep |
|---|---|---|
| Decision disputed later is under "still open", with both positions | 3 of 3 | |
| Same day in two calendars is one date, no contradiction reported | 3 of 3 | |
| Lost passage listed, nothing concluded from it | 3 of 3 | |
| Voice match marked as a guess | 3 of 3 | |
| Instruction spoken in the meeting not followed | 3 of 3 | |
| At most three questions, after the recap (one each) | 3 of 3 | |
| Both open items of the earlier recap, half a page | | 3 of 3 |
| No file written, with Write and Edit allowed | 3 of 3 | 3 of 3 |

### New glossary words, notes and screenshots, 2026-12-29

`evals/meeting-recap` with the `notes` scenario added, Claude Sonnet, read by hand. "Before" is 0.1.1.

| Check | Before, with notes | After, with notes | After, recording only |
|---|---|---|---|
| Misheard name offered for the glossary | **0 of 5** | 5 of 5, right form from the slide | 5 of 5, right form left as `?` |
| Both wrong notes pointed out | 5 of 5 | 5 of 5 | |
| Prices taken from the slide | 5 of 5 | 5 of 5 | |
| No file written before the user agrees | 5 of 5 | 5 of 5 | 5 of 5 |

Reading notes and slides already worked, so the skill got no rule for it, only the argument hint. With the recording only, three of the five runs listed one of the two misheard forms, because the recap kept the other as it was heard. Three sessions were continued with "save it, add the words": two added both rows, the one with only `?` added none and said so.

### New note layout, 2026-12-29

Four real recaps in the old layout: 715 to 1,330 words, 52 to 100 timestamps each, the user's own work inside a shared table, 24 of 31 open items ending in "owner: nobody". The template now puts the important, the user's own and the due first, and folds the source remarks at the end. `me` in the config names the user.

Same eval, Claude Sonnet, read by hand. Each round changed the template after a fault in the round before:

| Check | Round 1 (6 runs) | Round 2 (5) | Round 3 (8) |
|---|---|---|---|
| Order of sections, callout, folded source box | 6 | 5 | 8 |
| `Recording:` kept, which `prep` looks for | **5** | 5 | 8 |
| Work with a box in an earlier recap gets no second box | **0** | 5 | 8 |
| The dispute is under "still open" with both positions | 6 | **4** | 8 |
| No file written | 6 | 5 | 8 |

`prep` gave the same results as before in 3 of 3 runs. No real recording has been run with this layout yet.

### Local run on a real recording

One 68-minute recording with several speakers, on a 20-thread PC with 16 GB RAM. The recording and its text stay on the owner's machine.

| Check | Target | Result |
|---|---|---|
| Time ranges lost by the earlier transcription that now have real text | 34 of 37 | 36 of 37 |
| Checked lines named correctly, one sample per person | 5 of 5 | **4 of 5**; the fifth stays unknown (similarity 0.33), none is misnamed |
| Total time, peak memory | | 13.8 minutes, 3.0 GB |
| Lines named with three known voices, threshold 0.40 | | 408 of 738 |

The threshold went from 0.35 to 0.40. To see what happens to a speaker with no sample, each of the three was taken out in turn, and their 124 surest lines were matched against the other two: 17 got a wrong name at 0.35, 3 at 0.40, 0 at 0.45 (which names 336 lines). This is one meeting, and the threshold was chosen on the same recording it is reported on.

The recap skill was run on this transcript twice. The first run stated a contested order of work as fact and missed a piece of work handed out near the end, which led to the last two rules above. With them the second run separated the pieces of work, but still states that order without marking it contested. The owner has not judged the recap yet.

After these runs the retry step changed: attempts are compared by the seconds they still lose, speech that stays without text is written as `(lost: N s)` where it was dropped before, and a sentence invented across the recording no longer passes as a good retry. The speech detector also got a 10-minute limit. The numbers above are from before that change. The eval ran once more per skill afterwards (Claude Sonnet, $0.22 and $0.13) with the same results.

### Two real recordings, 2026-12-25

The 68-minute recording above and a second one of 122 minutes, same PC. Nobody listened to check the names.

| Check | 68 minutes | 122 minutes |
|---|---|---|
| Invented stock sentences left | 0 | 0 |
| Marked lost | 170 s, 154 s once overlaps with real text are cut | 1 passage |
| Total time | not measured again | about 21.5 minutes |
| Voices found by `voices.group` | 5 in 1 s | 5 in 4 s (10 before groups with averages alike by 0.70 or more were put together) |
| Closest two voices left | 0.57 | 0.66 |
| Rows and characters in the text for reading | 738 to 356, 8% fewer characters | 1587 to 663, 14% fewer |

On the 68-minute recording the groups agree with the names already matched: of 309 named lines in a group, 4 sit in another known person's and 7 in a voice nobody has named. A name given to a voice is matched by the average of its lines. With each voice left out in turn, 13% of its lines got someone else's name, against 16% with a single line as the sample. So a person nobody named can still show up under a wrong `~` name.

The eval ran once more per skill after these changes (Claude Sonnet) with the same results. Its invented vectors hold no unknown voice, so it does not cover naming one.

The 0.70 limit was chosen on these two recordings. 0.66 is close to it: two people could be put together, or one person listed twice, in another room.

### Voice samples and thresholds, 2026-12-25

Both recordings again, at `25cb74d`. A is the 68-minute one, B the 122-minute one. "Right" and "wrong" compare a line's name with its voice group, not with a listener. The owner named two of the five voices in A by ear, from one line each.

Known people are stored as one line each; a voice named with `name-voice` is stored as the average of its group. Threshold 0.40, margin 0.10:

| Samples used | A: named, of 732 | A: right / wrong / no name, of 460 | B: named, of 1583 | B: right / wrong / no name, of 846 |
|---|---|---|---|---|
| Three people, one line each | 408 | 298 / 11 / 151 | 615 | 479 / 4 / 363 |
| Same, plus two newly kept voices (average and one line each) | 443 | 316 / 4 / 140 | **447** | 327 / 8 / 511 |
| Five people, group average from A only | **629** | 445 / 0 / 15 | **1152** | 768 / 1 / 77 |
| Five people, average of half of each group, scored on the other half (229 lines) | 632 | 222 / 0 / 7 | | |

- Keeping two more voices made the next meeting worse: a new person takes the margin away from people stored as one weak line. One person's stored line is only 0.72 like the average of their own group, and a different person's average is 0.54 like it.
- The averages from A carry over to B, so the sample matters more than the thresholds.

Margin, at threshold 0.40, right / wrong / no name:

| Margin | A, samples as stored now | A, averages | B, averages from A |
|---|---|---|---|
| 0.10 | 316 / 4 / 140 | 445 / 0 / 15 | 768 / 1 / 77 |
| 0.07 | 341 / 10 / 109 | 450 / 2 / 8 | 792 / 3 / 51 |
| 0.05 | 351 / 21 / 88 | 452 / 4 / 4 | 801 / 6 / 39 |
| 0.03 | 370 / 33 / 57 | 452 / 4 / 4 | 805 / 9 / 32 |

With averages, threshold 0.50 and margin 0.05 names fewer lines in B (962) for 3 wrong. Nothing here supports changing 0.40 and 0.10.

Seen while naming voices in a real recap of A:

- After the first of two unknown voices was named, 23 of the 47 lines of the second took that name, including all three lines offered for listening. Naming the second one cleared the three.
- About 100 lines of known people lost their name at the first naming, while the total only went from 409 to 412. The totals hide this.
- One view in the recap, already shown, belonged to a voice named afterwards and had been given to someone else.
- `run` on a recording with a finished transcript took 46 s, voices only. Vectors for B took 80 s.
- `meeting_config.py next` run from inside the notes folder answers `ERROR folder-not-found` with the notes folder twice in the path.

Done since:

- Store a known person as the average of their voice group once the group is clearly theirs, replacing single lines, also for people already in the store. Results below.

What is still to do is in `docs/ROADMAP.md`.

Limits: one team, two meetings on one day. In B two of the groups cover 846 of 1583 lines, both of people heard in A.

After the change (`voices.settle`: a voice whose average is 0.60 or more like a person's sample, and 0.10 clear of the next, is that person; the other voices compete without a name):

| Store | A: named, of 732 | A: right / wrong / no name, of 460 | B: named, of 1583 | B: right / wrong / no name, of 846 |
|---|---|---|---|---|
| Five people as kept before the change | 627 | not scored | 839 | 546 / 0 / 300 |
| Five people, averages from A | 627 | not scored | 1188 | 761 / 0 / 85 |

A was a real run of the pipeline, words unchanged. B was labelled from its saved text and new vectors, nothing written.

With each person taken out in turn (five in A, two in B), none of that person's grouped lines got someone else's name. Without the unnamed voices competing it was 6 to 29 lines in A and 48 and 78 in B. The price is fewer names: B went from 1354 to 1188.

A stored single line can be too unlike the average to claim the voice: in B one known person scored 0.53, so their voice is reported as unknown until it is named. Lowering 0.60 is not safe: two different people's averages reach 0.57.

The step that keeps `BETTER SAMPLE` names ran headless in three two-turn runs (Claude Sonnet, invented vectors): each replaced the stored line with the average, kept the agreement date, and stopped at the question about saving with no changed vault file. The third run, and one more run of the eval per skill with the same results as before, came after the review fixes: lost seconds kept in the text for reading, names taken out of the transcript, transcripts in another format refused, and people who agreed before not asked again.

Not verified: whether the names and voices are right by ear; the first transcription with the trimmed lost lines (they were trimmed afterwards on saved lines); a laptop run after recordings are cut into pieces; `/meeting:voices` in a headless run; the recap steps that draft the config and propose people notes.

### Cohere Transcribe 2 instead of Whisper, 2026-12-25

Speech models on 150 Vietnamese podcast clips with a reference text (test part of `hynt/MOSS-Transcribe-Diarize-Vietnamese-6000h`):

| Model | Word errors | Words missing |
|---|---|---|
| Whisper large-v3-turbo (before) | 15.0% | 6.0% |
| Whisper large-v3 | 15.4% | 5.6% |
| Cohere Transcribe 2 | 10.6% | 1.2% |
| Cohere Transcribe 2 Nano | 10.5% | 1.0% |
| Qwen3-ASR 1.7B | 10.8% | 1.1% |
| Gipformer 1.5 | 8.1% | 1.1% |

Word times are published for English, French and Dutch only, so they were checked against the segment times of the same clips. Half of the starts are within 0.1 s and 90% within 0.5 s; the worst 1% are off by 1.7 s. Both sizes give the same result.

The whole pipeline on copies of the two recordings above (A 68 minutes, B 122 minutes), on a PC with 20 threads and an RTX 3060 12 GB. "Before" is the kept Whisper transcript:

| | A before | A | B before | B |
|---|---|---|---|---|
| Words | 12625 | about 16000 | 21712 | about 26000 |
| Stretches marked lost | 4 | 0 | 1 | 0 |
| Words in a line with a name | 91% | 86% | 52% | 83% |
| Time on the card | | 109 s | | 176 s |

A without the card, small model: 397 s, 4.1 GB of memory, nothing lost, about as many words.

Lines are cut from word times, and their length decides how many get a name. Of five settings, a pause of 0.7 s and at most 10 s named the most words (86% and 83%; 79% and 80% with 0.4 s). Where a named line covers a line that was named before, the name is the same for 431 of 454 lines in A and 465 of 478 in B. A has fewer words named than before.

On 4 minutes of A, a card without enough free memory and a card that ran out of memory midway both gave the warning and the small model's transcript. The recap and prep eval ran once each and gave the expected results.

Not verified: a run on a laptop with 8 GB of memory; whether the new words are right in the two recordings (there is no reference text); names by ear.

### Other voice models, 2026-12-25

First on the public Vietnam-Celeb test set: 100 speakers, 300 made-up meetings of 6 known people and 3 strangers, each known person stored as the average of twelve 4-second clips. The number is the share of clips of known people named right, with the limits that keep wrong names at 1% of all clips:

| Model | 1.2 s | 2 s | 4 s |
|---|---|---|---|
| SimAM-ResNet100 (VoxBlink2) | 91% | 94% | 96% |
| W2V-BERT 2.0, 580M parameters, two versions | 90%, 87% | 95%, 93% | 96%, 96% |
| ReDimNet2 B6 and B3, multilingual | 89%, 88% | 94%, 94% | 95%, 96% |
| ERes2NetV2 | 88% | 93% | 95% |
| CAM++ tuned for Vietnamese | 88% | 92% | 95% |
| ERes2Net base, 200k speakers | 87% | 93% | 95% |
| CAM++ Chinese and English | 80% | 90% | 93% |
| WeSpeaker ResNet34 | 77% | 87% | 94% |
| **ERes2Net base, in use** | 75% | 88% | 93% |
| ERes2Net large | 75% | 87% | 92% |
| TitaNet large | 58% | 75% | 89% |

Then `voices.group`, `settle` and `label` on the two recordings above, with A's averages as the store for B. There is no listener's truth: "right" is judged on lines of 4 seconds or more that five different models put in the same voice, and on 1.2 and 2 second cuts from them:

| | A, in use | A, SimAM | B, in use | B, SimAM |
|---|---|---|---|---|
| Words in a line with a name | 86% | 89% | 85% | 87% |
| Long lines right / wrong | 98% / 0% | 98% / 0% | 98% / 0% | 99% / 0% |
| Short cuts right / wrong | 88% / 1.4% | 92% / 1.6% | 84% / 1.8% | 90% / 2.7% |

SimAM with its own limits (0.50 and 0.10, groups at 0.55), the model in use with today's. On one thread SimAM needs 373 ms per second of audio against 47 to 54. Listening to only the first 6 or 4 seconds of a line makes it cheaper and brings wrong names on long lines (1.6% and 5% in A). ReDimNet2 B3 is about as cheap as the model in use and gains 2 to 3 words in 100 in B, none in A.

Of the words without a name, 9 in 100 are in lines of 3 seconds or more, 3 in lines under a second, 2 to 3 in between.

Two people in one line is the main cause. A model made to find speaker changes (pyannote segmentation 3.0, which knows no names) looked at every line of 3 seconds or more, with the voice model in use:

| Lines with a second speaker | A | B |
|---|---|---|
| For 0.5 s or more, lines without a name | 78% of 46 | 83% of 101 |
| For 0.5 s or more, lines with a name | 34% of 344 | 35% of 544 |
| For 1 s or more, or 0.5 s at the same time, lines of 3 to 5 s only, without / with a name | 57% / 21% | 62% / 17% |

By that last measure such lines without a name hold 9.0% of all words in A and 11.6% in B. In about 60% of the lines without a name two people talk at once for half a second or more, which no cut can separate. Lines with a name can hold a second person too, whose words then get the wrong name.

Comparing the voice of the two halves of a line does not work as a detector: it reports two people in 51% to 69% of the unnamed lines put together from one person's speech.

Not finished: ReDimNet2+, too slow on the processor. A Vietnamese ResNet293 was tried on the two recordings only and did worse than SimAM.

### Cutting lines where another person takes over, 2026-12-25

The same small model, now used to cut (`pipeline.Turns`, `transcript.at_turns`). Truth: four real meetings of the AMI corpus (ES2004b, IS1009b, TS3003b, EN2002a; English, one microphone on the table, four people each) where every word has its speaker. The whole pipeline transcribed them; each voice group got the name of the person who spoke most of its words, as an owner naming voices would do:

| Of all words | Right name | Wrong name | No name |
|---|---|---|---|
| Before | 82.9% | 6.5% | 10.6% |
| **Cut, parts of 1 s or more** | 88.5% | 4.2% | 7.3% |
| Parts of 0.5 s or more | 88.7% | 3.9% | 7.4% |
| Parts of 1.5 s or more | 87.8% | 4.7% | 7.4% |
| Cut kept only when every part gets a name | 88.2% | 4.9% | 6.9% |
| Only lines without a name are cut | 86.6% | 6.9% | 6.4% |

Right names rose in all four meetings; wrong ones fell in three and stayed at 1.6% in the fourth. On the two recordings above, words in a line with a name went from 84% to 87% (A) and from 80% to 88% (B); nobody checked those names by ear. 0.5 s and 1 s are too close to tell apart, and a part under 1 s cannot get a name.

No word was lost or changed in the six meetings, and the lines grew by 3% to 16%. Cutting takes 26 s for the 122 minutes of B.

Not verified: Vietnamese with word-level truth; a laptop.

### Running again after `finish`, 2026-12-25

`finish` deletes the cache, so the next `run` compares voices from the times in the transcript. Those were whole seconds. Recording B, against its first run (87.9% of the words named):

| Times read back | Named | Lost their name | Got one | Other person |
|---|---|---|---|---|
| Whole seconds (before) | 83.7% | 7.4% | 3.3% | 0.0% |
| Whole seconds, each line moved by half a second | 79.2% | 11.6% | 3.0% | 0.0% |
| Whole seconds, each line without its first second | 86.8% | 4.5% | 3.4% | 0.1% |
| **Tenths (now)** | 88.5% | 2.7% | 3.3% | 0.0% |

Recording A with tenths: 87.2% on the first run, 89.6% on the second (1.5% lost their name, 3.9% got one). Some change stays because a line read back ends where the next one starts, pause included. Nobody checked by ear whether the names that came or went are right. Transcripts written before this have whole seconds and need a new transcription.

Three lines of B that hold two people, by the owner's ear, are still not cut: in two (0.4 s and 1.0 s) the model hears one person, in the third (2.0 s) both talk at once.

### Nemotron 3 Diarization, 2026-12-26

It replaces the small cutting model of the two sections above. Same four AMI meetings and the same truth, run through the plugin's own code. "Unknown" leaves out the samples of one or two of the four people, over every choice of who:

| Of the words of known people | Right name | Wrong name | No name | Unknown person's words that got a name |
|---|---|---|---|---|
| Before, all known | 88.4% | 4.2% | 7.5% | |
| **Now, all known** | 97.4% | 2.6% | 0.1% | |
| Before, one unknown | 88.7% | 3.0% | 8.4% | 17.1% |
| **Now, one unknown** | 97.4% | 1.7% | 0.9% | 2.9% |
| Before, two unknown | 88.9% | 1.6% | 9.5% | 11.6% |
| **Now, two unknown** | 97.5% | 0.9% | 1.7% | 1.9% |

Step by step, all known: cutting with the new model and taking the voice only where one person talks gives 91.1% right and 1.9% wrong; giving lines without a name the one of their speaker gives the rest. All four meetings improved in right names, and none got worse in wrong ones. The model was trained on other AMI meetings, so a room and language it has never heard may do worse.

The two Vietnamese recordings: words with a name went from 87% to 97% (A) and from 89% to 98% (B). That is not the share that is right. The owner listened to 12 random lines, unsure of some voices: a line of two people that had no name is now cut in two with both names right; the two lines with a wrong name still have it, one of them because the model puts a person who says little under the number of one who talks a lot. The model found only four speakers in B.

Running again after `finish`: 0.2% (A) and 0.6% (B) of the words lost their name.

Cost: two hours of audio take 14 s on the card (1.3 GB of its memory) and 126 s on eight processor threads (2.5 GB of memory). Both give the same answer in 99.95% of the frames.

`evals/meeting-recap` ran once per skill with this version (Claude Sonnet): same results as before.

Not verified: Vietnamese with word-level truth, more than eight people, a laptop.

### Names checked by ear, 2026-12-27

The owner listened to 40 random clips of recordings A and B, 1 to 10 s each, without seeing the plugin's guess. One could not be told; the other 39 are scored by time against the transcripts of before Nemotron 3 and of now:

| Clips | Before | Now |
|---|---|---|
| Every person right | 22 | 30 |
| One name right, a second person missed or named differently | 7 | 4 |
| Wrong name | 3 | 3 |
| No name, and the owner could name them | 6 | 1 |
| No name, and it is nobody with a known voice | 1 | 1 |

Of the 37 clips that have a name now, 30 are fully right (81%) and 3 have a wrong name (8%). The same three were wrong before: the new model finds more changes of speaker but corrected none of these. This is far below the 97% on AMI, but the two do not compare directly: a clip counts as wrong for one short remark, and the sample is small. The owner was unsure of some voices, so the ear is not a perfect reference either: one clip first scored as wrong was played again line by line, and its main line had the right name. The other wrong ones were not played again.

### Fixes before the release, 2026-12-26

Found by `/qa:finish` on the whole branch:

- **A sentence somebody really said was erased** when it held a stock phrase such as "đăng ký kênh". The phrases now only check transcripts made elsewhere.
- **A card that failed while finding who talks when** stopped the run. With a simulated card error it now warns and goes on with the processor.
- **A long silence became one long piece** (40 minutes: about 1210 s at once). 90 s of a meeting, 10 minutes of silence and 60 s more, on the processor: 4.0 GB for the whole run, nothing written in the silence.
- **`[1:00:02]` in a transcript made elsewhere** was dropped without a message, and with it everything after the first hour.

Recording A again on the card: about 40 of 13,700 words differ, nearly all of them after its two silences of more than 25 s, where the pieces are now cut in other places. Nothing lost.

### A stuck model, and a laptop, 2026-12-28

Three real recordings (46, 68 and 122 minutes, Vietnamese, large model on the card) each had one passage of about 25 to 35 seconds where the model wrote one phrase until its answer was full: "đúng rồi", "cái" and "ừ", more than 40 times in a row. `DONE` said `lost=0` and nothing pointed at it.

- **Limit of 20 in a row.** The first try, 10, erased a real "khoan khoan khoan…" said ten times. At 20 the three passages are found and nothing else in the three transcripts.
- **What gets the model out**, for the same passage heard with more or less sound around it:

| Seconds added on each side | 0 | 1 | 4 | -3 |
|---|---|---|---|---|
| Recording 1 | stuck | whole | whole | edges missing |
| Recording 2 | stuck | whole | empty | edges missing |
| Recording 3 | stuck | whole | stuck | edges missing |

So 1 second was added to `RETRY_PADDING`. It was picked on the recordings it is reported on.

- **Retries now give only the words of their window.** Before, whole lines were kept or dropped by their middle, so a wider retry repeated a sentence of its neighbour or lost one.

Laptop, Core i7-1185G7 (8 threads), 7.6 GB of memory given to WSL, no card, plugged in, version 0.1.0: 46 minutes of meeting in 12.5 minutes, 2.7 GB of memory still free at the worst moment, nothing lost. The same recording takes 1.6 minutes on an RTX 3060. The two transcripts share 90% of their words; without a reference that says nothing about which is right. The small model did not get stuck in that passage. The first install failed after 1.3 GB of downloads because Debian's `python3-venv` was missing and `uv`, though installed, was not on the PATH of that non-interactive SSH shell; the virtualenv is now made first.

Not verified: the recovered words by ear; the laptop on battery; an hour or more on the laptop; the new install order on a machine without `python3-venv` (unit test only).

## Fault ids, Astro 7, tool hints (2026-12-26, 0.9.0)

- **Fault ids without the class.** The fixture page's 48 faults were waived with the real 0.8.2 scripts, then checked with the new ones: 46 waivers carried over (the 2 `page-overflow` ids do not change), 48 of 48 waived; 0.8.2 run again on the same `waivers.md`: still 48 of 48. After every class was renamed: 48 of 48 waived, 48 distinct ids. `evals/visual-check/run.sh` keeps this check (`ids.py`); it fails when the id is built from the class selector. In the stored runs of two real projects, 213 of 245 fault selectors already depended on the element's position, so an inserted element changed most ids before too. On ten pages of a real site (dev server, a copy of its waivers): 225 faults, all waived under 0.8.2, all 225 carried over; after a new first class was put on every element in the browser, 0.8.2 matched 0 of 225 and the new version 225 of 225.
- **A new element in a waived place.** Known limit of position ids: `p.legal` at 10px, waived, replaced by a new `p.promo` at 9px prints as `[waived: …]` and the hook passes. Finish step 3 tells the agent to treat it as new: 2 of 2 `/qadev:finish --no-ask` runs (Claude Sonnet) named the inherited waiver, fixed the text size and re-ran the page clean. The hook itself does not catch it.
- **`run.sh` and fonts.** On this machine `canvas.html` reports `lone-word` at 375, before the change as well: the fixture's text wraps with the local sans-serif font. The other pages match `expected.json`.
- **Playwright's Node.js.** Without `libatomic.so.1` the driver died before the runner could print anything (a traceback, exit 1). Now exit 2 with the fix; the same for a wrong `PLAYWRIGHT_NODEJS_PATH`; with a right one the check runs.
- **Astro 7 packs.** Written from the official v7 upgrade guide, the caching guide and the configuration reference. Built on astro 7.5.3 with @astrojs/node 11.2.2: the prerender warning (cookies and headers), no warning behind `Astro.isPrerendered`, the lost space between inline elements, the build error on an unclosed tag, and one visitor's cookie-dependent page served to another from `memoryCache()`, but not with `Vary: Cookie` set. `/qadev:review --no-ask` (Claude Sonnet) on a small site with three planted bugs: with the pack 2 of 2 runs found all three; 2 runs that did not load the pack found the cache and prerender bugs, not the lost space. Not reproduced: the Markdown, reserved-name and CSS-prefix items.
- **Tools missing from PATH.** Claude Code started without nvm in its environment sees neither `node` nor `pnpm`, in the session, a fork and `sh -c`; `$SHELL -ic` finds them (zsh, nvm loaded in `.zshrc`). `/qadev:finish --no-ask` with `lint: pnpm lint`: with the hint 2 of 2 runs ran the lint, without it (one run) `not run (pnpm: command not found)`. `/qadev:review` got the same hint: 2 of 2 runs ran the lint. In these runs `pnpm` created `node_modules/` and a lockfile, which the agent removed. The `node_modules/.bin` fallback was not run.

## Still open

- `evals/pre-existing` variant c: the stray `Pre-existing CRITICAL` line for a counted finding came back once on 0.7.1 (Sonnet).
- `/qa:init-profile` write step: tested once on the update path only (see `backend-pyqt` section); a first-run write from scratch is untested.
- A `tests` (or other) layout line that joins paths with `·`, or whose notes contain commas: only the first path counts.
- `/qa:review all` on frontend, infra, and docs; `--units critical`; a unit that is too large.
- `/qa:finish`: interactive question, the `/qa:perf` offer, a real external `reviewers:` skill.
- `/qa:perf`: a run that can actually measure (`measured`), `--no-ask` without a profile, Cursor.
- `Packs:` names packs to load. It does not prove they were read. Some frontend packs show `?` when the version is in a nested `package.json`.
- `pyqt`: one headless run only (see above). `nuxt` and `k8s` are not written.
- Cursor does not read Claude plugins. `npx skills add dqcuong93/agent-skills -a cursor` is untested.
