# pipeline-speakers: speaker labels inside "Transcribe + Brief"

## Driver
Owner, 2026-12-07: "how is this gonna run? ... research the best practices and apply it on it".

## Research (2026-12-07)
| Practice | Source | Here |
|---|---|---|
| Order: transcribe, align, diarize, assign speakers | github.com/m-bain/whisperX | adopted (STT, speakers, then LLM) |
| Bound the speaker count when it is known | pyannote community-1 model card (`min_speakers`/`max_speakers`) | adopted ("People" box) |
| Exclusive diarization for matching a transcript | pyannote.ai/blog/community-1 | already used |
| Assign speakers per word (forced alignment) | whisperX | NOT now: needs word times and a Greek alignment model |
| Forcing a count can raise error | secondary search summary, not verified | stated on the page: leave blank if unsure |

## Today
`services/pipeline.start` → STT job `stt_transcribe → then_analyse`. Speakers are a separate button, and a brief only
gets names when the user picks a speaker run by hand. Local run 2026-12-07: automatic counting found 1 speaker on a
10 min clip of a two-person recording.

## Decision
1. `POST /api/recordings/{id}/pipeline` takes optional `people` (whole number 1-10, or null). Anything else is 422.
2. **No `people` = exactly today's chain.** No automatic speaker run: an unchecked auto count would label wrongly.
3. `people = 1` is also today's chain (nothing to separate).
4. `people >= 2` and the speaker model available: STT job `stt_transcribe → then_diarize`. `then_diarize` starts a
   normal diarization run with `min_speakers = max_speakers = people`, whose job is `diarize → then_analyse`;
   `then_analyse` passes `diarization_run_id` to the analysis. Chained jobs, as one-click-brief does, so each job keeps
   its own retry, cancel and terminal finalizer.
5. `people >= 2` and the speaker model unavailable: 409 with the reason and hint, nothing is started.
6. A failed or cancelled speaker run starts no brief (never silently unlabelled, same rule as speakers-diarization 16).
7. Page: a "People (optional)" number box next to "Transcribe + Brief" on the Analyse New run card, with the hint
   "Leave blank to skip speaker labels." The Library button is unchanged.
8. `on_new` is unchanged (no people count, so no speakers).

## Verification
Red first with fake STT, fake diarization and fake LM Studio. Real (orchestrator): one run in the app with people=2.

## Caveats
Adds a speaker pass (measured: 53 s for 15 min of audio on M1 Pro). If speaker detection fails, the transcript stays
but no brief is written. In the Library the brief column shows "none" until the analysis is queued.
