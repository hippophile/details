# library-status-refresh: real status per meeting, refresh without losing audio or edits

## Driver
Owner, 2026-12-07: a Library plan ("ok spec all"). These are its two bugs, shipped first.

## Today (checked in code 2026-12-07)
- `services/library.py` COLS derives status only from the latest `brief` analysis. During transcription or speaker
  detection the row says "none" and "Transcribe + Brief" stays enabled, so it can be started twice.
- `web/library/library.js` `render()` empties the table on every load; the 5 s poll stops playing audio and drops an
  open rename (whose `focusout` may also save half-typed text).

## Decision
1. Each list item gets `activity`: null, or `{step, state}` from the newest queued/running job of that recording
   (`stt` = transcribing, `diarize` = speakers, `analyse` = brief; state queued|running).
2. `POST /api/recordings/{id}/pipeline` answers 409 while that recording has such a job (guards two tabs too).
3. Row status logic moves to `web/library/status.js` (pure, node-tested).
4. `render()` updates rows by recording id: a row with an open player or rename is not rebuilt; only its status
   and buttons change. The page polls while any item has `activity`.

## Verification
Red first: API (activity per job kind, 409), JS (status text, keyed update keeps the audio element and the input).
Real: start a run on a test take, play another row's audio through two refreshes; screenshot.

## Caveats
A manual New run on the Analyse page is not blocked, only the one-click chain.
