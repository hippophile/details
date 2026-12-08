"""Step `support_check` (quote-support-check): ask the job's model, in batches, whether each found quote of an analysis
group backs its item, and store `support: {verdict, reason}` on each checked item (one jsonb_set per item, so ticks and
marks written meanwhile are kept; a new check replaces the old verdicts). Items are never removed or edited.
Finalizer `on_terminal`: a failed or cancelled check unloads the model like an analysis does (same guards).
The pool is bound at startup (`bind`). `plain_chat` is also used by the `ask` step."""
import logging

from psycopg.types.json import Jsonb

from ..api.analyses import group_pairs
from ..llm import client, support
from ..llm.client import LLMError
from ..llm.lmstudio_ctl import identifier_for
from ..services import library
from . import steps_analyse
from .steps import StepError, steps

log = logging.getLogger("details.support")
_POOL = None


def bind(pool):
    global _POOL
    _POOL = pool


def plain_chat(ctx, model_name):
    """-> (chat callable for pipeline.call_validated, totals dict). One logged, non-streamed LM Studio call each."""
    totals = {"tokens_in": 0, "tokens_out": 0, "wall_ms": 0}

    async def chat(messages, *, kind, schema, max_tokens):
        info = {"model": model_name, "kind": kind,
                "attempt": 2 if any(m.get("role") == "assistant" for m in messages) else 1}
        try:
            r = await client.chat(ctx.settings, model=model_name, kind=kind, schema=schema, messages=messages,
                                  max_tokens=max_tokens)
        except LLMError as e:
            ctx.log("error", "LM Studio call failed", src="llm", **info, status=e.status)
            raise
        ctx.log("info", "LM Studio call", src="llm", **info, tokens_in=r["tokens_in"], tokens_out=r["tokens_out"],
                wall_ms=r["wall_ms"], finish_reason=r["finish_reason"], status="ok", stream=False)
        for k in totals:
            totals[k] += r[k]
        ctx.metrics(model=model_name, tokens_in=totals["tokens_in"], tokens_out=totals["tokens_out"],
                    tok_per_s=round(totals["tokens_out"] / (totals["wall_ms"] / 1000), 1) if totals["wall_ms"] else None)
        return r
    return chat, totals


async def support_check(ctx):
    gid = library.as_uuid(ctx.params.get("group_id"))
    entry = ctx.memory.registry.llm.get(ctx.params.get("model_id"))
    if not gid:
        raise StepError("analysis not found")
    if entry is None:
        raise StepError(f"unknown model_id '{ctx.params.get('model_id')}'")
    async with _POOL.connection() as c:
        found = await group_pairs(c, gid)
    if not found:
        raise StepError("this analysis has no found quotes to check")
    await ctx.memory.ensure_llm(entry)               # no-op when lm_load already loaded it
    chat, totals = plain_chat(ctx, identifier_for(entry.id))
    ctx.progress(0.0, f"Checking quotes (0/{len(found)})")
    try:
        verdicts, _ = await support.check(chat, [p for _, p in found], ctx.settings.llm.max_tokens("support"),
                                          lambda done, n: ctx.progress(done / n, f"Checking quotes ({done}/{n})"))
    except LLMError as e:
        raise StepError(str(e)) from None
    async with _POOL.connection() as c:
        async with c.transaction():
            for (oid, p), v in zip(found, verdicts):
                await c.execute("UPDATE output SET content = jsonb_set(content, %s::text[], %s) WHERE id=%s",
                                ([str(k) for k in p["path"]] + ["support"], Jsonb(v), oid))
    counts = {k: sum(1 for v in verdicts if v["verdict"] == k) for k in (*support.VERDICTS, "unchecked")}
    ctx.log("info", "quotes checked", pairs=len(found), **counts, **totals)
    ctx.progress(1.0, "Done")
    return {"group_id": str(gid), "pairs": len(found), **counts}


async def finalize(job, status, error):
    if status in ("failed", "cancelled"):
        await steps_analyse._terminal_unload(job, status)


def install(registry):
    registry.register("support_check")(support_check)
    registry.on_terminal("support_check")(finalize)


install(steps)
