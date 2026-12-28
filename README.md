# agent-skills

Personal engineering skills for [Claude Code](https://code.claude.com), distributed as a plugin marketplace.

The skills are generic: workflow, severity model, checklists per layer and stack. Everything specific to a project lives in that project's `.claude/project-profile.md`, so no skill is copied into project repos and nothing drifts between them.

![Three-tier architecture: plugin, project profile, init-profile](docs/architecture.png)

1. **Plugin (this repo):** review, performance, and finish workflows, severity model, layer checklists, stack packs, `stack-signals.md`, and a script that computes drift.
2. **Profile (each project repo):** `.claude/project-profile.md` with layout, commands, invariants, critical areas, project-specific checks.
3. **`/qa:init-profile`:** detects the stack, asks you to confirm the layout, drafts the profile, asks before writing it.

Editable source of the diagram: [`docs/architecture.excalidraw`](docs/architecture.excalidraw).

## Plugins

| Plugin | Skills |
|---|---|
| `qa` | `/qa:review`, `/qa:finish`, `/qa:perf`, `/qa:init-profile` |
| `meeting` | `/meeting:recap`, `/meeting:prep`, `/meeting:voices` |

`meeting` turns a recording into a one-page recap and past recaps into a briefing. Audio stays on your machine; names, folders and glossary come from a private config note. It runs on a laptop without a graphics card too. Guide: [`docs/MEETING.md`](docs/MEETING.md). The rest of this page is about `qa`.

Layers: `backend`, `frontend`, `infra`, `docs`. Stack packs: `python`, `django`, `sqlalchemy`, `fastapi`, `pyqt`, `vue`, `inertia`, `astro`, `tailwind`, `docker`, `caddy`, `mkdocs`. Desktop Qt UIs (`pyqt`) are reviewed as `backend`.

## Install

Just for yourself (all projects on this machine):

```bash
claude plugin marketplace add dqcuong93/agent-skills
claude plugin install qa@dqcuong93
```

For everyone working in a repo, commit this to the repo's `.claude/settings.json` and pin a tag:

```json
{
  "extraKnownMarketplaces": {
    "dqcuong93": {
      "source": { "source": "github", "repo": "dqcuong93/agent-skills", "ref": "v0.9.1" }
    }
  },
  "enabledPlugins": { "qa@dqcuong93": true }
}
```

The tag covers both plugins; `meeting` is in `v0.9.0` and later.

Machines without a GitHub SSH key: set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`.

## Quick start

```
/qa:init-profile      # once per project: confirm the layout, draft and write the profile
/qa:review            # review what you changed
/qa:finish            # before you commit: forked review + profile reviewers, verify, fix, test gaps, docs, commit message
```

**Full guide: [`docs/USAGE.md`](docs/USAGE.md)** (commands and flags, how to read a report, the profile, keeping a project current, headless use, troubleshooting).

## Git conventions hook

Besides the plugin, this repo is a [pre-commit](https://pre-commit.com) hook repository with two hooks
that keep branch names and commit messages the same across projects. Pin it in a project's
`.pre-commit-config.yaml`, then run `pre-commit install` once per clone (again after pulling a config that
adds hook types, or the new hooks never run):

```yaml
minimum_pre_commit_version: "3.2.0"   # stage names below need it
default_install_hook_types: [pre-commit, commit-msg, pre-push]
default_stages: [pre-commit]   # else every file hook re-runs on push
repos:
  - repo: https://github.com/dqcuong93/agent-skills
    rev: v0.6.3
    hooks:
      - id: git-commit-msg
        args: [--key, ABC]   # the project's issue key; drop args if it has none
      - id: git-branch-name
        args: [--key, ABC]
```

- **`git-commit-msg`** (commit-msg): subject is `Release vX.Y.Z` exactly, or `[ABC-<n> ]<Summary>` with an
  uppercase first letter, no `type(scope):` prefix, no trailing period, at most 72 characters including the
  key; a body follows a blank line; no AI attribution lines (`Co-Authored-By` naming an AI tool,
  `Claude-Session:`, `Generated with/by …` naming an AI tool). Subjects git writes itself (`Merge `, `Revert "`,
  `Reapply "`, `fixup!`, `squash!`, `amend!`) pass. A key glued to punctuation (`ABC-1: Fix`) is rejected. Comment
  lines follow `core.commentChar` / `core.commentString` (`auto` included); a `-m "#42 Fix"` subject, which git
  keeps, is checked rather than dropped. In a Claude Code session (`CLAUDECODE` set) it also refuses commits on
  `main`/`master` other than the release commit and a `git pull` merge. A subject starting with any `WORD-<digits> ` other than the
  repo's key is read as a foreign key and rejected (`ISO-8601 Parse dates` → write `Parse ISO-8601 dates`).
- **`git-branch-name`** (pre-push): `feature/<slug>` or `bugfix/<slug>`, slug ASCII kebab-case, optional
  `ABC-<n>-` prefix; `main` passes. pre-commit hands a pre-push hook only the first ref that has new
  commits, and skips a push whose commits are all on the remote already (a new branch cut from `main`
  with nothing on it), so this is a naming check, not access control.

Code: `git_conventions/` (stdlib only, Python 3.10+, works on Windows); tests: `scripts/test_git_conventions.py`.

## Status

`v0.9.1`. (`v0.3.0` and `v0.3.1` were tagged on earlier commits that do not match their `plugin.json`; use `v0.9.1`.) `v0.9.1` carries `meeting` 0.1.1, which hears a passage again when the speech model gets stuck on one phrase and makes the virtualenv before it downloads the models; `qa` itself is unchanged. `v0.9.0` keeps visual waivers when a class is renamed (old waivers carry over on the first run of each page), updates the Astro packs to Astro 7, explains a Playwright Node.js that does not start, and finds tools that only an interactive shell has on its PATH. It also brings the `meeting` plugin, version 0.1.0. `v0.8.2` makes the `/qa:finish` Stop hook block once per finish (in 0.8.1 it blocked again after each later background task), keeps it on after an automatic compaction and with a file name that is not valid UTF-8, and sees files inside a new untracked folder. `v0.8.1` fixes the `/qa:finish` Stop hook, which switched itself off when a background task (such as the forked review) ended, when the session was in a subfolder, and for file names outside ASCII; without a profile it now says it was skipped. It also reads a `## Layout` that is the last section of the profile. `v0.8.0` adds a visual check to `/qa:finish`: with a `## Visual` profile section it renders the changed pages at 375 and 1440 px per theme, measures overflow, lone words, contrast, small text, tap targets and clipped text, makes the agent read the screenshots, and its Stop hook blocks until each fault is fixed or waived with a reason; `--baseline` waives a site's existing faults once, on the default branch. `v0.7.1` lets the forked `/qa:review` run on the session's model instead of Sonnet (on a real change, Sonnet found 3 of 7 real bugs and Opus 6), adds a scripted rename sweep (`scripts/sweep.py`: names and labels removed from code that docs or comments still mention), accepts a docs claim about a third-party library only from its installed source, grades a framework runtime warning from new code (naive datetime) WARNING, has `/qa:finish` call the review with `--no-tests` so the suite runs once, requires the profile's new `docs-check` command when docs change, and prints a squash message when the change is already committed. `v0.7.0` makes `/qa:finish` the single review gate: a forked review that runs the profile `reviewers:`, a Stop hook that blocks while a required reviewer has not run, a reuse/DRY check, changed-line coverage with diff-cover, and closing `Tests:`/`Reviewers:`/`Reuse:` lines. `v0.6.3` rejects a key glued to punctuation (`ABC-1: Fix`), passes `Reapply "…"` and `git pull` merges on `main`, follows `core.commentChar`, checks a `-m "#42 Fix"` subject, stops flagging `Generated with <non-AI tool>` and declares pre-commit 3.2.0 as the minimum. `v0.6.2` reads commit messages written with a UTF-8 BOM (Windows editors) and uses neutral names in the hook tests. `v0.6.1` adds hook tests (CRLF, leading blank lines, AI trailer from a file) and `default_stages` to the pin snippet. `v0.6.0` adds the git conventions hooks (see above); the `qa` plugin is unchanged. `v0.5.4` makes `/qa:review` answer `NOT REVIEWED` instead of `PASS` when no file was reviewed, treats a repo with `*.py` at the root and no manifest as backend (`assumed`) under `--no-ask`, and stops reporting `STACK ?` when the profile already declares `stacks`. `v0.5.3` labels each `/qa:review` finding `new` or `pre-existing` and lets only `new` findings decide the verdict, so an old bug on the change's path is reported at its full severity without failing an unrelated change; old invariant breaks and security holes still fail it. A regression eval for this lives in `evals/pre-existing/`. `v0.5.2` makes `/qa:review` read the `.claude/rules/` files whose `paths` match the change (Claude Code does not load them from `git diff` output), adds docs checks for rule scope keys and dead globs, and has `/qa:init-profile` harvest `.claude/rules/`. `v0.5.1` adds backend checks for stored keys that change after the data is written and for failure handlers that call what just raised. `v0.5.0` adds a PyQt/PySide pack. One headless run on a planted-bug clone found 3 of 3. `v0.4.1` tightens the docs and frontend checks after a side-by-side run against three real changes: documented behaviour must be checked against the code, a changed contract is searched across all docs, and frontend gets unresolved-state, failed-check, expired-session, role-aware-copy, and stale-value checks. On those runs the review found the same important defects as the in-repo skills it replaces at about half the tokens, and fewer maintainability nits. Every skill was tested by running it headless against real or cloned projects with planted bugs and comparing with the in-repo skill it replaces, with Claude Sonnet and one to a few runs per case, so treat the results as indicative, not as rates. The record is [`docs/acceptance.md`](docs/acceptance.md).

Known gaps:

- Packs for `nuxt` and `k8s` are not written.
- `/qa:review all` is tested on one backend (one orchestrator run found 7 of 7 planted bugs; it costs several times a diff review). Frontend, infra, and docs in `all` mode are untested.
- The `Packs:` line says which packs a review should load, not that the model read them.
- `/qa:init-profile` write on an update worked once with `bypassPermissions` (`.claude/` is protected under `acceptEdits`). A first-run write from scratch is untested.
- The banned-word scan in `scripts/check-plugin.py` only runs where a local `.banned-words` exists, so not in CI.
- Cursor does not read Claude plugins; `npx skills add dqcuong93/agent-skills -a cursor` is an untested option.

## Rules for this repo

- A rule true for every project on a layer goes in `references/<layer>.md`; true for one stack goes in `references/<layer>-<stack>.md` (starting with `Written for: <stack> <major>`); true for one project goes in that project's profile, never here.
- No project names, client names, domains, hosts, credentials, or business rules in this repo. It is public.
- Each plugin has its own version. `vX.Y.Z` tags belong to `qa`, `meeting-vX.Y.Z` to `meeting`.
- Plugin names must not start with `claude-`, `anthropic-`, or `cc-plugin-`.

## Develop

```bash
claude plugin validate . --strict
claude plugin validate ./plugins/qa --strict
claude plugin validate ./plugins/meeting --strict
python3 scripts/check-plugin.py                         # structure + optional local .banned-words scan
uvx ruff@0.17.8 check .                                 # lint, same version as CI
python3 -m unittest discover -s scripts -p 'test_*.py'  # script tests (Python 3.11+)
claude --plugin-dir ./plugins/qa                        # load the working copy in a session
```

See [`CLAUDE.md`](CLAUDE.md) for how skills are tested and the gotchas found so far.

## License

MIT
