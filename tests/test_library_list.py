from library_helpers import ago, run_app, seed


def titles(j):
    return [r["title"] for r in j]


def test_newest_first_and_fields(db, db_url, mk_settings):
    s = mk_settings(db_url)
    seed(db, s, "early", "2026-11-03T10:00:00+00:00")
    seed(db, s, "late", "2026-11-03T11:00:00+00:00")

    async def fn(c, s):
        r = await c.get("/api/recordings")
        assert r.status == 200
        return await r.json()
    j = run_app(mk_settings, fn)
    assert titles(j) == ["late", "early"]
    assert set(j[0]) == {"id", "title", "started_at", "duration_ms", "size_bytes", "runs_count", "deleted_at", "series", "brief", "activity", "hit", "speakers"}
    assert j[0]["brief"] is None and j[0]["activity"] is None and j[0]["hit"] is None and j[0]["runs_count"] == 0 and j[0]["deleted_at"] is None and j[0]["size_bytes"] == 1000


def test_search_case_insensitive(db, db_url, mk_settings):
    s = mk_settings(db_url)
    seed(db, s, "Standup 3 Nov")
    seed(db, s, "BPMN review")

    async def fn(c, s):
        return await (await c.get("/api/recordings", params={"q": "standup"})).json()
    assert titles(run_app(mk_settings, fn)) == ["Standup 3 Nov"]


def test_search_wildcards_literal(db, db_url, mk_settings):
    s = mk_settings(db_url)
    seed(db, s, "100% done")
    seed(db, s, "plain")
    seed(db, s, "a_b")
    seed(db, s, "axb")

    async def fn(c, s):
        return [titles(await (await c.get("/api/recordings", params={"q": q})).json()) for q in ("%", "_")]
    pct, und = run_app(mk_settings, fn)
    assert pct == ["100% done"] and und == ["a_b"]


def test_trash_hidden_unless_requested(db, db_url, mk_settings):
    s = mk_settings(db_url)
    seed(db, s, "live")
    seed(db, s, "gone", deleted_at=ago(1))

    async def fn(c, s):
        a = await (await c.get("/api/recordings")).json()
        b = await (await c.get("/api/recordings", params={"trash": "1"})).json()
        return a, b
    a, b = run_app(mk_settings, fn)
    assert titles(a) == ["live"] and titles(b) == ["gone"] and b[0]["deleted_at"]


def test_get_one_and_unknown(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "one")

    async def fn(c, s):
        ok = await c.get(f"/api/recordings/{rid}")
        return ok.status, (await ok.json())["title"], (await c.get("/api/recordings/not-a-uuid")).status, \
            (await c.get("/api/recordings/00000000-0000-0000-0000-000000000000")).status
    assert run_app(mk_settings, fn) == (200, "one", 404, 404)


def test_brief_status_is_the_newest_brief_of_the_recording(db, db_url, mk_settings):
    from llm_helpers import seed_run
    s = mk_settings(db_url)
    none = seed(db, s, "none")
    rid, run_id = seed_run(db, s, title="with")
    other, other_run = seed_run(db, s, title="tags only")

    def add(run, kind, status, at):
        db.execute("INSERT INTO analysis_run (group_id, stt_run_id, kind, model_id, status, created_at) "
                   "VALUES (gen_random_uuid(), %s, %s, 'gemma-12b', %s, now() + %s * interval '1 minute')",
                   (run, kind, status, at))
    add(run_id, "brief", "failed", 0)
    add(run_id, "brief", "running", 1)
    add(run_id, "tags", "done", 2)
    add(other_run, "tags", "done", 0)

    async def fn(c, s):
        return {r["id"]: r["brief"] for r in await (await c.get("/api/recordings")).json()}
    got = run_app(mk_settings, fn)
    assert got[none] is None and got[other] is None
    assert got[rid] == {"status": "running", "stt_run_id": run_id}


def list_direct(db_url, **kw):
    """library.list_items on its own pool: no app, so no job runner picks up the jobs a test inserts."""
    import asyncio
    from details.db import open_pool
    from details.services import library

    async def go():
        pool = await open_pool(db_url)
        try:
            return {r["title"]: r for r in await library.list_items(pool, **kw)}
        finally:
            await pool.close()
    return asyncio.run(go())


def test_activity_is_the_newest_queued_or_running_job_of_the_recording(db, db_url, mk_settings):
    s = mk_settings(db_url)
    ids = {t: seed(db, s, t) for t in ("idle", "stt", "diar", "brief", "finished", "newest", "other kind", "stopping")}

    def job(title, kind, status, at=0):
        db.execute("INSERT INTO job (recording_id, kind, status, created_at) VALUES (%s, %s, %s, now() + %s * interval '1 minute')",
                   (ids[title], kind, status, at))
    job("stt", "stt", "running")
    job("diar", "diarize", "queued")
    job("brief", "analyse", "running")
    job("brief", "stt", "done", 5)                      # finished jobs never count, even when newer
    for st in ("done", "failed", "cancelled"):
        job("finished", "stt", st)
    job("newest", "stt", "running", 0)
    job("newest", "analyse", "queued", 1)
    job("other kind", "noop", "running")                # only stt / diarize / analyse are reported
    job("stopping", "stt", "cancelling")                # still running until it stops
    got = {t: r["activity"] for t, r in list_direct(db_url).items()}
    assert got == {"idle": None, "stt": {"step": "stt", "state": "running"}, "diar": {"step": "diarize", "state": "queued"},
                   "brief": {"step": "analyse", "state": "running"}, "finished": None,
                   "newest": {"step": "analyse", "state": "queued"}, "other kind": None,
                   "stopping": {"step": "stt", "state": "cancelling"}}


# ---- library-search-rows: Greek fold, transcript search -----------------------------------------------------------

def test_fold_lowercases_and_drops_greek_accents_diaeresis_and_final_sigma(db):
    fold = lambda t: db.execute("SELECT fold(%s)", (t,)).fetchone()[0]
    assert fold("Αναδρομική") == "αναδρομικη"
    assert fold("ΆΈΉΊΌΎΏ άέήίόύώ") == "αεηιουω αεηιουω"
    assert fold("ΠΡΟΫΠΟΛΟΓΙΣΜΟΣ Ϊ ϊ ϋ ΐ ΰ") == "προυπολογισμοσ ι ι υ ι υ"
    assert fold("Σύσκεψης") == "συσκεψησ"
    assert fold("Backlog 100% a_b") == "backlog 100% a_b"           # wildcard characters are kept as they are
    assert db.execute("SELECT provolatile FROM pg_proc WHERE proname = 'fold'").fetchone()[0] == "i"


def search(mk_settings, q):
    async def fn(c, s):
        return await (await c.get("/api/recordings", params={"q": q})).json()
    return {r["title"]: r for r in run_app(mk_settings, fn)}


def test_title_search_ignores_case_accents_diaeresis_and_final_sigma(db, db_url, mk_settings):
    s = mk_settings(db_url)
    for t in ("Αναδρομική", "Προϋπολογισμός", "ΣΥΣΚΕΨΗ ομάδας", "Weekly"):
        seed(db, s, t)
    for q, want in (("αναδρομικη", ["Αναδρομική"]), ("ΑΝΑΔΡΟΜΙΚΉ", ["Αναδρομική"]), ("προυπολογισμοσ", ["Προϋπολογισμός"]),
                    ("προϋπολογισμός", ["Προϋπολογισμός"]), ("ΠΡΟΫΠΟΛΟΓΙΣΜΟΣ", ["Προϋπολογισμός"]),
                    ("συσκεψη ομαδας", ["ΣΥΣΚΕΨΗ ομάδας"]), ("ομάδας", ["ΣΥΣΚΕΨΗ ομάδας"]), ("WEEK", ["Weekly"])):
        got = search(mk_settings, q)
        assert sorted(got) == want, q
        assert all(r["hit"] is None for r in got.values()), q


def seg_run(db, rid, lines, status="done", at=0, preview=False):
    """A transcript run of `rid` with segments [(start_ms, text)]; created `at` minutes from now."""
    from psycopg.types.json import Jsonb
    from stt_helpers import insert_run
    run = insert_run(db, rid, status=status, settings=Jsonb({"live_preview": True} if preview else {}))
    db.execute("UPDATE stt_run SET created_at = now() + %s * interval '1 minute' WHERE id=%s", (at, run))
    for i, (ms, text) in enumerate(lines):
        db.execute("INSERT INTO transcript_segment (stt_run_id, idx, start_ms, end_ms, text) VALUES (%s,%s,%s,%s,%s)",
                   (run, i, ms, ms + 2000, text))
    return run


def test_transcript_search_returns_the_earliest_matching_line_of_the_newest_done_run(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "Weekly")
    seg_run(db, rid, [(1000, "Κλείνουμε νωρίς")], at=0)                                  # older run: not searched
    run = seg_run(db, rid, [(5000, "Καλημέρα"), (754000, "Κλείνουμε το backlog"), (900000, "κλεινουμε ξανα")], at=1)
    seg_run(db, rid, [(2000, "κλείνουμε αλλού")], status="failed", at=2)                 # not done
    seg_run(db, rid, [(3000, "κλείνουμε ζωντανά")], at=3, preview=True)                   # live preview
    got = search(mk_settings, "κλεινουμε")
    assert list(got) == ["Weekly"]
    assert got["Weekly"]["hit"] == {"text": "Κλείνουμε το backlog", "start_ms": 754000, "stt_run_id": run}
    assert search(mk_settings, "ΚΛΕΊΝΟΥΜΕ ΤΟ")["Weekly"]["hit"]["start_ms"] == 754000


def test_transcript_search_skips_old_runs_trash_and_one_letter_queries(db, db_url, mk_settings):
    s = mk_settings(db_url)
    old = seed(db, s, "old words")
    seg_run(db, old, [(1000, "μόνο στην παλιά")], at=0)
    seg_run(db, old, [(1000, "καινούργια")], at=1)
    gone = seed(db, s, "gone", deleted_at=ago(1))
    seg_run(db, gone, [(1000, "μόνο στην παλιά")])
    one = seed(db, s, "Q")
    seg_run(db, one, [(1000, "ω")])
    assert search(mk_settings, "παλια") == {}
    assert list(search(mk_settings, "καινουργια")) == ["old words"]
    assert search(mk_settings, "ω") == {}                                                # 1 letter: titles only


def test_transcript_search_keeps_percent_and_underscore_literal(db, db_url, mk_settings):
    s = mk_settings(db_url)
    a, b = seed(db, s, "a"), seed(db, s, "b")
    seg_run(db, a, [(1000, "στο 100% έτοιμο"), (2000, "x_y")])
    seg_run(db, b, [(1000, "στο 100 έτοιμο"), (2000, "xzy")])
    assert list(search(mk_settings, "0%")) == ["a"] and search(mk_settings, "0%")["a"]["hit"]["start_ms"] == 1000
    assert list(search(mk_settings, "x_y")) == ["a"]


def test_a_title_match_without_transcript_match_has_no_hit(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "Κλείσιμο μήνα")
    seg_run(db, rid, [(1000, "άσχετο")])
    got = search(mk_settings, "κλεισιμο")
    assert list(got) == ["Κλείσιμο μήνα"] and got["Κλείσιμο μήνα"]["hit"] is None
