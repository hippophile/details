# library-search-rows: find meetings by what was said, simpler rows

## Driver
Owner, 2026-12-07: a Library plan ("ok spec all"). Depends on `library-status-refresh`.

## Today (checked 2026-12-07)
Search is `title ILIKE`; Greek typed without accents finds nothing. 8 columns; the title is not clickable.
`transcript_segment` holds 8040 rows in the app database.

## Decision
1. SQL function `fold(text)` (IMMUTABLE): lower case, Greek accents and diaeresis removed with `translate`, `ς` → `σ`.
   No extension. New migration with the next free number (`ask-meeting` also names 0011: whoever lands second renumbers).
2. `q` matches the folded title, or (2+ characters) folded segment text of the recording's newest done run that is not
   a live preview. A transcript hit returns `hit: {text, start_ms, stt_run_id}` (the earliest matching segment).
3. Row, two lines. Line 1: title (a link to `/analyse?rec=`), then Play, Edit, Delete, and "Transcribe + Brief" only
   when there is no finished brief and nothing is running. Line 2: date, length, series chip, status.
   A hit adds a third line: the text and a link at its time (`&run=&t=`).
4. Removed from the page: Size, Runs, the Analyse button. The API keeps `size_bytes` and `runs_count`.
5. No people-count box in the Library (speaker labels stay on the Analyse page).

## Verification
Red first: fold cases (accents, capitals, diaeresis, final sigma), title and transcript search, `%`/`_` literal,
trash excluded, JS row rendering. Real: screenshot wide and 400 px, one search hit opening at its time.

## Caveats
A phrase split across two segments is not found. No index: a sequential scan, fine at this size, not measured at 10x.
Older runs are not searched.
