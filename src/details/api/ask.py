"""Ask API (ask-meeting): POST /api/stt-runs/{id}/questions, GET /api/recordings/{id}/questions (newest first)."""
from aiohttp import web

from ..services import library
from ..services.jobs import JobError
from .jobs import JOBS

MAX_QUESTION = 500
COLS = "id::text AS id, stt_run_id::text AS stt_run_id, model_id, text, answer, status, error, wall_ms, created_at"


def err(msg, status):
    return web.json_response({"error": msg}, status=status)


def add_ask_routes(app, pool_key, registry):
    async def create(request):
        run_id = library.as_uuid(request.match_info["id"])
        pool = request.app[pool_key]
        async with pool.connection() as c:
            run = await (await c.execute("SELECT recording_id, status FROM stt_run WHERE id=%s", (run_id,))).fetchone() \
                if run_id else None
        if run is None:
            return err("transcript run not found", 404)
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("text"), str):
            return err("expected {text, model_id}", 422)
        text, model_id = body["text"].strip(), body.get("model_id")
        if not 1 <= len(text) <= MAX_QUESTION:
            return err(f"the question must be 1 to {MAX_QUESTION} characters", 422)
        if not isinstance(model_id, str) or model_id not in registry.llm:
            return err(f"unknown model_id '{model_id}'", 422)
        async with pool.connection() as c:
            segs = await (await c.execute("SELECT 1 FROM transcript_segment WHERE stt_run_id=%s LIMIT 1", (run_id,))).fetchone()
            if run["status"] != "done" or not segs:
                return err("this transcript is not finished, or has no timestamps", 409)
            qid = (await (await c.execute("INSERT INTO question (recording_id, stt_run_id, model_id, text) VALUES "
                                          "(%s,%s,%s,%s) RETURNING id::text AS id",
                                          (run["recording_id"], run_id, model_id, text))).fetchone())["id"]
        try:
            job_id = await request.app[JOBS].enqueue("ask", str(run["recording_id"]), [
                {"name": "lm_load", "params": {"model_id": model_id}},
                {"name": "ask", "params": {"question_id": qid}}, "lm_unload"],
                {"question_id": qid, "model_id": model_id})
        except JobError as e:
            async with pool.connection() as c:
                await c.execute("DELETE FROM question WHERE id=%s", (qid,))
            return err(str(e), 422)
        return web.json_response({"question_id": qid, "job_id": job_id}, status=202)

    async def list_(request):
        rid = library.as_uuid(request.match_info["id"])
        if not rid:
            return err("recording not found", 404)
        async with request.app[pool_key].connection() as c:
            rows = await (await c.execute(f"SELECT {COLS} FROM question WHERE recording_id=%s ORDER BY created_at DESC "
                                          "LIMIT 50", (rid,))).fetchall()
        return web.json_response([{**r, "created_at": r["created_at"].isoformat()} for r in rows])

    app.router.add_post("/api/stt-runs/{id}/questions", create)
    app.router.add_get("/api/recordings/{id}/questions", list_)
