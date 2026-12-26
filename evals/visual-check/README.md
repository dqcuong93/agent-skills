# visual-check eval

Checks that `plugins/qa/scripts/visual_check.py` reports exactly one fault per check on
`fixture/page.html` (plus the dark-only contrast fault under `dark`, and `page-overflow` only at 375)
and nothing on `fixture/clean.html` (oklch colours, a native checkbox, spaced links, a caption over an image, a disabled button, carousel slides, a marquee, a hidden menu, an sr-only table head, SVG text, a tight-leading heading, an inline button in a paragraph, smooth scrolling with a caption over an image below the fold) or `fixture/canvas.html` (no colours set, browser canvas in dark). Local only: it needs `uv` and Playwright's Chromium, which CI does
not install.

```sh
evals/visual-check/run.sh
```

Prints `eval: pass`, or each page/width/theme whose checks differ from `expected.json`. Then `ids.py` writes waivers with the
ids of 0.8.2, runs the page again, renames every class and runs it a third time: `eval ids: pass` twice means every waiver still counts
and no two faults share an id.
