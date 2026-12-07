"""One-click Transcribe + Brief: POST /api/recordings/{id}/pipeline (optional overrides stt_model, also, llm_model, kinds,
and `people` for speaker labels), GET /api/pipeline (the configured choice, for the buttons)."""
from aiohttp import web

from ..services import diarization, pipeline
from ..services.stt_runs import StartError
from .jobs import JOBS

OVERRIDES = ("stt_model", "also", "llm_model", "kinds", "people")


def add_pipeline_routes(app, settings, pool_key, registry):
    def err(msg, status, **extra):
        return web.json_response({"error": msg, **extra}, status=status)

    async def info(request):
        return web.json_response(pipeline.describe(settings, registry))

    async def start(request):
        if request.can_read_body:
            try:
                body = await request.json()
            except ValueError:
                body = None
        else:
            body = {}
        if not isinstance(body, dict):
            return err("expected a JSON object", 422)
        try:
            run_id, job_id = await pipeline.start(request.app[pool_key], request.app[JOBS], registry, settings,
                                                  request.match_info["id"], **{k: body[k] for k in OVERRIDES if k in body})
        except StartError as e:
            return err(e.message, e.status)
        except diarization.StartError as e:
            return err(e.message, e.status, **({"hint": e.hint} if e.hint else {}))
        return web.json_response({"stt_run_id": run_id, "job_id": job_id}, status=202)

    app.router.add_get("/api/pipeline", info)
    app.router.add_post("/api/recordings/{id}/pipeline", start)
