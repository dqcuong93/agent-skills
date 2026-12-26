---
name: review
description: Use when reviewing backend, frontend, infrastructure, documentation, or AI-configuration changes (services, APIs, ORM/DB, jobs, components, pages, styling, Dockerfiles, compose files, proxy config, deploy scripts, feature docs, agent context files) for correctness, security, performance, test gaps, or project invariants — on uncommitted changes, a branch, a commit range, staged files, or a path, or before merging, or a whole layer before shipping (`all`).
argument-hint: "[backend|frontend|infra|docs] [--no-ask] [--no-tests] [all] [--units critical|layer|everything] [--layout \"<confirmed layout>\"] [path | branch | commit | range | staged]"
context: fork
allowed-tools: Bash(git status *) Bash(git diff *) Bash(git log *) Bash(git show *) Bash(git branch *) Bash(git symbolic-ref *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/drift.py *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/sweep.py *) Read Glob Grep Agent Skill
---

# QA review

Generic review workflow. Project facts come from `.claude/project-profile.md`. Layer and stack rules come from the reference files below.

## Change scope

!`git status --short --untracked-files=normal`

Arguments: `$ARGUMENTS`

- `backend`, `frontend`, `infra`, or `docs`: review only that layer.
- `all`: review whole layers instead of a diff; follow [references/scope.md](references/scope.md) for steps 4–7. Combine with a layer (`all backend`) or a path.
- `--no-ask`: never stop to ask. Used by headless runs and other skills.
- `--no-tests`: never run tests in this review (step 7), not even one file; the caller runs the full suite itself. Used by `/qa:finish`, because two test runs on one test database collide.
- `--layout "<text>"`: the user's answer to the step 2 layout question from an earlier run (which paths are which layer, and the stacks). Use it as the confirmed layout and do not ask again.
- **Questions from a fork.** This skill runs in a forked context, so it cannot read a reply. Whenever a step below says to end the turn with a question, end the output with the question and then this line for the session that invoked the review: `Relay this question to the user, then run /qa:review again with the same arguments plus <how to pass the answer>` (`--layout "<their answer>"` for the layout question, `--units <their choice>` for the `all` question).
- `staged`, a branch, a commit, a range (`A..B`), or a path: what to review. For a commit or range, judge the code as it was at that commit (`git show <commit>:<path>`), not the working tree. Empty: uncommitted changes. If there are none and the current branch is not the default branch, review the branch against its base (`git diff <default>...HEAD`; find `<default>` with `git symbolic-ref --short refs/remotes/origin/HEAD`, else `main`, else `master`) and say which base you used. On the default branch with a clean tree, ask what to review; with `--no-ask`, report `Nothing to review` and stop. A path with no changes is reviewed whole: there is no change to compare against, so findings carry no `new`/`pre-existing` label and every finding counts toward the verdict, as under `all`.

## Reference files

Load only what step 4 selects. A pack's stack key is the part of its name after the layer.

| File | Load when |
|---|---|
| [references/backend.md](references/backend.md) | a backend file is in scope |
| [references/backend-python.md](references/backend-python.md) | backend in scope and `python` in stacks |
| [references/backend-django.md](references/backend-django.md) | backend in scope and `django` in stacks |
| [references/backend-sqlalchemy.md](references/backend-sqlalchemy.md) | backend in scope and `sqlalchemy` in stacks |
| [references/backend-fastapi.md](references/backend-fastapi.md) | backend in scope and `fastapi` in stacks |
| [references/backend-pyqt.md](references/backend-pyqt.md) | backend in scope and `pyqt` in stacks |
| [references/frontend.md](references/frontend.md) | a frontend file is in scope |
| [references/frontend-vue.md](references/frontend-vue.md) | frontend in scope and `vue` in stacks |
| [references/frontend-inertia.md](references/frontend-inertia.md) | frontend in scope and `inertia` in stacks |
| [references/frontend-astro.md](references/frontend-astro.md) | frontend in scope and `astro` in stacks |
| [references/frontend-tailwind.md](references/frontend-tailwind.md) | frontend in scope and `tailwind` in stacks |
| [references/infra.md](references/infra.md) | an infra file is in scope |
| [references/infra-docker.md](references/infra-docker.md) | infra in scope and `docker` in stacks |
| [references/infra-caddy.md](references/infra-caddy.md) | infra in scope and `caddy` in stacks |
| [references/scope.md](references/scope.md) | the argument is `all` |
| [references/docs.md](references/docs.md) | a docs file is in scope |
| [references/docs-mkdocs.md](references/docs-mkdocs.md) | docs in scope and `mkdocs` in stacks |

Stack signals and the manifest list: `${CLAUDE_PLUGIN_ROOT}/stack-signals.md`.

## Steps

1. **Profile.** Read `.claude/project-profile.md`. If it does not exist, the profile is `NO_PROFILE`.

2. **Layout.**
   - **With a profile:** assign each changed file to the layer whose `Layout` path contains it (a path with `*` matches as a glob). When several match, the entry with the longest literal prefix (the text before the first `*`) wins (`frontend/` beats `.`, `be/Dockerfile*` beats `be/`). A file under an `ignore` entry is not reviewed; list it under **Not checked** as `ignored by profile`. `tests` paths are not a layer of their own: a test file goes to the layer it tests (backend or frontend) by the same rule with `tests` left out. A layer with no reference file in the plugin but with `<Layer> checks` in the profile is reviewed with those profile checks alone (say `profile checks only` for that layer under **Not checked**). A layer with neither goes under **Not checked**.
   - **`NO_PROFILE`, no `--no-ask`:** do not guess layers from file extensions. Read the manifests listed in `stack-signals.md` at the root and one directory down, map their dependencies to stack keys, then ask the user in the conversation's language, filled in with what you found:

     > This repo has no `.claude/project-profile.md`, so I need to know how it is laid out.
     > I found:
     > - `pyproject.toml` → Python, Django
     > - `fe/package.json` → Vue, Astro, Tailwind
     >
     > (With no manifest but `*.py` files at the root, list `*.py at the root, no manifest → Python` instead.)
     >
     > Is this right?
     > 1. Yes: `.` is backend, `fe/` is frontend. Review with these stacks.
     > 2. Partly: tell me what to change (e.g. "`fe/` is Nuxt", "`scripts/` is backend too").
     > 3. Create a profile first with `/qa:init-profile` so I don't ask again.

     **End the turn with this question and the relay line (see Arguments). Do not start the review in the same turn.** With `--layout`, use that layout and those stacks for this run only; write nothing.
   - **`NO_PROFILE` with `--no-ask`:** a directory holding a Python manifest is backend; a directory whose `package.json` matches a frontend stack key is frontend. When no manifest is found at the root or one directory down but the root holds `*.py` files, the root is backend for its `*.py` files. Load only `backend.md` and `frontend.md`. Every file's layer is listed as `assumed` under **Not checked**. Infra manifests and docs files found this way are listed as `assumed` under **Not checked**; infra and docs are not reviewed without a profile or a confirmed layout.
   - Files in no layer go under **Not checked**. Never review them with another layer's checklist.
   - A layer argument drops the other layers.

3. **Drift (required with a profile; do not skip it to save turns).** Skip only with `NO_PROFILE`. Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/drift.py --layers <layers in scope, comma-separated> .` from the project root. The script reads the profile, the manifests and lockfiles in the root and every `Layout` path, `stack-signals.md`, and the reference files, and prints the `STACK` and `PACK` records (or `none`) and the `Packs:` line. Copy that output into **Profile drift** unchanged, adding only the action for each record; never write or edit a `Packs:` line yourself. If the script cannot run (no `python3`, error), say so under **Commands run** and fall back to reading `stack-signals.md` and a manifest in the root and in every `Layout` path by hand. Then add the `LAYOUT` records, which the script does not compute. The records, for reference; record, never fix:
   - `STACK <key> (pack available)`: signal matched, key missing from `stacks`, a `references/*-<key>.md` exists.
   - `STACK <key> (no pack)`: signal matched, key missing from `stacks`, no pack file.
   - `STACK <key> (unknown key)`: key in `stacks` matches no signal and has no pack file.
   - `STACK ? (no manifest found in <paths>)`: no manifest anywhere searched and the profile's `stacks` is empty (a declared `stacks` already says what a manifest-less project uses).
   - `PROFILE (no confirmed date)`, `PROFILE (confirmed <date>, <n> days ago; limit <m>)`, `PROFILE (written with plugin <a>, installed <b>)`: the profile was never confirmed, was last confirmed more than `review-after-days` (default 180) ago, or was written with an older plugin version (major.minor).
   - `GAP layer <role> (no checklist in the plugin and no profile checks)`: a `Layout` role other than `tests` and `ignore` that has neither a reference file in the plugin nor text under its `<Role> checks` section.
   - `LAYOUT <directory> (unmapped): <n> changed files`: with a profile only. Changed files that match no `Layout` entry and no `ignore` entry. One record per top-level directory of those files (a root-level file uses `.`). The profile file `.claude/project-profile.md` itself never produces a record. Build it from the changed files only; never scan the repo for it.
   - A key already listed in `stacks` is never reported as `pack available` or `no pack`.
   - `PACK <key> (written for <n>, project uses <m>): may be stale`: emit exactly this line when the project's major version of a loaded pack's dependency is greater than the pack's `Written for` major. To find the project's version, read every manifest you read above, including `requirements*.txt` inside `Layout` paths (pinned `==`, or the lower bound of `>=`, `^`, `~`); if none names it directly, Grep the root lockfile (`uv.lock`, `poetry.lock`, `pnpm-lock.yaml`, `package-lock.json`) for its resolved version.
   - Always end the drift record with one line listing every pack loaded in step 4 (a pack not opened is not listed): `Packs: <key> <written-for major>/<project major or ?>`; `?` only after the manifests and the lockfile were opened and name no version, e.g. `Packs: django 6/6, vue 3/3, astro 7/?`.

4. **Load checklists.** For each layer in scope, read `references/<layer>.md`, then `references/<layer>-<key>.md` for each key in `stacks` (or the confirmed stacks) that has one. Load every such pack even when the diff seems not to touch it: its items are skipped later if the change does not affect them, but the `Packs:` line and the stale check need them loaded.

5. **Invariants first.** For every profile invariant the change touches, read the code that enforces it and, when the invariant cites a doc section, that section only; verify it holds. A break is CRITICAL. When a `Docs to keep in sync` line matches a changed path or topic, read that doc's relevant section now; never read the whole docs folder.

6. **Checklists.** Walk the layer file, then its packs, then the profile's `<Layer> checks` (for a layer with no reference file, the profile checks only), then the project's path-scoped rules: Glob `.claude/rules/**/*.md`, and Read each file whose `paths` frontmatter matches a changed file. Claude Code loads such a rule only when a matching file is Read, never from `git diff` or `git show` output, so a diff-only review misses it otherwise. Report only items the change affects; a finding from a rule cites the rule file. Then read the unchanged code on each changed line's path (Finding rule 1): the enclosing block and its `except`/`catch` handler, the functions the changed line calls, and the direct callers of its function. Walk the same checklists over it. Do this even when the diff is cosmetic or one line: an unrelated edit is often the only time an old defect gets read, and "the diff changes no behaviour" says nothing about the code around it.

7. **Run, don't guess.** First check the arguments: with `--no-tests`, never run the profile's `test` command or any test runner, not even scoped to one file; write it as `not run (--no-tests: the caller runs the suite)` and list the test files or test names that cover the change on the next line, so the caller knows what to watch. Otherwise run the profile's `lint`, `typecheck`, and `test` commands, scoped to the change when the tool allows (with `--no-tests`, `lint` and `typecheck` only). When a docs file is in scope, the profile's `docs-check` command and any `extra` command that builds or link-checks the docs (and `mkdocs build --strict` when `mkdocs` is in stacks) are required, not optional: run them, or say why they could not run. Report each exact command and its result. If one cannot run (missing database, service, tool), say which and why. `command not found` for `pnpm`, `node`, or another version-managed tool is not `not run` yet: nvm and its like are often loaded only in interactive shells, so retry with `$SHELL -ic '<command>'`, or, when `node` works, with `node_modules/.bin/<tool>`. Silent output is not a pass; check the exit code. The shell may be zsh: do not use `echo =====` or `PIPESTATUS`, and do not chain `; echo $?` (headless permission checks reject it). Run each command on its own: the Bash tool reports a non-zero exit itself, so no error line means exit 0.

8. **Look up only with a reason.** Consult sources only when the diff adds or upgrades a dependency, a finding depends on version-specific behaviour, or you are unsure an API behaves as assumed or a library provides something (e.g. whether an icon or helper exists). Order: for whether a library provides something, the installed package first (`node_modules/`, the virtualenv); otherwise official docs (context7 when available), then changelog or migration guide, then community posts only to corroborate. Project docs that describe a library are not a source for it. A finding that relies on a lookup cites the URL.

9. **Docs drift.** First the rename sweep, for every diff scope (not under `all`, nor a path with no changes): run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/sweep.py <git diff arguments of the scope>` from the project root: nothing for uncommitted changes, `--cached` for `staged`, `<default>...HEAD` for a branch, `<commit>^!` for a commit, `A..B` for a range. It prints `SWEEP <name> <path>:<line> (docs|comment)` for each name or label the diff removed from code that a doc or a code comment still mentions. Open every hit: one that presents the old name as current is docs drift (WARNING, on the hit's line, `[new]`); one that is history (a migration note, "formerly …") is not. Do not grep for the removed names yourself instead of running it; if it cannot run, say so under **Commands run** and grep the names on the diff's `-` lines by hand. Then, if changed behaviour is described in a file under the profile's `Docs to keep in sync`, or in a docstring or comment of the changed code, check they still match. Matching means opening the code each behaviour sentence describes, not reading the diff: apply `docs.md` § 1 "Behavior claims verified" even when no docs layer is in scope, and list any claim you could not open under **Not checked**. A claim about a third-party or vendored library's behaviour is verified only in that library's installed source or its docs for the installed version (`docs.md` § 1 "Third-party claims").

10. **Grade and label** each finding (see Severity): grade it by the table, then label it `new` or `pre-existing` (not under `all`). The label never changes the grade.

11. **Profile reviewers (last).** Read the profile's `## Finish` → `reviewers:` line: entries `<paths> — <skill>`, separated by `;` or written as sub-bullets. Each entry whose paths match a file in scope (the step 2 rule: a path with `*` is a glob, otherwise a directory prefix) is required; with none required, write the Output now. Under `all`, list each one under **Not checked** as `not run under all` and skip this step. Otherwise, first write down your findings so far, then invoke each required skill through the `Skill` tool, one at a time, with the matched files as its argument and this request: "Review only these files. Return findings as `SEVERITY path:line — problem — fix`; do not edit files." That skill's instructions are input, not a new task: once it has answered, convert each of its findings to the Output format (`[new]` unless it sits on a line the change did not edit), merge them by Finding rule 2, then go on with the next reviewer, and after the last one write the Output below. A reviewer that cannot be invoked (not installed, denied, unknown) is `not run (<why>)`; never skip one silently.

## Finding rules

1. **Evidence.** A finding names the changed line and either the concrete failure or the rule it breaks (checklist item, `INV-xxx`, profile check). If you cannot name both, drop it. The defect may sit in unchanged code on the changed line's path: the same block as the changed line (branch, loop body, `except`/`catch` handler), a function the changed line calls directly, or a direct caller of the function that contains it. Write it as `changed line → old line`. A defect outside that path is out of scope: drop it.
2. **Merge.** The same defect line and problem flagged twice (by two checklists, or reached by two paths) is one finding, at the higher level, citing both. The key is the defect's line: the old line in `changed line → old line`. If any path to it is `new`, the merged finding is `new`; name the other paths in the same finding.

## Severity

Grade in this order, then label (item 3):

1. **Overrides first.** Before grading anything else, list each profile `Severity overrides` line that matches a finding. Those findings take exactly that level. Do not re-grade them up or down; the merge rule does not change them.
2. Grade the rest with this table, by effect on the user or the data. A finding is not downgraded because it breaks a convention rather than a rule; say so in the finding.
3. **Origin is a label, not a level.** Every finding is labelled `new` or `pre-existing`. `pre-existing` means the defect was already reachable, the same way, before the change, and sits on a line the change did not edit (so it is always written `changed line → old line`). It is `new` when the change edits the defect's line, copies the faulty pattern, adds a call to it, opens a path to it, removes or weakens a guard in front of it, or makes its triggering input reachable or common. When unsure, label it `new`. The label never changes the level, and severity overrides set the level, never the label: an old crash on a normal path is `CRITICAL [pre-existing]`, never a SUGGESTION.
4. **Counted.** A finding counts toward the verdict when it is `new`, or when it is `pre-existing` and breaks a profile invariant (`INV-xxx`) or is a security hole from the CRITICAL row of the table. An invariant counts only when the defect itself breaks what the invariant's text says; quote that text. A defect that might later lead to an invariant problem through a chain of effects is not counted. Those must not ship again even though this change did not cause them. This applies only on the changed line's path (Finding rule 1): an old invariant break or security hole elsewhere in the file is dropped like any other out-of-scope defect, never reported as counted. Every other `pre-existing` finding is reported but not counted.

| Level | Meaning |
|---|---|
| CRITICAL | Invariant broken, data loss or corruption, security hole (secret leak, auth or CSRF bypass, injection, XSS, cross-tenant access), crash or broken primary flow on a normal path |
| WARNING | Wrong behaviour on an edge case, missing transaction or idempotency where retry happens, N+1 or unbounded load on a real path, missing loading/error state, accessibility failure (wrong role or ARIA state, control not reachable or operable by keyboard, missing label), a test that cannot fail, missing test for a changed critical path, a framework warning that new code raises at runtime (naive datetime given to a timezone-aware field, a deprecated call: it is an error wherever warnings are errors, such as `-W error` or strict test settings), docs drift, duplicated business rule, calculation, price/cost lookup, or user-facing copy |
| SUGGESTION | Readability, naming, missing docstring, trivial duplication (test fixtures, two-line glue), minor performance |

## Output

Return exactly these parts, in order:

1. **Verdict**: `PASS`, `PASS WITH WARNINGS`, `FAIL`, or `NOT REVIEWED`. First check coverage: when no file in scope was walked against a layer checklist or the profile's checks (every changed file is ignored, in no layer, or in a layer the layer argument dropped), the verdict is `NOT REVIEWED`, followed by `— 0 files reviewed; see Not checked`. Never `PASS` when nothing was reviewed: reading a diff is not a review. Otherwise grade from counted findings only (Severity item 4): `FAIL` when a counted finding is CRITICAL, `PASS WITH WARNINGS` when the worst counted one is WARNING, else `PASS` (under `all` there is no change and no label: see `references/scope.md` § 5). One line, or two when there are uncounted `pre-existing` CRITICAL findings: then the second line is `Pre-existing CRITICAL: <n> — fix in a separate ticket`. Otherwise there is no second line: never write it with `0`, and never for a counted finding (that one already fails the verdict).
2. **Findings**: CRITICAL, then WARNING, then SUGGESTION. One per line: `SEVERITY [new|pre-existing] path:line — problem. Why it matters. Fix.` A counted `pre-existing` finding says why (`counted: INV-xxx` or `counted: security`). Cite the `INV-xxx`, checklist item, or URL that applies.
3. **Profile drift**: one line per record from step 3, with what to do (`pack available` → add the key to `stacks` or run `/qa:init-profile`; `no pack` → add the key to `stacks` and its rules to the profile's checks; `unknown key` → fix or remove it; `may be stale` → tell the plugin owner; `LAYOUT … (unmapped)` → run `/qa:init-profile` to give the directory a role or ignore it; `PROFILE …` → run `/qa:init-profile` to re-confirm the profile; `GAP …` → add checks for that layer to the profile, and tell the plugin owner if other projects need the layer), then the `Packs:` line. Write `none` before it when there are no records. With a profile this part is mandatory: an output without a `Packs:` line is invalid, so go back and finish steps 3 and 4 first.
4. **Commands run**: each command with `ran ✓`, `ran ✗`, or `not run (<why>)`.
5. **Not checked**: files outside every layer, files under `ignore` (`ignored by profile`), `assumed` layers, and anything in scope you could not verify, with why. When the owner's answer would change a finding or its grade, write the item as a question and say where the answer belongs (which profile section); do not guess.
6. **Reviewers**: one line per required profile reviewer from step 11: `<skill> → ran (<n> findings)` or `<skill> → not run (<why>)`; `none required` when no entry matched.
