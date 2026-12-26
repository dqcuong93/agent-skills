---
stacks: [python]
confirmed: 2026-12-23
plugin: 0.8.1
review-after-days: 180
---

# Project profile

## Layout

- backend: `git_conventions/`, `pyproject.toml`, `.pre-commit-hooks.yaml`, `plugins/qa/scripts/` (includes visual_checks.js, run in the page), `plugins/meeting/scripts/`, `plugins/meeting/data/`, `scripts/`
- frontend:
- infra: `.github/`, `.claude-plugin/`, `plugins/qa/.claude-plugin/`, `plugins/meeting/.claude-plugin/`
- docs: `README.md`, `CLAUDE.md`, `docs/`, `plugins/qa/skills/` (prompts that drive an agent), `plugins/meeting/skills/`, `plugins/qa/stack-signals.md`
- tests: `scripts/test_*.py`, `evals/` (fixture pages have faults on purpose)
- ignore: `LICENSE`, `.gitignore`

## Commands

- lint: `python3 scripts/check-plugin.py`; `uvx ruff@0.17.8 check .` (same version as `.github/workflows/validate.yml`)
- format-check:
- typecheck:
- test: `python3 -m unittest discover -s scripts -p 'test_*.py'`
- coverage:
- coverage-reports:
- docs-check: `python3 scripts/check-plugin.py`
- perf:
- extra: `claude plugin validate . --strict`; `claude plugin validate ./plugins/qa --strict`; `claude plugin validate ./plugins/meeting --strict`; `evals/visual-check/run.sh` (after a change to visual_check.py, visual_checks.js or visual_rules.py)

## Invariants

- INV-001: no project or client names, hosts, credentials or business rules in this public repo — enforced by `scripts/check-plugin.py` with the local `.banned-words` (not in CI) · README.md § Rules for this repo
- INV-002: `finish_gate.py` never traps a session: an error or missing input allows the stop, and it blocks once — enforced by `scripts/test_finish_gate.py` · `plugins/qa/scripts/finish_gate.py` docstring
- INV-003: hook scripts use the standard library only and run on Python 3.10+ — enforced by review only · `plugins/qa/scripts/finish_gate.py` docstring
- INV-004: `/qa:finish` never commits, pushes, tags or rewrites history — enforced by its `allowed-tools` and Hard rule · `plugins/qa/skills/finish/SKILL.md`
- INV-005: the `/qa:review` fork pins no `model:` — enforced by `scripts/check-plugin.py` · CLAUDE.md § Gotchas found while building
- INV-006: the install snippets pin the version in `plugin.json` — enforced by `scripts/check-plugin.py`
- INV-007: only `plugins/meeting/scripts/pipeline.py` imports speech packages, inside functions; every other meeting script is standard library only — enforced by CI running `scripts/test_meeting_*.py` without them
- INV-008: a voice sample is stored only with the date the person agreed, and removing a person always works — enforced by `scripts/test_meeting_voices.py`, `scripts/test_meeting_pipeline.py`
- INV-009: the words of an existing transcript are never changed, only names on its lines — enforced by `scripts/test_meeting_transcript.py`, `scripts/test_meeting_pipeline.py`

## Critical areas

- `plugins/qa/scripts/finish_gate.py`, `profile_rules.py`, `visual_rules.py` — the gate; a bug here switches it off without a word — INV-002, INV-003
- `plugins/qa/scripts/visual_check.py` — runs the profile's `auth-command` in a shell and handles session cookies
- `plugins/qa/skills/finish/SKILL.md` — edits the user's code — INV-004
- `git_conventions/` — runs on every commit and push of other repos
- `.claude-plugin/`, `plugins/qa/.claude-plugin/` — what an update delivers to users — INV-006

## Backend checks

- A change to a script that a hook or skill calls has a unit test in `scripts/`.
- Read the profile through `profile_rules.py`; no second parser.

## Infra checks

- `version` in `plugin.json` is bumped when a change should reach users.

## Docs checks

- A skill behaviour change has a real headless run recorded in `docs/acceptance.md`, with what stays unverified.
- `!` commands in a skill are single commands listed in its `allowed-tools`.
- Skill descriptions start with "Use when" and give triggers only.
- A rule goes in the layer file, the stack pack, or a project's profile, per README.md § Rules for this repo.

## Finish

- reviewers:
- commit-format: `<Summary>`, imperative, starts with a capital, at most 72 characters, no `type:` prefix, no final period, no AI attribution; body only for the why
- ticket-from-branch:

## Severity overrides

- CRITICAL: a finding that breaks INV-001 or INV-002

## Docs to keep in sync

- `/meeting:*` skills, the transcript format, what is downloaded — `docs/MEETING.md`
- profile format — `plugins/qa/skills/init-profile/profile-template.md`, `docs/USAGE.md` (§ The profile)
- `/qa:finish`, the gate, the visual check — `docs/USAGE.md` (§ Finish)
- `/qa:review` — `docs/USAGE.md` (§ Review)
- commit and branch rules — `README.md` (§ Git conventions hook)
- release — `README.md` (§ Status), `CLAUDE.md` (State, Layout, Open work)
- a new script or eval — `CLAUDE.md` (§ Layout, § Testing)
