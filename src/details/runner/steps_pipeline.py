"""Step `then_analyse` (one-click-brief): after `stt_transcribe`, start a separate analyse job for that transcript run.
A refused start fails this step with the reason; the transcript stays done. Pool/jobs/registry/settings are bound at startup."""
from ..api.analyses import StartError, start_analysis
from .steps import StepError, steps

_POOL = _JOBS = _REGISTRY = _SETTINGS = None


def bind(pool, *, jobs, registry, settings):
    global _POOL, _JOBS, _REGISTRY, _SETTINGS
    _POOL, _JOBS, _REGISTRY, _SETTINGS = pool, jobs, registry, settings


async def then_analyse(ctx):
    p = ctx.params
    try:
        group_id, job_id = await start_analysis(_POOL, _JOBS, _REGISTRY, _SETTINGS, p.get("stt_run_id"),
                                                p.get("llm_model"), p.get("kinds"))
    except StartError as e:
        raise StepError(e.message) from None
    ctx.log("info", "analysis started", group_id=group_id, job_id=job_id)
    return {"group_id": group_id, "job_id": job_id}


def install(registry):
    registry.register("then_analyse")(then_analyse)


install(steps)
