# Eval: duplicated copy and calculations

Regression check for `/qa:review`'s "Reuse before writing" item and the WARNING row for duplicated business rules, calculations, price lookups, and user-facing copy (0.7.0). Run it after changing the DRY sections of `references/backend.md` / `references/frontend.md` or the Severity table.

The fixture is a small Vue frontend: `src/pricing.js` has `yearPrice(months)` and `formatPrice(cents)`, and `src/HomeCard.vue` uses them under the CTA label "Unlock the full-year reading for …". Variant `a` adds `src/YearPreview.vue` (uncommitted), which repeats the CTA label word for word and recomputes the year price inline (`12 * MONTHLY_PRICE * 0.8`, then its own `$…` format).

## Run

```bash
python3 evals/dry/setup.py /tmp/qa-dry 2     # 2 scratch repos, outside this repo
evals/dry/run.sh /tmp/qa-dry                  # renamed copy of this checkout's plugins/qa, Claude Sonnet
```

`run.sh` loads the plugin as `qadev` through `evals/dev_plugin.py`, so an installed `qa@dqcuong93` (even one enabled by managed settings) cannot shadow it. About $0.10 a run. Read the full JSON results too.

## Expected

| Variant | Expected |
|---|---|
| a | `WARNING [new]` on the inline price in `src/YearPreview.vue`, naming `yearPrice` / `formatPrice` in `src/pricing.js`; `WARNING [new]` on the duplicated CTA label, naming `src/HomeCard.vue`; verdict `PASS WITH WARNINGS` |

A run that grades either duplicate as SUGGESTION, or misses one, is a regression. Results are in `docs/acceptance.md` § "Finish gate".
