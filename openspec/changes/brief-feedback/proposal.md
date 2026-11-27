# brief-feedback: tick to-dos, mark a decision wrong

## Driver
Owner backlog N7 + monday-brief "not in this change" (2026-11-27): the Brief's to-dos are not tickable, and when
the model gets a decision wrong there is no way to say so. Measured: 1 of 8 checked decisions on `meeting-A`
was wrong (an explanation read as a decision), 1 borderline. Carry-over (`meeting-series`) needs the ticks.

## Today
`PATCH /api/outputs/{id}/items/{idx} {done}` works for `checklist` only and answers 409 otherwise
(`api/analyses.py:259-284`). Brief items carry `done` already (`schemas/brief.v1.json`, action_items). Decisions have
no feedback field.

## Decision
1. **Tick brief to-dos.** The same route accepts `kind = brief` and then patches `content.action_items[idx].done`
   (checklist keeps `content.items`). Any other kind stays 409.
2. **Mark a decision.** `PATCH /api/outputs/{id}/decisions/{idx} {"feedback": "right"|"wrong"|null}` (PATCH, because
   the security guard covers POST/PATCH/DELETE only). Only `brief` outputs (409 otherwise); 404 for a bad index; 422
   for another value. Stored as `content.decisions[idx].feedback` (absent = no feedback). `feedback` joins
   `schemas.CODE_FIELDS` and the stored brief schema (enum right/wrong).
3. **Page.** Brief to-dos are checkboxes (same save/revert behaviour as checklist). Each decision has two small
   buttons ✓ / ✗ (`aria-pressed`); pressing the active one clears it. A decision marked wrong is shown struck through
   and greyed with "marked wrong".
4. **Exports.** Markdown: to-dos `- [x]`/`- [ ]` from `done` (already); decisions marked wrong are left out of
   "Decided" and one line `_N decisions marked wrong are not shown._` is added.
5. **Compare.** `comparison.output_counts("brief")` gains `marked_wrong`.
6. **Out of scope:** using the marks to improve later write-ups (they are stored for evaluation only).

## Verification
Red first: API (brief tick, decision mark/clear, 404/409/422, cross-origin PATCH refused as for other PATCHes),
stored schema accepts `feedback`, model schema does not contain it, Markdown golden with one wrong decision,
compare count, JS tests for the buttons and the checkbox. Real (orchestrator): in the app, tick a to-do and mark a
decision wrong on `meeting-A`'s Brief, reload, both kept; Download .md omits the wrong one.

## Caveats
Marks live in the stored output; re-running the analysis creates a new output without them.

## Corrections after the independent audit (2026-11-27)
- **Existing test flips:** `tests/test_llm_api.py:266` asserts a brief item PATCH returns 409; it now returns 200
  (and 404 for a bad index). The 409 message at `api/analyses.py:274` becomes "only checklist and brief items can be
  ticked".
- **Clearing:** `{"feedback": null}` deletes the key (`content #- '{decisions,idx,feedback}'`), never stores JSON null.
- **Schema file:** `feedback` is added to `decisions.items.properties` in `schemas/brief.v1.json` (enum right/wrong)
  AND to `CODE_FIELDS`, so the model copy strips it and the stored copy accepts it.
- **Semantics:** `idx` is the index in the stored `decisions` array (the page keeps it on each rendered decision).
  A decision marked wrong is hidden in Markdown together with its "changed from" lines. `marked_wrong` counts every
  decision marked wrong (final or replaced). `decisions_final` in compare excludes decisions marked wrong.
