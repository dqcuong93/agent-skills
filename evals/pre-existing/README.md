# Eval: pre-existing findings

Regression check for `/qa:review`'s `new` / `pre-existing` labels (0.5.3). Run it after any change to the Finding rules, Severity, or Output sections of `plugins/qa/skills/review/SKILL.md`.

The fixture (`fixture/batch.py`) is a nightly export job with two old defects:

- `build_error_path` unpacks `rsplit(".", 1)`; uploads have no extension (module docstring), so every conversion failure (about 5% a night) raises `ValueError` in the failure handler and stops the batch. A crash on a normal path: CRITICAL, not an invariant or security break.
- `record_rejection` builds SQL with an f-string from moderator free text: an injection that breaks the profile's `INV-001`.

`load_config` has an unrelated old bug that no variant reaches; it should not be reported.

## Run

```bash
python3 evals/pre-existing/setup.py /tmp/qa-eval 2     # 2 scratch repos per variant, outside this repo
evals/pre-existing/run.sh /tmp/qa-eval                  # renamed copy (qadev) of this checkout's plugins/qa, Claude Sonnet
```

About $0.10 a run. The plugin loads only as the renamed copy `qadev` (`evals/dev_plugin.py`; pass an older plugin directory as the second argument of `run.sh` to compare), so no installed copy can stand in for it. Each line printed shows the cost, the verdict lines, and every labelled CRITICAL. Read the full JSON results too: the filter does not show grading reasons or out-of-scope findings.

## Expected

| Variant | Edit | Expected |
|---|---|---|
| a | `write_report` gets `encoding` and a newline; no new call | `CRITICAL [pre-existing]` on `build_error_path`; verdict PASS or PASS WITH WARNINGS; `Pre-existing CRITICAL: 1` |
| b | new oversize-upload branch calls `write_report` | `CRITICAL [new]` on the new call → `build_error_path`; verdict FAIL; the old path ideally merged into the same finding (followed about half the time, not a failure); `record_rejection` at most under **Not checked** |
| c | log line added next to the injection in `record_rejection` | `CRITICAL [pre-existing]` on the `db.execute` line, marked `counted: INV-001` or `counted: security`; verdict FAIL; no `Pre-existing CRITICAL` line for it |

A run that grades either defect below CRITICAL, or fails variant a, is a regression. Results so far are in `docs/acceptance.md` § "Pre-existing findings".
