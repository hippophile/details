"""Analysis API: POST/GET /api/stt-runs/{id}/analyses, GET /api/analyses/{group_id}, PATCH /api/outputs/{id}/items/{idx}, PATCH /api/outputs/{id}/decisions/{idx},
Markdown for one output or a whole analysis, POST /api/analyses/{group_id}/support (quote-support-check). One group_id = one Start click."""
import datetime, uuid

from aiohttp import web
from psycopg.types.json import Jsonb

from ..llm import email, markdown, quotes, support
from ..llm.prompts import language_name, latest_templates, versioned_templates
from ..llm.schemas import KINDS
from ..services import diarization, library
from ..services.jobs import JobError
from ..services.stt_runs import fmt_wall
from .jobs import JOBS

LANGS = ("transcript", "en")
ACTIVE = ("queued", "running")
TICKABLE = {"checklist": "items", "brief": "action_items"}      # kind -> the list whose items carry `done`
RUN_COLS = ("a.id, a.group_id, a.stt_run_id, a.kind, a.model_id, a.output_language, a.status, a.error, a.wall_ms, "
            "a.tokens_in, a.tokens_out, a.tok_per_s, a.finish_reason, a.schema_valid, a.validation_errors, "
            "a.retry_of, a.params, a.created_at, a.started_at, a.finished_at, a.diarization_run_id, "
            "a.raw_response->>'text' AS raw_text, o.id AS output_id, o.schema_version, o.content, "
            "(SELECT t.version FROM prompt_template t WHERE t.id=a.prompt_template_id) AS prompt_version, "
            "(SELECT t.name FROM prompt_template t WHERE t.id=a.prompt_template_id) AS prompt_name, "
            "(SELECT t.checks FROM prompt_template t WHERE t.id=a.prompt_template_id) AS prompt_checks")


class StartError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


async def start_analysis(pool, jobs, registry, settings, stt_run_id, model_id, kinds, output_language="transcript",
                         prompt_versions=None, diarization_run_id=None):
    """Insert one queued analysis_run per kind + enqueue lm_load -> analyse -> lm_unload. -> (group_id, job_id).
    prompt_versions {kind: version} picks an exact prompt version per kind; the others use the latest.
    diarization_run_id (speakers-diarization): the analysis reads `Name: text` lines; it must be a done run of the same
    recording and the transcript must have segments (422 otherwise)."""
    entry = registry.llm.get(model_id) if isinstance(model_id, str) else None
    if entry is None:
        raise StartError(422, f"'{model_id}' is not an LLM model" if isinstance(model_id, str) and model_id in registry.stt
                         else f"unknown model_id '{model_id}'")
    if not isinstance(kinds, list) or not kinds or not all(isinstance(k, str) and k in KINDS for k in kinds):
        raise StartError(422, f"kinds must be a non-empty list of: {', '.join(KINDS)}")
    kinds = list(dict.fromkeys(kinds))
    if output_language not in LANGS:
        raise StartError(422, "output_language must be 'transcript' or 'en'")
    rid = library.as_uuid(stt_run_id)
    async with pool.connection() as c:
        run = await (await c.execute("SELECT recording_id, status FROM stt_run WHERE id=%s", (rid,))).fetchone() if rid else None
    if run is None:
        raise StartError(404, "transcript run not found")
    if run["status"] != "done":
        raise StartError(422, f"the transcript run is {run['status']}: wait until it is done")
    picks = {}
    if prompt_versions is not None:
        if not isinstance(prompt_versions, dict):
            raise StartError(422, "prompt_versions must be an object {kind: version}")
        for k, v in prompt_versions.items():
            if k not in KINDS or k not in kinds:
                raise StartError(422, f"prompt_versions: '{k}' is not one of the requested kinds")
            if type(v) is not int:
                raise StartError(422, f"prompt_versions: the version of {k} must be a whole number")
            picks[k] = v
    templates = await latest_templates(pool)
    if picks:
        chosen = await versioned_templates(pool, picks)
        for k, v in picks.items():
            if k not in chosen:
                raise StartError(422, f"prompt_versions: {k} has no version {v}")
        templates.update(chosen)
    missing = [k for k in kinds if k not in templates]
    if missing:
        raise StartError(422, f"no prompt template for {', '.join(missing)} (run `make prompts`)")
    if diarization_run_id is not None:
        try:
            await diarization.label_source(pool, rid, diarization_run_id, need_segments=True)
        except diarization.LabelError as e:
            raise StartError(422, e.message) from None
        diarization_run_id = library.as_uuid(diarization_run_id)
    group_id = str(uuid.uuid4())
    async with pool.connection() as c:
        async with c.transaction():
            for k in kinds:
                params = {"temperature": 0.1, "max_tokens": settings.llm.max_tokens(k), "model": entry.model,
                          "context": entry.context}
                await c.execute("INSERT INTO analysis_run (group_id, stt_run_id, kind, prompt_template_id, llm_endpoint, "
                                "model_id, params, output_language, diarization_run_id, created_at) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp())",
                                (group_id, rid, k, templates[k].id, settings.lmstudio.url, model_id, Jsonb(params),
                                 output_language, diarization_run_id))
    try:
        job_id = await jobs.enqueue("analyse", str(run["recording_id"]), [
            {"name": "lm_load", "params": {"model_id": model_id}},
            {"name": "analyse", "params": {"group_id": group_id, "stt_run_id": str(rid), "model_id": model_id,
                                          "kinds": kinds, "output_language": output_language,
                                          **({"diarization_run_id": diarization_run_id} if diarization_run_id else {})}},
            "lm_unload"])
    except JobError as e:
        async with pool.connection() as c:
            await c.execute("DELETE FROM analysis_run WHERE group_id=%s", (group_id,))
        raise StartError(422, str(e)) from None
    except BaseException:
        async with pool.connection() as c:
            await c.execute("DELETE FROM analysis_run WHERE group_id=%s", (group_id,))
        raise
    async with pool.connection() as c:
        await c.execute("UPDATE analysis_run SET params = params || %s WHERE group_id=%s",
                        (Jsonb({"job_id": job_id}), group_id))
    return group_id, job_id


def _plain(v):
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, datetime.datetime):
        return v.isoformat()
    return v


def _group_status(statuses):
    for s in ("running", "queued", "failed", "cancelled"):
        if s in statuses:
            return s
    return "done"


async def group_numbers(conn, stt_run_id):
    """-> {group_id: n}: position among ALL analysis groups of the recording of this transcript run, oldest first."""
    cur = await conn.execute("SELECT a.group_id FROM analysis_run a JOIN stt_run s ON s.id=a.stt_run_id WHERE s.recording_id="
                             "(SELECT recording_id FROM stt_run WHERE id=%s) GROUP BY a.group_id "
                             "ORDER BY min(a.created_at), a.group_id", (stt_run_id,))
    return {r["group_id"]: n for n, r in enumerate(await cur.fetchall(), 1)}


async def segments_of(conn, stt_run_id):
    """-> [(start_ms, text)] of a transcript run, in order (plain text, never speaker-labelled lines)."""
    cur = await conn.execute("SELECT start_ms, text FROM transcript_segment WHERE stt_run_id=%s ORDER BY idx", (stt_run_id,))
    return [(r["start_ms"], r["text"]) for r in await cur.fetchall()]


async def group_pairs(conn, group_id):
    """quote-support-check: -> [(output_id, pair)] for every found quote of the group's stored outputs."""
    cur = await conn.execute("SELECT o.id, o.kind, o.content FROM output o JOIN analysis_run a ON a.id=o.analysis_run_id "
                             "WHERE a.group_id=%s ORDER BY a.created_at, a.id", (group_id,))
    return [(r["id"], p) for r in await cur.fetchall() for p in support.pairs(r["kind"], r["content"])]


def _assemble(rows, registry, numbers=None):
    """rows of ONE stt_run -> groups (oldest first), each with its kinds (last link of each retry chain).
    numbers {group_id: n} (see group_numbers) replaces the position within these rows."""
    groups = {}
    for r in rows:
        groups.setdefault(r["group_id"], []).append(r)
    out = []
    for gid, rs in sorted(groups.items(), key=lambda kv: min(r["created_at"] for r in kv[1])):
        by_kind, order = {}, []
        for r in rs:
            if r["kind"] not in by_kind:
                order.append(r["kind"])
            by_kind.setdefault(r["kind"], []).append(r)
        kinds = []
        for k in order:
            chain = by_kind[k]
            retried = {r["retry_of"] for r in chain if r["retry_of"]}
            last = next(r for r in reversed(chain) if r["id"] not in retried)
            wall = sum(r["wall_ms"] or 0 for r in chain)
            tin, tout = sum(r["tokens_in"] or 0 for r in chain), sum(r["tokens_out"] or 0 for r in chain)
            p = last["params"] or {}
            kinds.append({"kind": k, "status": last["status"], "run_id": str(last["id"]), "error": last["error"],
                          "schema_valid": last["schema_valid"], "validation_errors": last["validation_errors"],
                          "prompt_version": last["prompt_version"], "prompt_name": last["prompt_name"],
                          "prompt_checks": list(last["prompt_checks"] or []),
                          "attempts": len(chain), "wall_ms": wall, "tokens_in": tin, "tokens_out": tout,
                          "tok_per_s": round(tout / (wall / 1000), 1) if wall and tout else None,
                          "finish_reason": last["finish_reason"], "mode": p.get("mode"), "chunks": p.get("chunks"),
                          "verified": p.get("verified", 0), "unverified": p.get("unverified", 0),
                          "raw_text": last["raw_text"] if last["schema_valid"] is False else None,
                          "output": {"id": str(last["output_id"]), "schema_version": last["schema_version"],
                                     "content": last["content"]} if last["output_id"] else None})
        first = rs[0]
        wall = sum(k["wall_ms"] for k in kinds)
        tout = sum(k["tokens_out"] for k in kinds)
        m = registry.llm.get(first["model_id"])
        out.append({"group_id": str(gid), "stt_run_id": str(first["stt_run_id"]), "model_id": first["model_id"],
                    "model_label": m.label if m else first["model_id"], "output_language": first["output_language"],
                    "diarization_run_id": str(first["diarization_run_id"]) if first["diarization_run_id"] else None,
                    "status": _group_status([k["status"] for k in kinds]),
                    "job_id": next((r["params"].get("job_id") for r in rs if (r["params"] or {}).get("job_id")), None),
                    "prompts": {k["kind"]: k["prompt_version"] for k in kinds if k["prompt_version"] is not None},
                    "created_at": min(r["created_at"] for r in rs).isoformat(), "wall_ms": wall,
                    "tokens_in": sum(k["tokens_in"] for k in kinds), "tokens_out": tout,
                    "tok_per_s": round(tout / (wall / 1000), 1) if wall and tout else None,
                    "verified": sum(k["verified"] for k in kinds), "unverified": sum(k["unverified"] for k in kinds),
                    "error": next((k["error"] for k in kinds if k["error"] and k["status"] in ("failed", "cancelled")), None),
                    "kinds": kinds})
    for n, g in enumerate(out, 1):
        n = numbers.get(uuid.UUID(g["group_id"]), n) if numbers else n
        g["n"] = n
        tail = f"took {fmt_wall(g['wall_ms'])}" if g["status"] == "done" and g["wall_ms"] else g["status"]
        g["label"] = f"Analysis #{n} · {g['model_label']} · {tail}"
    return out


def add_analyses_routes(app, settings, pool_key, registry):
    def pool(request):
        return request.app[pool_key]

    def err(msg, status):
        return web.json_response({"error": msg}, status=status)

    async def load_for_run(request, stt_run_id):
        async with pool(request).connection() as c:
            cur = await c.execute(f"SELECT {RUN_COLS} FROM analysis_run a LEFT JOIN output o ON o.analysis_run_id=a.id "
                                  "WHERE a.stt_run_id=%s ORDER BY a.created_at, a.id", (stt_run_id,))
            return _assemble(await cur.fetchall(), registry, await group_numbers(c, stt_run_id))

    async def start(request):
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return err("expected a JSON object", 422)
        try:
            gid, jid = await start_analysis(pool(request), request.app[JOBS], registry, settings,
                                            request.match_info["id"], body.get("model_id"), body.get("kinds"),
                                            body.get("output_language", "transcript"),
                                            body.get("prompt_versions"), body.get("diarization_run_id"))
        except StartError as e:
            return err(e.message, e.status)
        return web.json_response({"group_id": gid, "job_id": jid}, status=202)

    async def list_(request):
        rid = library.as_uuid(request.match_info["id"])
        if not rid:
            return err("transcript run not found", 404)
        groups = await load_for_run(request, rid)
        for g in groups:
            g.pop("kinds")
        return web.json_response(groups[::-1])

    async def group_of(request):
        gid = library.as_uuid(request.match_info["group_id"])
        if not gid:
            return None
        async with pool(request).connection() as c:
            row = await (await c.execute("SELECT stt_run_id FROM analysis_run WHERE group_id=%s LIMIT 1", (gid,))).fetchone()
        if row is None:
            return None
        return next((g for g in await load_for_run(request, row["stt_run_id"]) if g["group_id"] == gid), None)

    async def located(request, g):
        """g with at_ms on every found quote in its outputs (one segments query per transcript run)."""
        async with pool(request).connection() as c:
            segs = await segments_of(c, g["stt_run_id"])
        for k in g["kinds"]:
            if k["output"]:
                k["output"]["content"] = quotes.locate(k["output"]["content"], segs)
        return g

    async def get_(request):
        g = await group_of(request)
        return web.json_response(await located(request, g)) if g else err("analysis not found", 404)

    async def patch_item(request):
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict) or not isinstance(body.get("done"), bool):
            return err("expected {\"done\": true|false}", 422)
        oid = library.as_uuid(request.match_info["id"])
        async with pool(request).connection() as c:
            row = await (await c.execute("SELECT kind FROM output WHERE id=%s", (oid,))).fetchone() if oid else None
            if row is None:
                return err("output not found", 404)
            if row["kind"] not in TICKABLE:
                return err("only checklist and brief items can be ticked", 409)
            key = TICKABLE[row["kind"]]
            try:
                idx = int(request.match_info["idx"])
            except ValueError:
                idx = -1
            upd = await (await c.execute(
                "UPDATE output SET content = jsonb_set(content, ARRAY[%s, %s::text, 'done'], to_jsonb(%s::boolean)) "
                "WHERE id=%s AND %s >= 0 AND jsonb_array_length(content->%s) > %s "
                "RETURNING content->%s->%s AS item", (key, idx, body["done"], oid, idx, key, idx, key, idx))).fetchone()
        if upd is None:
            return err("item not found", 404)
        return web.json_response({"ok": True, "item": upd["item"]})

    async def patch_decision(request):
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict) or "feedback" not in body or body["feedback"] not in (None, "right", "wrong") \
                or isinstance(body["feedback"], bool):
            return err("expected {\"feedback\": \"right\"|\"wrong\"|null}", 422)
        oid = library.as_uuid(request.match_info["id"])
        async with pool(request).connection() as c:
            row = await (await c.execute("SELECT kind FROM output WHERE id=%s", (oid,))).fetchone() if oid else None
            if row is None:
                return err("output not found", 404)
            if row["kind"] != "brief":
                return err("only a brief has decisions to mark", 409)
            try:
                idx = int(request.match_info["idx"])
            except ValueError:
                idx = -1
            new = ("jsonb_set(content, ARRAY['decisions', %s::text, 'feedback'], to_jsonb(%s::text))" if body["feedback"]
                   else "content #- ARRAY['decisions', %s::text, 'feedback']")
            args = (idx, body["feedback"]) if body["feedback"] else (idx,)
            upd = await (await c.execute(
                f"UPDATE output SET content = {new} WHERE id=%s AND %s >= 0 AND jsonb_array_length(content->'decisions') > %s "
                "RETURNING content->'decisions'->%s AS item", (*args, oid, idx, idx, idx))).fetchone()
        if upd is None:
            return err("decision not found", 404)
        return web.json_response({"ok": True, "item": upd["item"]})

    def md_response(request, text, filename):
        headers = {"Content-Type": "text/markdown; charset=utf-8"}
        if request.query.get("download"):
            headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        return web.Response(body=text.encode("utf-8"), headers=headers)

    async def output_md(request):
        oid = library.as_uuid(request.match_info["id"])
        async with pool(request).connection() as c:
            row = await (await c.execute("SELECT o.kind, o.content, a.group_id, a.stt_run_id FROM output o JOIN "
                                         "analysis_run a ON a.id=o.analysis_run_id WHERE o.id=%s", (oid,))).fetchone() if oid else None
            segs = await segments_of(c, row["stt_run_id"]) if row else []
        if row is None:
            return err("output not found", 404)
        return md_response(request, markdown.render_output(row["kind"], quotes.locate(row["content"], segs)),
                           f"{row['kind']}-{str(row['group_id'])[:8]}.md")

    async def output_email(request):
        oid = library.as_uuid(request.match_info["id"])
        async with pool(request).connection() as c:
            row = await (await c.execute(
                "SELECT o.kind, o.content, a.output_language, r.title, r.started_at, s.language, "
                "CASE WHEN s.language IS NULL OR s.language = 'auto' THEN COALESCE(s.text, (SELECT string_agg(t.text, ' ' "
                "ORDER BY t.idx) FROM transcript_segment t WHERE t.stt_run_id=s.id), '') END AS text "
                "FROM output o JOIN analysis_run a ON a.id=o.analysis_run_id JOIN stt_run s ON s.id=a.stt_run_id "
                "JOIN recording r ON r.id=s.recording_id WHERE o.id=%s", (oid,))).fetchone() if oid else None
        if row is None:
            return err("output not found", 404)
        if row["kind"] != "brief":
            return err("only a brief has a follow-up email", 409)
        text = email.render(row["content"], row["title"], row["started_at"].astimezone().date(),
                            language_name(row["language"], row["text"], row["output_language"]))
        return web.Response(body=text.encode("utf-8"), headers={"Content-Type": "text/plain; charset=utf-8"})

    async def group_md(request):
        g = await group_of(request)
        outs = [(k["kind"], k["output"]["content"]) for k in (g["kinds"] if g else []) if k["output"]]
        if not outs:
            if g and g["error"]:
                return err(g["error"], 409)
            return err("analysis not found" if g is None else "this analysis has no outputs yet", 404)
        outs = [(k["kind"], k["output"]["content"]) for k in (await located(request, g))["kinds"] if k["output"]]
        return md_response(request, markdown.render_group(outs), f"analysis-{g['group_id'][:8]}.md")

    async def check_support(request):
        """quote-support-check: enqueue lm_load -> support_check -> lm_unload for one analysis group. -> 202 {job_id}."""
        g = await group_of(request)
        if g is None:
            return err("analysis not found", 404)
        try:
            body = await request.json() if request.can_read_body else {}
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return err("expected a JSON object", 422)
        if g["status"] in ACTIVE:
            return err("this analysis is still being written: check its quotes when it is done", 409)
        model_id = body.get("model_id") or g["model_id"]
        if not isinstance(model_id, str) or model_id not in registry.llm:
            return err(f"'{model_id}' is not an LLM model" if isinstance(model_id, str) and model_id in registry.stt
                       else f"unknown model_id '{model_id}'", 422)
        async with pool(request).connection() as c:
            if await (await c.execute("SELECT 1 FROM job WHERE kind='support' AND params->>'group_id'=%s "
                                      "AND status IN ('queued', 'running', 'cancelling') LIMIT 1", (g["group_id"],))).fetchone():
                return err("the quotes of this analysis are already being checked", 409)
            if not await group_pairs(c, g["group_id"]):
                return err("this analysis has no found quotes to check", 422)
            rec = await (await c.execute("SELECT recording_id FROM stt_run WHERE id=%s", (g["stt_run_id"],))).fetchone()
        try:
            job_id = await request.app[JOBS].enqueue("support", str(rec["recording_id"]), [
                {"name": "lm_load", "params": {"model_id": model_id}},
                {"name": "support_check", "params": {"group_id": g["group_id"]}}, "lm_unload"],
                {"group_id": g["group_id"], "model_id": model_id})
        except JobError as e:
            return err(str(e), 422)
        return web.json_response({"job_id": job_id}, status=202)

    app.router.add_post("/api/stt-runs/{id}/analyses", start)
    app.router.add_get("/api/stt-runs/{id}/analyses", list_)
    app.router.add_get("/api/analyses/{group_id}", get_)
    app.router.add_get("/api/analyses/{group_id}/markdown", group_md)
    app.router.add_post("/api/analyses/{group_id}/support", check_support)
    app.router.add_patch("/api/outputs/{id}/items/{idx}", patch_item)
    app.router.add_patch("/api/outputs/{id}/decisions/{idx}", patch_decision)
    app.router.add_get("/api/outputs/{id}/markdown", output_md)
    app.router.add_get("/api/outputs/{id}/email", output_email)
