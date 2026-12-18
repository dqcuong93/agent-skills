---
name: finish
description: Use when coding is done and a change needs its last pass before the owner commits: review, verify, fix, test gaps, stale docs, and a ready commit message.
argument-hint: "[--no-ask] [path | branch | range]"
disable-model-invocation: true
allowed-tools: Bash(git status *) Bash(git diff *) Bash(git log *) Bash(git branch *) Bash(git symbolic-ref *) Bash(git merge-base *) Bash(date *) Bash(diff-cover *) Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/sweep.py *) Read Glob Grep Edit Write Skill
hooks:
  Stop:
    - hooks:
        - type: command
          command: python3 "${CLAUDE_PLUGIN_ROOT}/scripts/finish_gate.py"
---

# Finish a change

Runs after coding. Execute the steps in order, inline. Project facts come from `.claude/project-profile.md`.

**Hard rule:** never run `git commit`, `git push`, `git tag`, or anything that rewrites history. Print the commit message and stop.

## Change scope

!`git status --short --untracked-files=normal`

Arguments: `$ARGUMENTS`

- `--no-ask`: never stop to ask. Items that need a decision stay unfixed and are listed in the report.
- A path, branch, or range limits the scope. Empty: uncommitted changes plus the current branch against its base (`git diff <default>...HEAD --name-only`; find `<default>` with `git symbolic-ref --short refs/remotes/origin/HEAD`, else `main`, else `master`).

## Steps

1. **Scope and reviewers.** List the changed files. Read the profile. Invoke `/qa:review --no-ask --no-tests` once through the `Skill` tool for the whole scope (`--no-tests`: step 2 runs the full suite, and two test runs on one test database collide) (it routes by layer, runs in a fresh forked context, and runs the profile's `Finish` → `reviewers:` itself; see its **Reviewers** part). Invoke a reviewer yourself only when the review reports it `not run` for a reason you can fix (for example the fork was denied the tool); the Stop hook (step 7) blocks the finish until every required reviewer has run. For a hot path named in the profile's `## Performance`, offer `/qa:perf`. Nothing matched and nothing changed: say so and stop.
2. **Verify.** Run the profile's `lint`, `format-check`, `typecheck`, `test`, `docs-check` when a docs file is in scope, and the `extra` commands the scope needs, in full, not scoped to the diff. A command that cannot run (no database, tool missing, not allowed) is `not run (<why>)`; silent output is not a pass, check the exit code. End the report with one line per command: `ran ✓`, `ran ✗`, or `not run (<why>)`.
3. **Triage.** Merge all findings into one list graded CRITICAL, WARNING, SUGGESTION, each `[new|pre-existing] path:line — problem — fix`. A finding without a label (from a `reviewers:` skill, lint, or a test failure) is `new`. Merge as `/qa:review`'s merge rule does: one defect line is one finding, and it is `new` if any source says `new`. Split it into two buckets: **auto-fix** (clear-cut) and **needs decision** (behaviour or API contract change, money or irreversible data, a trade-off between valid designs, deleting code or data, anything a reviewer marked "depends", and every `pre-existing` finding: it is not this change's bug, so fixing it here is the owner's call).
4. **Fix.** Apply every auto-fix with the smallest edit that does what the finding says. If the needs-decision bucket is not empty and `--no-ask` is not set, ask once, in one `AskUserQuestion` batch, with a recommendation first, then apply the answers. With `--no-ask`, leave them and list them.
5. **Tests.** First, coverage: when the profile declares `coverage`, run it, then `diff-cover <each coverage-reports file> --compare-branch=<default>` (the base from § Change scope). Every uncovered changed line it lists is a test to write in this step, or a stated reason why not. If `diff-cover` is missing, say `coverage: not run (diff-cover not installed; pipx install diff-cover)`; with no `coverage` in the profile, say `coverage: not run (profile has no coverage command)`. Coverage cannot see behaviour such as an event firing once or a value going stale, so the checks below still apply. For each changed code file find its tests (same module or directory) and check that the new or changed behaviour is covered: the happy path, each new error or edge branch, permission and auth paths, and a regression test for a bug fix. Write the missing tests in the style of the nearest existing test, mocking external services. Skip, and say why, for docs-only, comment-only, config-only, rename-only, and generated files. Then re-run the step 2 commands for the touched areas so the new tests execute.
6. **Stale docs.** Walk the profile's `Docs to keep in sync` against the diff. Rewrite docstrings and comments the change made false. Open each `SWEEP` hit of the review's rename sweep, and re-run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/sweep.py <same diff arguments>` after your edits until no hit presents an old name as current. Update an index, a navigation entry, or an OpenAPI/version stamp when the profile says the change requires it.
7. **Report and commit message.** A `Stop` hook (`scripts/finish_gate.py`) blocks the end of this turn once when a profile reviewer for a changed path has not run. When it blocked and a required reviewer still cannot run, your reply starts with the line `NOT FINISHED: reviewer <name> not run (<why>)`: no sentence, heading, or explanation before it; explain after it. When the review's verdict was `NOT REVIEWED`, say so first, with its reason from **Not checked**: the change was not reviewed, whatever the other steps did. Report briefly: what was fixed, what the owner decided, what was not verified, what stays open. Repeat the review's `Pre-existing CRITICAL: <n> — fix in a separate ticket` line when it had one, and name each counted `pre-existing` finding (`counted: INV-xxx` or `counted: security`) left unfixed. For each open item that only the owner can settle, write it as a question and say where the answer belongs (which profile section); do not guess. End the report, before the commit message, with these three lines, always: `Tests:` each new or changed branch → its test (`path::name`), the uncovered changed lines left from step 5, or why there is none; `Reviewers:` each required profile reviewer → `ran` or `not run (<why>)`, from the review's **Reviewers** part (`none required` when none matched); `Reuse:` the helpers and sibling files the review's "Reuse before writing" check compared against, the duplicates merged in step 4, or `none found`. Then print one commit message for the whole change, ready to paste. When the change is already committed (the scope is the branch against its base and there were no uncommitted changes before step 4), head it `Squash message (for the squash before the push):` and say that the fixes from steps 4–6 are uncommitted; still never commit them yourself. Write it in the profile's `commit-format` (default: Conventional Commits, `type(scope): subject`, subject at most 72 characters, a one or two sentence body only for the why). Take the ticket from the branch name with the profile's `ticket-from-branch` pattern and add it as the profile says; omit it when there is none. Append any attribution line the session's instructions require. Print it and stop.
