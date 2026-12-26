# Roadmap

Planned work and known debt, in order. Older open items are still in `CLAUDE.md` § Open work.

## Meeting

- [ ] **Run it on a laptop** with 8 GB of memory and no card: install, one short recording, then an hour. Never done.
- [ ] Offer all unknown voices before trusting any new name, and check every name in the recap against the refreshed transcript after naming.
- [ ] Say which recording the listening times belong to. With two recordings on one day the owner had to ask.
- [ ] Ask about agreement once for the whole group, and not again for people of the same meetings.
- [ ] Find the vault from any folder inside it.
- [ ] Measure the names on Vietnamese speech: the owner has judged 12 of 40 clips by ear.

## Visual check waivers

Background: since the change after 0.8.2 a fault id is the element's place on the page. Old waivers are carried over by an appended line, `` `<new id>` — <reason> [was `<old id>`] ``, and nothing is ever removed from `waivers.md`.

- [ ] **`--baseline` refreshes instead of only appending.** On a clean default branch, drop the `baseline …` lines of the pages in this run and write them again from the faults that still exist. Keep waivers written by hand and pages that were not run. A waiver line holds only an id today, so it needs the page too (or a lookup in the stored runs).
  - Why: the waiver of a fixed fault stays forever, and a later fault in the same place is let through. It also clears the old ids.
  - Not on every run: `waivers.md` is shared by all branches and worktrees, so a fault fixed on one branch can still exist on another.
- [ ] **Remove the support for the ids of 0.8.2 and older**, one release after the refresh ships: `legacy_id`, `carry_waivers`, the `[was …]` parsing, and `ids.py old`. The release note says to run `--baseline` again when updating straight from 0.8.2.
- [ ] **Waivers in the repository, shared by machines and visible in review.** Blocked: results still depend on the machine's fonts and seed data, so the check has to run in a fixed environment (a container) first.

## Known limits and debt

- [ ] **A replaced element inherits the waiver.** A new element with the same kind of fault in the exact place of a waived one passes the Stop hook. Only finish step 3 tells the agent to treat it as new. Storing the element's text with the waiver would catch it, but every copy edit and dynamic text would then need a new waiver (decided against on 2026-12-26).
- [ ] **`evals/visual-check/fixture/canvas.html` depends on the local font.** At 375 its line wraps on some machines and reports `lone-word`, so `run.sh` exits 1 with nothing broken. Shorten the text or make it wrap the same everywhere.
