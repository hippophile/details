"""Step `ask` (ask-meeting): retrieve the matching parts of the transcript, ask the job's model about them, verify and
locate its quotes against the label-free transcript, store the answer. When no word of the question is in the transcript
the answer is "not found" and the model is not called. Finalizer: a failed or cancelled job marks the question and
unloads the model like an analysis does."""
from psycopg.types.json import Jsonb

from ..llm import ask, quotes
from ..llm.client import LLMError
from ..llm.lmstudio_ctl import identifier_for
from ..llm.pipeline import call_validated
from ..services import diarization, library
from . import steps_analyse
from .steps import StepError, steps
from .steps_support import plain_chat

_POOL = None


def bind(pool):
    global _POOL
    _POOL = pool


async def _lines(recording_id, stt_run_id):
    """-> (plain [(start_ms, text)], the same lines with "Name: " when the recording has finished speaker labels)."""
    async with _POOL.connection() as c:
        rows = await (await c.execute("SELECT start_ms, text FROM transcript_segment WHERE stt_run_id=%s ORDER BY idx",
                                      (stt_run_id,))).fetchall()
        labels = await (await c.execute("SELECT id::text AS id FROM diarization_run WHERE recording_id=%s AND "
                                        "status='done' ORDER BY created_at DESC LIMIT 1", (recording_id,))).fetchone()
    plain = [(r["start_ms"], r["text"]) for r in rows]
    if not labels:
        return plain, plain
    segs = await diarization.labelled_segments(_POOL, stt_run_id, labels["id"])
    return plain, [(s["start_ms"], f"{s['speaker_name']}: {s['text']}" if s.get("speaker_name") else s["text"])
                   for s in segs]


async def ask_step(ctx):
    qid = library.as_uuid(ctx.params.get("question_id"))
    async with _POOL.connection() as c:
        q = await (await c.execute("UPDATE question SET status='running', error=NULL WHERE id=%s RETURNING *",
                                   (qid,))).fetchone() if qid else None
    if q is None:
        raise StepError("question not found")
    entry = ctx.memory.registry.llm.get(q["model_id"])
    if entry is None:
        raise StepError(f"unknown model_id '{q['model_id']}'")
    plain, labelled = await _lines(q["recording_id"], q["stt_run_id"])
    cfg = ctx.settings.ask
    excerpts = ask.retrieve(labelled, q["text"], window_s=cfg.window_s, top_k=cfg.top_k, max_chars=cfg.max_chars)
    totals = {"tokens_in": 0, "tokens_out": 0, "wall_ms": 0}
    if not excerpts:
        answer = {"found": False, "answer": "", "quotes": []}
    else:
        await ctx.memory.ensure_llm(entry)
        chat, totals = plain_chat(ctx, identifier_for(entry.id))
        ctx.progress(0.2, "Answering")
        try:
            att = await call_validated(chat, "ask", ask.messages(q["text"], excerpts), ask.SCHEMA, ask.errors,
                                       cfg.max_tokens)
        except LLMError as e:
            raise StepError(str(e)) from None
        if not att[-1].valid and att[-1].errors[0] == ask.NO_QUOTE:    # nothing to check it against: not shown
            answer = {"found": False, "unbacked": True, "answer": "", "quotes": []}
        elif not att[-1].valid:
            raise StepError("the model's reply could not be used: " + att[-1].errors[0])
        else:
            answer, _, _ = quotes.verify(att[-1].content, " ".join(t for _, t in plain))
            sent = {ms for excerpt in excerpts for ms, _ in excerpt}   # a repeated phrase: the place the model read wins
            answer = quotes.locate(quotes.locate(answer, plain), [(ms, t) for ms, t in plain if ms in sent])
    async with _POOL.connection() as c:
        await c.execute("UPDATE question SET status='done', answer=%s, wall_ms=%s, tokens_in=%s, tokens_out=%s "
                        "WHERE id=%s", (Jsonb(answer), totals["wall_ms"], totals["tokens_in"], totals["tokens_out"], qid))
    ctx.progress(1.0, "Done")
    return {"question_id": str(qid), "found": answer["found"]}


async def finalize(job, status, error):
    qid = library.as_uuid((job.get("params") or {}).get("question_id"))
    if _POOL is not None and qid and status in ("failed", "cancelled"):
        async with _POOL.connection() as c:
            await c.execute("UPDATE question SET status=%s, error=%s WHERE id=%s AND status IN ('queued', 'running')",
                            (status, error or status, qid))
        await steps_analyse._terminal_unload(job, status)


def install(registry):
    registry.register("ask")(ask_step)
    registry.on_terminal("ask")(finalize)


install(steps)
