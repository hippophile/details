# meeting-series: what was left open last time

## Driver
Owner backlog S3 (2026-11-27): open questions and to-dos from the last meeting should show up at the next one.
Blocked until now on "which meetings belong together".

## Depends on
`brief-feedback` (to-do ticks decide what is still open).

## Decision
1. **Series = a free-text name on the recording.** Migration `0010_recording_series.sql`: `recording.series text`
   (NULL = none). `PATCH /api/recordings/{id}` accepts `series` (trimmed, NFC, 1–80 characters, no control
   characters; `null` or "" clears). `GET /api/recordings` returns it; `?series=<name>` filters (case-insensitive).
2. **Library.** A "Series" column; the row's Rename-style edit gets a Series field with a `<datalist>` of existing
   series names (from the list). Filter by clicking a series name.
3. **Carry-over is computed, never copied.** `GET /api/recordings/{id}/carry-over` → for the most recent other
   recording in the same series that started before this one (not deleted) and has a done brief: its title, date,
   recording id, and from its newest done brief output: to-dos with `done != true` and all open questions, each with
   `at_ms`, `output_id`, `idx`. `{previous: null}` when there is none. Rules in `services/series.py` (pure where
   possible).
4. **Page.** On the Brief tab, above Decided: "From last meeting — <title>, <date>" with the open to-dos (checkbox:
   ticking it PATCHes the *previous* output's item, so it disappears here and is done there) and open questions
   (▶ opens the previous recording at that time: `/analyse?rec=<id>&t=<ms>`; Analyse seeks to `t` on load).
   Hidden when `previous` is null.
5. **Markdown / email** of the current brief are unchanged (carry-over belongs to the page).

## Verification
Red first: migration test (tables/columns whitelists in `test_migrate.py` / `test_recording_migration.py` as the
speakers change did), PATCH validation, list filter, carry-over selection (newer recordings ignored, deleted ignored,
no brief → skip to null, done to-dos excluded), `?t=` seek, JS tests. Real (orchestrator): give two recordings one
series name, check the carry-over block in the browser.

## Caveats
Series names are typed by hand: "Weekly" and "weekly sync" are different series (filter is case-insensitive only).
Only the immediately previous meeting is carried, not a chain.

## Corrections after the independent audit (2026-11-27)
- **Migration tests:** `tests/test_migrate.py` (ignore lists at lines 16, 35, 47, 71) gain `"0010_*"`;
  `tests/test_recording_migration.py` column check gains `series`. 0010 is free.
- **PATCH:** `title` becomes optional; at least one of `title`/`series` is required; `{}` stays 422
  (`tests/test_library_edit.py:29-34` keeps passing). `services/library.py` `COLS` gains `series`;
  `tests/test_library_list.py:19` exact key set is updated.
- **Carry-over rule (one rule):** walk earlier recordings of the series newest first (ties: `created_at`, then
  `id`), skip those without a done brief, use the first that has one; none → `previous: null`.
- **Links point at the right transcript:** carry-over items carry `stt_run_id`; the link is
  `/analyse?rec=<id>&run=<stt_run_id>&t=<ms>`; `analyse.js` boot selects `run` when present (else `pickRun`) and
  seeks to `t` once the audio metadata is loaded.

## Follow-up from the browser check (orchestrator, 2026-11-27)
Carry-over API is correct (`ddd` in series with `meeting-A` → 4 open to-dos), but the block lives inside the
Brief tab, and the Write-up card is hidden when the recording has no write-up yet — exactly the "next meeting, before
its Brief" case. Fix: carry-over is its own card `#carryCard` directly after the Recording card, shown whenever
`previous` is not null, independent of any write-up; removed from the Brief tab. Test: page test for card position;
JS test that it renders with no analysis groups.
