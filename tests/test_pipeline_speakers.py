"""pipeline-speakers: `people` on POST /api/recordings/{id}/pipeline, the then_diarize step and the labelled brief, on the
real app (fake STT engine, fake diarization engine, fake LM Studio)."""
import asyncio, json

from conftest import client_for
from details.app import create_app
from diar_helpers import PLUGIN, diar_hub, diar_ready, fake_diar_env, lines
from fakes.lmstudio import FakeLMStudio, FakeMemInfo
from jobs_helpers import wait_until
from llm_helpers import good_responder
from stt_helpers import LARGE, TURBO, fake_worker_env, hub_with, rec

TWO = json.dumps([{"start_ms": 0, "end_ms": 1500, "speaker": "SPEAKER_00"},
                  {"start_ms": 1500, "end_ms": 3000, "speaker": "SPEAKER_01"}])


def api(db_url, mk_settings, body, hub, **env):
    fake = FakeLMStudio()
    fake.responder = good_responder

    async def go():
        url = await fake.start_http()
        s = mk_settings(db_url, DETAILS_STT_PLUGINS="fakes.stt", DETAILS_RUNNER_CANCEL_GRACE_S="1",
                        DETAILS_STT_WINDOW_S="1", DETAILS_LMSTUDIO_URL=url, DETAILS_PATHS_HF_HUB=str(hub), **PLUGIN, **env)
        try:
            async with client_for(create_app(s, lm_transport=fake, meminfo=FakeMemInfo())) as c:
                await body(c, s)
        finally:
            await fake.stop_http()
    asyncio.run(asyncio.wait_for(go(), 60))


def hub(tmp_path, state="complete"):
    diar_hub(tmp_path, state)
    return hub_with(tmp_path, TURBO, LARGE)


def post(c, rid, **body):
    return c.post(f"/api/recordings/{rid}/pipeline", json=body)


def count(db, table, where=""):
    return db.execute(f"SELECT count(*) FROM {table} {where}").fetchone()[0]


async def job(c, job_id):
    return await (await c.get(f"/api/jobs/{job_id}")).json()


def test_bad_people_422_and_nothing_is_created(db, db_url, mk_settings, tmp_path, monkeypatch):
    diar_ready(monkeypatch)
    rid = rec(db, mk_settings(db_url))

    async def body(c, s):
        for bad in (0, 11, -1, 2.5, "2", True, [2], {"n": 2}):
            r = await post(c, rid, people=bad)
            assert r.status == 422, bad
            assert "people" in (await r.json())["error"], bad
    api(db_url, mk_settings, body, hub(tmp_path))
    for t in ("stt_run", "job", "diarization_run", "analysis_run"):
        assert count(db, t) == 0, t


def test_two_people_chain_labels_the_brief(db, db_url, mk_settings, tmp_path, monkeypatch):
    diar_ready(monkeypatch)
    fake_worker_env(monkeypatch, tmp_path)
    calls = fake_diar_env(monkeypatch, tmp_path, turns=TWO).calls
    rid = rec(db, mk_settings(db_url), seconds=3)

    async def body(c, s):
        r = await post(c, rid, people=2)
        assert r.status == 202
        j = await r.json()
        first = await job(c, j["job_id"])
        assert [x["name"] for x in first["steps"]] == ["stt_transcribe", "then_diarize"]
        assert first["steps"][1]["params"] == {"stt_run_id": j["stt_run_id"], "llm_model": "gemma-12b", "kinds": ["brief"],
                                               "people": 2}

        async def diar_made():
            return count(db, "diarization_run", "WHERE job_id IS NOT NULL") == 1
        await wait_until(diar_made, what="speaker run created", timeout=40)
        dr, settings, diar_job = db.execute("SELECT id::text, settings, job_id::text FROM diarization_run").fetchone()
        assert settings["min_speakers"] == 2 and settings["max_speakers"] == 2
        second = await job(c, diar_job)
        assert [x["name"] for x in second["steps"]] == ["diarize", "then_analyse"]
        assert second["steps"][1]["params"] == {"diarization_run_id": dr, "stt_run_id": j["stt_run_id"],
                                                "llm_model": "gemma-12b", "kinds": ["brief"]}

        async def made():
            return count(db, "analysis_run") == 1
        await wait_until(made, what="analysis created", timeout=40)
        gid, kind, labelled = db.execute("SELECT group_id::text, kind, diarization_run_id::text FROM analysis_run "
                                         "WHERE stt_run_id=%s", (j["stt_run_id"],)).fetchone()
        assert kind == "brief" and labelled == dr
        g = None

        async def done():
            nonlocal g
            g = await (await c.get(f"/api/analyses/{gid}")).json()
            return g["status"] in ("done", "failed", "cancelled")
        await wait_until(done, what="analysis finished", timeout=40)
        assert g["status"] == "done"
        assert (await job(c, j["job_id"]))["status"] == "done" and (await job(c, diar_job))["status"] == "done"
        assert (await (await c.get(f"/api/diarization-runs/{dr}")).json())["status"] == "done"
    api(db_url, mk_settings, body, hub(tmp_path))
    assert [(x["min_speakers"], x["max_speakers"]) for x in lines(calls)] == [(2, 2)]


def test_no_people_null_and_one_are_todays_chain_without_the_speaker_model(db, db_url, mk_settings, tmp_path, monkeypatch):
    from details.services import models
    monkeypatch.setattr(models, "pyannote_importable", lambda: False)      # speakers unavailable: not needed here
    fake_worker_env(monkeypatch, tmp_path)
    variants = ({}, {"people": None}, {"people": 1})
    rids = [rec(db, mk_settings(db_url), seconds=2) for _ in variants]     # one each: a second start on one recording is 409

    async def body(c, s):
        for rid, extra in zip(rids, variants):
            r = await post(c, rid, **extra)
            assert r.status == 202, extra
            j = await r.json()
            steps = (await job(c, j["job_id"]))["steps"]
            assert [x["name"] for x in steps] == ["stt_transcribe", "then_analyse"], extra
            assert steps[1]["params"] == {"stt_run_id": j["stt_run_id"], "llm_model": "gemma-12b", "kinds": ["brief"]}, extra

        async def made():
            return count(db, "analysis_run") == 3
        await wait_until(made, what="three analyses created", timeout=50)
    api(db_url, mk_settings, body, hub(tmp_path, "missing"))
    assert count(db, "diarization_run") == 0 and count(db, "job", "WHERE kind='diarize'") == 0
    assert count(db, "analysis_run", "WHERE diarization_run_id IS NOT NULL") == 0


def test_speaker_model_unavailable_409_with_hint_and_no_job(db, db_url, mk_settings, tmp_path, monkeypatch):
    diar_ready(monkeypatch)
    rid = rec(db, mk_settings(db_url))

    async def body(c, s):
        r = await post(c, rid, people=3)
        j = await r.json()
        assert r.status == 409 and "not downloaded" in j["error"] and "make diar-model" in j["hint"]
    api(db_url, mk_settings, body, hub(tmp_path, "missing"))
    for t in ("stt_run", "job", "diarization_run", "analysis_run"):
        assert count(db, t) == 0, t


def test_failed_speaker_run_starts_no_analysis_and_keeps_the_transcript(db, db_url, mk_settings, tmp_path, monkeypatch):
    diar_ready(monkeypatch)
    fake_worker_env(monkeypatch, tmp_path)
    fake_diar_env(monkeypatch, tmp_path, fail="speaker model crashed")
    rid = rec(db, mk_settings(db_url), seconds=2)

    async def body(c, s):
        j = await (await post(c, rid, people=2)).json()

        async def ended():
            row = db.execute("SELECT status FROM diarization_run").fetchone()
            return row is not None and row[0] in ("done", "failed", "cancelled")
        await wait_until(ended, what="speaker run ended", timeout=40)
        await asyncio.sleep(0.5)
        assert db.execute("SELECT status FROM diarization_run").fetchone()[0] == "failed"
        assert (await (await c.get(f"/api/stt-runs/{j['stt_run_id']}")).json())["status"] == "done"
    api(db_url, mk_settings, body, hub(tmp_path))
    assert count(db, "analysis_run") == 0 and count(db, "job", "WHERE kind='analyse'") == 0


def test_stt_failure_starts_no_speaker_run(db, db_url, mk_settings, tmp_path, monkeypatch):
    diar_ready(monkeypatch)
    fake_worker_env(monkeypatch, tmp_path, die_at=1)
    fake_diar_env(monkeypatch, tmp_path)
    rid = rec(db, mk_settings(db_url), seconds=3)

    async def body(c, s):
        j = await (await post(c, rid, people=2)).json()

        async def failed():
            return (await job(c, j["job_id"]))["status"] == "failed"
        await wait_until(failed, what="stt job failed", timeout=40)
        await asyncio.sleep(0.5)
    api(db_url, mk_settings, body, hub(tmp_path), DETAILS_STT_OVERLAP_S="0")
    assert count(db, "diarization_run") == 0 and count(db, "job", "WHERE kind='diarize'") == 0
    assert count(db, "analysis_run") == 0 and count(db, "job", "WHERE kind='analyse'") == 0
