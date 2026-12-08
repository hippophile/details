"""One-click Transcribe + Brief: start a transcription run whose job ends with `then_analyse` (runner/steps_pipeline.py),
or with `then_diarize` when `people` >= 2 (pipeline-speakers: a speaker run whose job ends with `then_analyse`).
`auto_start` is the `[pipeline] on_new` path for saved takes and imported files: it never raises."""
import logging

from aiohttp import web

from ..llm.schemas import KINDS
from . import diarization, library, stt_runs
from .models import diar_status
from .stt_runs import StartError

log = logging.getLogger("details.pipeline")
ON_NEW = web.AppKey("pipeline_on_new", object)     # async callable(recording_id) set by create_app; absent = nothing to do


def check_config(settings, registry):
    """Startup: the models and kinds named in [pipeline]. -> message or None (the first problem)."""
    p = settings.pipeline
    if p.stt_model not in registry.stt:
        return f"pipeline.stt_model: '{p.stt_model}' is not a speech model in models.toml" \
            + (" (it is an LLM)" if p.stt_model in registry.llm else "")
    if p.llm_model not in registry.llm:
        return f"pipeline.llm_model: '{p.llm_model}' is not an LLM in models.toml" \
            + (" (it is a speech model)" if p.llm_model in registry.stt else "")
    bad = [k for k in p.kinds_list() if k not in KINDS]
    if bad:
        return f"pipeline.kinds: unknown kind {', '.join(bad)} (known: {', '.join(KINDS)})"
    return None


def describe(settings, registry):
    """What the buttons need: the configured choice and a title naming the models."""
    p = settings.pipeline
    stt, llm = registry.stt[p.stt_model], registry.llm[p.llm_model]
    return {"stt_model": p.stt_model, "llm_model": p.llm_model, "kinds": p.kinds_list(), "also": p.also_list(),
            "on_new": p.on_new,
            "title": f"Transcribe with {stt.label}, then write {', '.join(p.kinds_list())} with {llm.label}"}


async def start(pool, jobs, registry, settings, recording_id, *, stt_model=None, also=None, llm_model=None, kinds=None,
                people=None):
    """-> (stt_run_id, job_id). Missing arguments come from [pipeline]. StartError: 422 bad choice, 404 recording, 409 model,
    409 while the recording has a queued, running or cancelling transcription, speaker or analysis job (library-status-refresh).
    people (pipeline-speakers): None or 1 = no speaker run; 2-10 = a speaker run with exactly that many speakers between
    the transcript and the analysis (diarization.StartError 409 with a hint when the speaker model is unavailable)."""
    p = settings.pipeline
    stt_model = p.stt_model if stt_model is None else stt_model
    also = p.also_list() if also is None else also
    llm_model = p.llm_model if llm_model is None else llm_model
    kinds = p.kinds_list() if kinds is None else kinds
    await stt_runs.check_model(registry, settings, stt_model, "el", also)
    if not isinstance(llm_model, str) or llm_model not in registry.llm:
        raise StartError(422, f"'{llm_model}' is not an LLM model" if llm_model in registry.stt
                         else f"unknown llm_model '{llm_model}'")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k in KINDS for k in kinds):
        raise StartError(422, f"kinds must be a non-empty list of: {', '.join(KINDS)}")
    if people is not None and (type(people) is not int or not 1 <= people <= diarization.HINT_MAX):
        raise StartError(422, f"people must be a whole number from 1 to {diarization.HINT_MAX}")
    await _check_idle(pool, recording_id)
    then = {"llm_model": llm_model, "kinds": list(dict.fromkeys(kinds))}
    if people is None or people == 1:
        return await stt_runs.start_run(pool, jobs, registry, settings, recording_id, stt_model, language="el",
                                        also=also, then=then)
    ok, reason, hint = diar_status(registry.diar[settings.diarization.model], settings)
    if not ok:
        raise diarization.StartError(409, reason, hint)
    return await stt_runs.start_run(pool, jobs, registry, settings, recording_id, stt_model, language="el",
                                    also=also, then={**then, "people": people}, then_step="then_diarize")


BUSY = {"stt": "being transcribed", "diarize": "getting speaker labels", "analyse": "getting its brief written"}


async def _check_idle(pool, recording_id):
    """StartError 409 when the recording already has an open job of the chain (same query as the Library's `activity`).
    Check-then-insert: two posts in the same instant can both pass (no lock)."""
    rid = library.as_uuid(recording_id)
    if not rid:
        return                                          # start_run answers 404
    async with pool.connection() as c:
        cur = await c.execute("SELECT kind FROM job WHERE recording_id=%s AND kind IN ('stt', 'diarize', 'analyse') "
                              "AND status IN ('queued', 'running', 'cancelling') ORDER BY created_at DESC, id LIMIT 1", (rid,))
        row = await cur.fetchone()
    if row:
        raise StartError(409, f"this recording is already {BUSY[row['kind']]}: wait for it to finish")


async def auto_start(pool, jobs, registry, settings, recording_id):
    """[pipeline] on_new: start the chain for a new recording. A failure is logged, never raised."""
    if not settings.pipeline.on_new:
        return
    try:
        await start(pool, jobs, registry, settings, recording_id)
    except StartError as e:
        log.warning("one-click pipeline not started for %s: %s", recording_id, e.message)
    except Exception:
        log.exception("one-click pipeline not started for %s", recording_id)
