# one-click-brief: transcript and Brief from one button (and optionally automatically)

## Driver
Owner memory 2026-11-17 ("Analyse: no write-up after transcript"): the owner expected the write-up to happen by
itself after the transcript; today it needs two manual starts and a model choice.

## Today
STT: `services/stt_runs.start_run` enqueues job kind `stt` with one step `stt_transcribe`. Analysis:
`api/analyses.start_analysis` inserts analysis_run rows and enqueues `lm_load → analyse → lm_unload`. Steps receive
a context without the job service; `app[JOBS]` holds it (`app.py:147`).

## Decision
1. **Settings `[pipeline]`** (env `DETAILS_PIPELINE_<KEY>`): `stt_model = "whisper-large"`, `also = "en,de"`,
   `llm_model = "gemma-12b"`, `kinds = "brief"`, `on_new = false`. Startup fails if a model id is unknown or of the
   wrong kind, or a kind is unknown.
2. **Chained, not merged.** `POST /api/recordings/{id}/pipeline` (optional overrides `stt_model`, `also`,
   `llm_model`, `kinds`) starts an STT run exactly like the New run card, with `settings.then = {llm_model, kinds}`.
   The STT job's steps become `stt_transcribe → then_analyse`. Step `then_analyse` (new, `runner/steps_pipeline.py`)
   reads `then` from the run, and calls `start_analysis` (bound at startup like other steps' pools) for that run —
   a separate analyse job, so each job keeps its own memory, retry and cancel semantics. A failed STT never starts
   the analysis. If `start_analysis` refuses (e.g. model not installed) the step fails with that message; the
   transcript stays done.
3. **Automatic on new recordings** when `on_new = true`: after a recording is finalised (record page) or imported
   (Library), the same start is called; a failure is logged (no run exists to carry an error), never fails the save.
4. **Page.** Library rows and the Analyse New run card get "Transcribe + Brief" (uses `[pipeline]`; the button's
   title says which models, read from `GET /api/pipeline`). The Runs list shows the analysis under its run as soon as it is queued.
5. **Status in Library:** a "Brief" column: none / queued / running / done (links to Analyse) / failed.

## Verification
Red first with the fake engine and fake LM Studio: chained job creates the analysis after STT; STT failure → no
analysis; refused analysis → step fails with message; overrides validated (422); `on_new` path for import and
record finalise; settings validation; page/JS tests. Real (orchestrator): press "Transcribe + Brief" on a short
recording in the app, watch it finish without another click.

## Caveats
`on_new = true` makes every save use the GPU for minutes (large model + LLM); default stays off. Two models run back
to back; the memory manager unloads between them as today.

## Corrections after the independent audit (2026-11-27)
- `details.runner.steps_pipeline` is added to `STEP_MODULES` (`app.py:42`); otherwise `jobs.enqueue` rejects the step.
- **`then` travels in the step params**, not the run settings: steps `[{stt_transcribe}, {then_analyse, params:
  {stt_run_id, llm_model, kinds}}]`. `start_run` gains an optional `then=None` that, when given, appends that step.
- `also` from `[pipeline]` is split on commas into a list before `check_model`; language is `el`.
- `then_analyse` imports `start_analysis` from `details.api.analyses` and gets pool, jobs, registry and settings
  through `steps_pipeline.bind(...)`, called in `app.py` after `app[JOBS]` is created in `runner_hook` and before
  `runner.start()`.
- **on_new hook points:** in the callers, after `finalize` returns — the record WebSocket close path in
  `api/record.py` (not `recover_all`, and not for `recovered`/`interrupted` takes) and `api/recordings.py import_`
  (has `request.app`). Never inside `finalize` (it holds the session lock and runs before the runner exists).
