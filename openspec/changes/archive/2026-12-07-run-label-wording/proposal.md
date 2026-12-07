# run-label-wording: run labels a person can read

## Driver
Owner backlog N2 (2026-11-27): "2:12 · 7.0×" means nothing to a reader.

## Today
`services/stt_runs.run_label` → `#3 · Whisper large-v3 turbo · Auto · 2:12 · 7.0×` (`stt_runs.py:43`). Tests assert the
substrings `9.7 s` and `7.9×` (`test_stt_api.py:118`, `test_stt_storage.py:151`) and one exact string
(`test_stt_storage.py:157`).

## Decision
1. A done run's tail becomes `took <wall> · <rtf>× real time` (rtf one decimal, as today):
   `#3 · Whisper large-v3 turbo · Auto · took 2:12 · 7.0× real time`. Other statuses unchanged.
2. Same wording for analysis group labels (`api/analyses.py`, `Analysis #n · <model> · took 1:29`), no rtf there.
3. The exact-string test is updated; the substring tests keep passing unchanged.

## Verification
Red first: the exact label tests (run + analysis) with the new wording. Real: screenshot of the Runs card.

## Caveats
Labels are longer; the Transcript dropdown may wrap on narrow screens.
