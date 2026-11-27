"""meeting-series: series on PATCH/list, and GET /api/recordings/{id}/carry-over."""
import uuid

from psycopg.types.json import Jsonb

from library_helpers import ago, run_app, seed
from llm_helpers import SEGS, good
from stt_helpers import insert_run

ZERO = "00000000-0000-0000-0000-000000000000"


def series_of(db, rid):
    return db.execute("SELECT series FROM recording WHERE id=%s", (rid,)).fetchone()[0]


def test_set_trim_nfc_and_clear(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "keep")

    async def fn(c, s):
        out = []
        for body in ({"series": "  Weekly sync "}, {"series": "Café"}, {"series": None}, {"series": "x"}, {"series": "  "}):
            r = await c.patch(f"/api/recordings/{rid}", json=body)
            out.append((r.status, (await r.json())["series"]))
        return out
    assert run_app(mk_settings, fn) == [(200, "Weekly sync"), (200, "Café"), (200, None), (200, "x"), (200, None)]
    assert series_of(db, rid) is None


def test_series_alone_keeps_title_and_title_alone_keeps_series(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "keep")

    async def fn(c, s):
        a = await (await c.patch(f"/api/recordings/{rid}", json={"series": "Weekly"})).json()
        b = await (await c.patch(f"/api/recordings/{rid}", json={"title": "new"})).json()
        d = await (await c.patch(f"/api/recordings/{rid}", json={"title": "both", "series": "Daily"})).json()
        return (a["title"], a["series"]), (b["title"], b["series"]), (d["title"], d["series"])
    assert run_app(mk_settings, fn) == (("keep", "Weekly"), ("new", "Weekly"), ("both", "Daily"))


def test_bad_series_is_422_and_changes_nothing(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "keep")
    db.execute("UPDATE recording SET series='Weekly' WHERE id=%s", (rid,))

    async def fn(c, s):
        out = []
        for body in ({"series": "x" * 81}, {"series": 5}, {"series": "a\x00b"}, {"series": "a\nb"}, {"series": ["x"]},
                     {"title": "ok", "series": "x" * 81}, {"title": 5, "series": "fine"}, {}):
            out.append((await c.patch(f"/api/recordings/{rid}", json=body)).status)
        out.append((await c.patch(f"/api/recordings/{rid}", json={"series": "x" * 80})).status)
        return out
    assert run_app(mk_settings, fn) == [422] * 8 + [200]
    assert db.execute("SELECT title FROM recording WHERE id=%s", (rid,)).fetchone()[0] == "keep"


def test_list_returns_series_and_filters_case_insensitively(db, db_url, mk_settings):
    s = mk_settings(db_url)
    a, b, c_ = seed(db, s, "a"), seed(db, s, "b"), seed(db, s, "c")
    db.execute("UPDATE recording SET series='Weekly sync' WHERE id IN (%s,%s)", (a, b))
    db.execute("UPDATE recording SET series='Other' WHERE id=%s", (c_,))

    async def fn(c, s):
        both = await (await c.get("/api/recordings", params={"series": "weekly SYNC"})).json()
        none = await (await c.get("/api/recordings", params={"series": "nope"})).json()
        allr = await (await c.get("/api/recordings")).json()
        return sorted(r["title"] for r in both), none, {r["title"]: r["series"] for r in allr}
    assert run_app(mk_settings, fn) == (["a", "b"], [], {"a": "Weekly sync", "b": "Weekly sync", "c": "Other"})


def test_series_filter_wildcards_are_literal(db, db_url, mk_settings):
    s = mk_settings(db_url)
    a = seed(db, s, "a")
    db.execute("UPDATE recording SET series='100%%' WHERE id=%s", (a,))
    seed(db, s, "b")

    async def fn(c, s):
        return [len(await (await c.get("/api/recordings", params={"series": q})).json()) for q in ("%", "100%", "10_%")]
    assert run_app(mk_settings, fn) == [0, 1, 0]


# ---- carry-over --------------------------------------------------------------------------------------------

def brief(todos=(), questions=()):
    c = good("brief")
    c["action_items"] = [{"text": t, "owner": "Νίκος", "due": None, "done": d, "quote": q} for t, d, q in todos]
    c["open_questions"] = [{"text": t, "quote": q} for t, q in questions]
    return c


def add_run(db, s, rid, content=None, status="done", created=None, segs=SEGS):
    """A done transcript with segments for the recording + one analysis_run (kind brief) + output. -> (stt_run_id, output_id)."""
    run = insert_run(db, rid, status="done", language="el", text=" ".join(segs))
    for i, t in enumerate(segs):
        db.execute("INSERT INTO transcript_segment (stt_run_id, idx, start_ms, end_ms, text) VALUES (%s,%s,%s,%s,%s)",
                   (run, i, i * 1000, i * 1000 + 900, t))
    ar = db.execute("INSERT INTO analysis_run (group_id, stt_run_id, kind, model_id, status, schema_valid, params, created_at) "
                    "VALUES (%s,%s,'brief','gemma-cheap',%s,true,%s,COALESCE(%s, now())) RETURNING id",
                    (str(uuid.uuid4()), run, status, Jsonb({}), created)).fetchone()[0]
    out = db.execute("INSERT INTO output (analysis_run_id, kind, schema_version, content) VALUES (%s,'brief',1,%s) RETURNING id",
                     (ar, Jsonb(content or brief()))).fetchone()[0]
    return run, str(out)


def in_series(db, rid, name="Weekly"):
    db.execute("UPDATE recording SET series=%s WHERE id=%s", (name, rid))


def carry(mk_settings, rid):
    async def fn(c, s):
        r = await c.get(f"/api/recordings/{rid}/carry-over")
        return r.status, await r.json()
    return run_app(mk_settings, fn)


def test_carry_over_open_items_only_with_links(db, db_url, mk_settings):
    s = mk_settings(db_url)
    prev = seed(db, s, "last week", "2026-11-03T10:00:00+00:00")
    cur = seed(db, s, "this week", "2026-11-10T10:00:00+00:00")
    in_series(db, prev, "Weekly"); in_series(db, cur, "weekly")
    run, oid = add_run(db, s, prev, brief(
        todos=[("done one", True, "Θα κάνουμε deploy"), ("open one", False, "Ο Νίκος θα ετοιμάσει το documentation"),
               ("no flag", None, "x")],
        questions=[("Ποιο μοντέλο;", "ποιο μοντέλο θα χρησιμοποιήσουμε")]))
    status, j = carry(mk_settings, cur)
    p = j["previous"]
    assert status == 200 and p["recording_id"] == prev and p["title"] == "last week"
    assert p["started_at"].startswith("2026-11-03")
    assert [t["text"] for t in p["todos"]] == ["open one", "no flag"]
    t0 = p["todos"][0]
    assert (t0["idx"], t0["output_id"], t0["stt_run_id"], t0["at_ms"]) == (1, oid, run, 2000)
    assert p["todos"][1]["idx"] == 2 and p["todos"][1]["at_ms"] is None
    q = p["questions"][0]
    assert (q["text"], q["idx"], q["output_id"], q["stt_run_id"], q["at_ms"]) == ("Ποιο μοντέλο;", 0, oid, run, 4000)


def test_no_series_first_meeting_and_unknown_give_null_or_404(db, db_url, mk_settings):
    s = mk_settings(db_url)
    lone = seed(db, s, "no series")
    first = seed(db, s, "first")
    in_series(db, first)
    assert carry(mk_settings, lone) == (200, {"previous": None})
    assert carry(mk_settings, first) == (200, {"previous": None})
    assert carry(mk_settings, ZERO)[0] == 404
    assert carry(mk_settings, "nope")[0] == 404


def test_newer_deleted_other_series_and_briefless_are_skipped(db, db_url, mk_settings):
    s = mk_settings(db_url)
    old = seed(db, s, "old", "2026-11-01T10:00:00+00:00")
    nobrief = seed(db, s, "no brief", "2026-11-02T10:00:00+00:00")
    failed = seed(db, s, "failed brief", "2026-11-03T10:00:00+00:00")
    trashed = seed(db, s, "trashed", "2026-11-04T10:00:00+00:00", deleted_at=ago(1))
    other = seed(db, s, "other series", "2026-11-05T10:00:00+00:00")
    cur = seed(db, s, "now", "2026-11-10T10:00:00+00:00")
    newer = seed(db, s, "newer", "2026-11-20T10:00:00+00:00")
    for r in (old, nobrief, failed, trashed, cur, newer):
        in_series(db, r)
    in_series(db, other, "Else")
    add_run(db, s, old, brief(todos=[("from old", False, "q")]))
    insert_run(db, nobrief, status="done", text="t")
    add_run(db, s, failed, status="failed")
    add_run(db, s, trashed); add_run(db, s, other); add_run(db, s, newer)
    p = carry(mk_settings, cur)[1]["previous"]
    assert p["recording_id"] == old and [t["text"] for t in p["todos"]] == ["from old"]
    assert carry(mk_settings, old)[1] == {"previous": None}   # the only earlier ones are newer or unusable


def test_newest_done_brief_of_the_previous_meeting_wins(db, db_url, mk_settings):
    s = mk_settings(db_url)
    prev = seed(db, s, "prev", "2026-11-03T10:00:00+00:00")
    cur = seed(db, s, "cur", "2026-11-10T10:00:00+00:00")
    in_series(db, prev); in_series(db, cur)
    add_run(db, s, prev, brief(todos=[("older", False, "q")]), created=ago(3))
    _, newest = add_run(db, s, prev, brief(todos=[("newest", False, "q")]), created=ago(1))
    add_run(db, s, prev, brief(todos=[("running", False, "q")]), status="running", created=ago(0))
    p = carry(mk_settings, cur)[1]["previous"]
    assert [t["text"] for t in p["todos"]] == ["newest"] and p["output_id"] == newest


def test_ties_on_start_time_go_by_created_at_then_id(db, db_url, mk_settings):
    s = mk_settings(db_url)
    t = "2026-11-03T10:00:00+00:00"
    a, b, cur = seed(db, s, "a", t), seed(db, s, "b", t), seed(db, s, "cur", "2026-11-03T10:00:00+00:00")
    db.execute("UPDATE recording SET created_at=%s WHERE id=%s", (ago(3), a))
    db.execute("UPDATE recording SET created_at=%s WHERE id=%s", (ago(2), b))
    db.execute("UPDATE recording SET created_at=%s WHERE id=%s", (ago(1), cur))
    for r in (a, b, cur):
        in_series(db, r)
    add_run(db, s, a); add_run(db, s, b)
    assert carry(mk_settings, cur)[1]["previous"]["recording_id"] == b
    assert carry(mk_settings, b)[1]["previous"]["recording_id"] == a
    assert carry(mk_settings, a)[1] == {"previous": None}
