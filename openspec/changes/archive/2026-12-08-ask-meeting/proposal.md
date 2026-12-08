# ask-meeting: ask a question, get an answer with ▶ moments

## Driver
Owner backlog S2 (2026-11-27): after 3 hours, "what did Sam say about the timeline?" should not mean scrolling.

## Design choice (decided here)
Retrieval over **one recording's** transcript, in Python, with BM25 over overlapping ~60 s windows of segments,
using `quotes.norm` for tokens. Why not pgvector/embeddings now: no embedding model is installed, Greek-English mixed
text with ASR errors favours exact-term matching, and a 3 h meeting is ~3,000 segments, small enough to score in
memory per question. Common practice for RAG over noisy transcripts is hybrid (lexical + vectors); vectors are a
later change if BM25 misses paraphrased questions (measure first). Postgres FTS was considered; its Greek config
does not handle Whisper's accent/spelling noise as well as `norm`.

## Decision
1. **Retrieval (`llm/ask.py`, pure):** windows of consecutive segments of about `[ask] window_s = 60` with 50%
   overlap; BM25 (k1 1.2, b 0.75) of the normalised question tokens; top `[ask] top_k = 6` windows, merged when they
   overlap, in time order, each line prefixed `[mm:ss]`.
2. **Answer call:** one LM Studio call with a code-held prompt (not a versioned template): answer only from the given
   excerpts, in the question's language, JSON `{answer, quotes:[{quote}], found: bool}`; `found=false` with a short
   "not in the recording" answer is allowed. Validated, one retry. Quotes verified and located like write-ups
   (`at_ms`).
3. **Storage:** migration `0012_question.sql`: `question(id, recording_id, stt_run_id, model_id, text, answer jsonb,
   status, error, wall_ms, tokens_in, tokens_out, created_at)`; rows cascade with the recording.
4. **API:** `POST /api/stt-runs/{id}/questions {text, model_id}` (1–500 characters) → 202 `{question_id, job_id}`;
   job kind `ask`: `lm_load → ask → lm_unload`. `GET /api/recordings/{id}/questions` newest first.
5. **Page:** an "Ask" card under the write-up: text box + model select + Ask; answer with each quote as ▶ mm:ss;
   "Not found in this recording." when `found=false`; past questions listed (collapsed).

## Verification
Red first: BM25 ranking on a fixture (Greek with accents, English term, misspelling), window merge, prompt size
bound, answer validation, quotes located, migration whitelist tests, API, JS. Real (orchestrator): on
`meeting-A` ask 5 questions whose answers I know from the transcript (e.g. "what did we decide about X?",
"who owns Y?") and 1 whose answer is not there; report hits and misses.

## Caveats
Single recording only. Each question loads the model (seconds to a minute) unless it is already loaded. Answers can
still be wrong even with found quotes.

## Corrections after the independent audit (2026-11-27)
- Migration is `0012_question.sql` (after `meeting-series`' 0010); `tests/test_migrate.py` ignore lists gain
  `"0012_*"` and `test_recording_migration.py`'s table allow-list gains `question`.
- `details.runner.steps_ask` is added to `STEP_MODULES`; it has its own `bind(pool, settings)` wired like the others.
- The `ask` job carries `model_id` in its job params so the analyse unload guard sees a queued same-model job.
- The answer JSON keeps `{answer, found, quotes:[{quote}]}` so `quotes.verify`/`quotes.locate` work on it unchanged.

## Refresh 2026-12-08 (these override anything above)
- Migration is `0012_question.sql` (`0011_fold` exists); migration test whitelists gain `0012_*`.
- Speakers: when the transcript run has a finished speaker run, excerpt lines carry the speaker's name (the user's
  name for it, else the raw label), reusing `services/diarization.labelled_lines`, so "what did X say" can work.
  Practice: speaker-turn chunks with timestamps (arxiv.org/pdf/2608.24048, dzone.com/articles/meeting-audio-rag-foundry).
  Quotes are verified and located against the label-free transcript text.
- Word forms: Greek and English are inflected and plain BM25 would miss "popups" vs "popup". Tokens are
  `quotes.norm` words cut to their first 5 characters (our assumption, no study found for Greek; covered by tests).
- Embeddings / hybrid search stay out until real questions show misses.
- `ask` jobs do not block "Transcribe + Brief" and are not shown as work on Library rows.
- Real check: the user's recordings stay out of tests, specs and commits; report hits and misses only.

## Real check 2026-12-08 (partial; change stays open)
Six questions on one 2 h meeting with gemma-12b. First run: the common-word rule dropped topic words. After the fix:
4 of 6 right. Misses: an English question whose answer was said in Greek (word search cannot cross languages), and one
where the right lines were sent and the model said "not found". Three right answers had no quote; the code now rejects
that and retries. That last version is **not yet run on a real model** (not enough free memory).

## Rerun 2026-12-08 on the latest code (gemma-12b, 28-48 s each)
The six questions again: three answered with found quotes (one of the three answers is muddled), one "not found"
correct, one weak (an English question whose answer was said in Greek), one where the model gave no quote twice.
That last case failed the job; it now ends as "the model could not point to a line". Closed as a usable first version
with these limits.
