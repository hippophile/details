"""Meeting series: the series-name rule and carry-over (open to-dos and questions of the previous meeting). Computed, never copied."""
import unicodedata

from ..llm import quotes
from .library import as_uuid

MAX_SERIES = 80
PREVIOUS = ("SELECT r.id, r.title, r.started_at, a.stt_run_id, o.id AS output_id, o.content "
            "FROM recording r JOIN stt_run s ON s.recording_id = r.id "
            "JOIN analysis_run a ON a.stt_run_id = s.id AND a.kind = 'brief' AND a.status = 'done' "
            "JOIN output o ON o.analysis_run_id = a.id "
            "WHERE r.deleted_at IS NULL AND r.id <> %s AND lower(r.series) = lower(%s) "
            "AND (r.started_at, r.created_at, r.id) < (%s, %s, %s) "
            "ORDER BY r.started_at DESC, r.created_at DESC, r.id DESC, a.created_at DESC, a.id DESC LIMIT 1")


def clean_series(value):
    """-> trimmed NFC name, or None to clear (None, or empty after trimming). ValueError if not a string, > 80 characters
    or it holds a control character."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("series must be text")
    v = unicodedata.normalize("NFC", value).strip()
    if len(v) > MAX_SERIES:
        raise ValueError(f"series must be at most {MAX_SERIES} characters")
    if any(unicodedata.category(ch) == "Cc" for ch in v):
        raise ValueError("series must not contain control characters")
    return v or None


def open_items(content, segments, output_id, stt_run_id):
    """-> (todos, questions) of a stored brief: to-dos not ticked (done is not true) and every open question, each with its index
    in the brief, at_ms (None when the quote is not found in `segments` [(start_ms, text)]), output_id and stt_run_id."""
    located = quotes.locate(content, segments)

    def mk(i, x):
        return {"idx": i, "text": x.get("text"), "owner": x.get("owner"), "due": x.get("due"), "at_ms": x.get("at_ms"),
                "output_id": output_id, "stt_run_id": stt_run_id}
    todos = [mk(i, a) for i, a in enumerate(located.get("action_items") or []) if a.get("done") is not True]
    questions = [mk(i, q) for i, q in enumerate(located.get("open_questions") or [])]
    return todos, questions


async def carry_over(pool, rid):
    """-> None if the recording is unknown; else {"previous": None | {...}}: the newest earlier recording of the same series
    (not deleted) that has a done brief, with the open items of its newest done brief."""
    rid = as_uuid(rid)
    if not rid:
        return None
    async with pool.connection() as c:
        cur = await (await c.execute("SELECT id, series, started_at, created_at FROM recording WHERE id=%s", (rid,))).fetchone()
        if cur is None:
            return None
        if not cur["series"]:
            return {"previous": None}
        p = await (await c.execute(PREVIOUS, (rid, cur["series"], cur["started_at"], cur["created_at"], rid))).fetchone()
        if p is None:
            return {"previous": None}
        rows = await (await c.execute("SELECT start_ms, text FROM transcript_segment WHERE stt_run_id=%s ORDER BY idx",
                                      (p["stt_run_id"],))).fetchall()
    todos, questions = open_items(p["content"], [(r["start_ms"], r["text"]) for r in rows], str(p["output_id"]), str(p["stt_run_id"]))
    return {"previous": {"recording_id": str(p["id"]), "title": p["title"], "started_at": p["started_at"].isoformat(),
                         "output_id": str(p["output_id"]), "stt_run_id": str(p["stt_run_id"]),
                         "todos": todos, "questions": questions}}
