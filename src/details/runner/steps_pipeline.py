"""Step `then_analyse` (one-click-brief): after `stt_transcribe`, start a separate analyse job for that transcript run.
Step `then_diarize` (pipeline-speakers): after `stt_transcribe`, start a speaker run with exactly `people` speakers whose
job is `diarize -> then_analyse`; that `then_analyse` labels the analysis with the speaker run (diarization_run_id).
A refused start fails this step with the reason; the transcript stays done. Pool/jobs/registry/settings are bound at startup."""
from ..api.analyses import StartError, start_analysis
from ..services import diarization, library
from .steps import StepError, steps

_POOL = _JOBS = _REGISTRY = _SETTINGS = None


def bind(pool, *, jobs, registry, settings):
    global _POOL, _JOBS, _REGISTRY, _SETTINGS
    _POOL, _JOBS, _REGISTRY, _SETTINGS = pool, jobs, registry, settings


async def then_analyse(ctx):
    p = ctx.params
    try:
        group_id, job_id = await start_analysis(_POOL, _JOBS, _REGISTRY, _SETTINGS, p.get("stt_run_id"),
                                                p.get("llm_model"), p.get("kinds"),
                                                diarization_run_id=p.get("diarization_run_id"))
    except StartError as e:
        raise StepError(e.message) from None
    ctx.log("info", "analysis started", group_id=group_id, job_id=job_id)
    return {"group_id": group_id, "job_id": job_id}


async def then_diarize(ctx):
    p = ctx.params
    sid = library.as_uuid(p.get("stt_run_id"))
    async with _POOL.connection() as c:
        run = await (await c.execute("SELECT recording_id FROM stt_run WHERE id=%s", (sid,))).fetchone() if sid else None
    if run is None:
        raise StepError("transcript run not found")
    try:
        run_id, job_id = await diarization.start_run(
            _POOL, _JOBS, _REGISTRY, _SETTINGS, str(run["recording_id"]), min_speakers=p.get("people"),
            max_speakers=p.get("people"),
            then={"stt_run_id": p.get("stt_run_id"), "llm_model": p.get("llm_model"), "kinds": p.get("kinds")})
    except diarization.StartError as e:
        raise StepError(e.message) from None
    ctx.log("info", "speaker run started", diarization_run_id=run_id, job_id=job_id)
    return {"diarization_run_id": run_id, "job_id": job_id}


def install(registry):
    registry.register("then_analyse")(then_analyse)
    registry.register("then_diarize")(then_diarize)


install(steps)
