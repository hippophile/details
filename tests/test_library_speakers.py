"""ui-v2-time-spine 3.1: each item of GET /api/recordings carries `speakers`, the summary of the newest FINISHED speaker run."""
import json

from diar_helpers import insert_diar_run
from library_helpers import ago, run_app, seed

T1 = [("A", 0, 30000), ("B", 30000, 40000)]                 # first label -> speaker 1 (75%), second -> speaker 2 (25%)
T2 = [("A", 0, 10000), ("B", 10000, 20000), ("C", 20000, 40000)]


def get(mk_settings, **params):
    async def fn(c, s):
        return await (await c.get("/api/recordings", params=params)).json()
    return {r["title"]: r for r in run_app(mk_settings, fn)}


def test_no_run_gives_empty_list(db, db_url, mk_settings):
    seed(db, mk_settings(db_url), "plain")
    assert get(mk_settings)["plain"]["speakers"] == []


def test_newest_finished_run_with_names_in_speaker_order(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "talked")
    insert_diar_run(db, rid, turns=T2, audio_ms=40000)                                   # older finished run
    newest = insert_diar_run(db, rid, turns=T1, audio_ms=40000, names={2: "Zed"})        # newest finished run
    insert_diar_run(db, rid, status="failed", turns=T2, audio_ms=40000)                  # newer but not finished: ignored
    sp = get(mk_settings)["talked"]["speakers"]
    assert [(x["speaker"], x["name"]) for x in sp] == [(1, None), (2, "Zed")], (sp, newest)
    assert [round(x["share_pct"]) for x in sp] == [75, 25]
    assert set(sp[0]) == {"speaker", "name", "share_pct"} and abs(sum(x["share_pct"] for x in sp) - 100) < 1.5


def test_failed_only_run_gives_empty_and_other_fields_kept(db, db_url, mk_settings):
    s = mk_settings(db_url)
    rid = seed(db, s, "failed only")
    insert_diar_run(db, rid, status="failed", turns=T1, audio_ms=40000)
    it = get(mk_settings)["failed only"]
    assert it["speakers"] == []
    assert {"id", "title", "started_at", "duration_ms", "size_bytes", "runs_count", "deleted_at", "series", "brief",
            "activity", "hit"} <= set(it)


def test_trash_and_search_still_work_with_speakers(db, db_url, mk_settings):
    s = mk_settings(db_url)
    a = seed(db, s, "kept")
    b = seed(db, s, "binned", deleted_at=ago(1))
    insert_diar_run(db, a, turns=T1, audio_ms=40000)
    insert_diar_run(db, b, turns=T1, audio_ms=40000)
    assert list(get(mk_settings)) == ["kept"] and len(get(mk_settings)["kept"]["speakers"]) == 2
    assert list(get(mk_settings, trash="1")) == ["binned"] and len(get(mk_settings, trash="1")["binned"]["speakers"]) == 2
    assert list(get(mk_settings, q="kep")) == ["kept"]
