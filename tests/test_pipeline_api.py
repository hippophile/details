"""one-click-brief: POST /api/recordings/{id}/pipeline and the then_analyse step on the real app (fake engine + fake LM Studio)."""
import asyncio

from conftest import client_for
from details.app import create_app
from fakes.lmstudio import FakeLMStudio, FakeMemInfo
from jobs_helpers import wait_until
from llm_helpers import good_responder
from stt_helpers import LARGE, TURBO, fake_worker_env, hub_with, rec


def api(db_url, mk_settings, body, hub, fake=None, **env):
    fake = fake or FakeLMStudio()
    fake.responder = fake.responder or good_responder

    async def go():
        url = await fake.start_http()
        s = mk_settings(db_url, DETAILS_STT_PLUGINS="fakes.stt", DETAILS_RUNNER_CANCEL_GRACE_S="1",
                        DETAILS_STT_WINDOW_S="1", DETAILS_LMSTUDIO_URL=url, DETAILS_PATHS_HF_HUB=str(hub), **env)
        try:
            async with client_for(create_app(s, lm_transport=fake, meminfo=FakeMemInfo())) as c:
                await body(c, s)
        finally:
            await fake.stop_http()
    asyncio.run(asyncio.wait_for(go(), 60))


def post(c, rid, **body):
    return c.post(f"/api/recordings/{rid}/pipeline", json=body)


def groups(db, run_id):
    return db.execute("SELECT group_id, kind, model_id FROM analysis_run WHERE stt_run_id=%s", (run_id,)).fetchall()


def test_chain_creates_the_brief_after_stt_and_it_finishes(db, db_url, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path)
    rid = rec(db, mk_settings(db_url), seconds=3)

    async def body(c, s):
        r = await post(c, rid)
        assert r.status == 202
        j = await r.json()
        job = await (await c.get(f"/api/jobs/{j['job_id']}")).json()
        assert [x["name"] for x in job["steps"]] == ["stt_transcribe", "then_analyse"]
        assert job["steps"][1]["params"] == {"stt_run_id": j["stt_run_id"], "llm_model": "gemma-12b", "kinds": ["brief"]}
        run = await (await c.get(f"/api/recordings/{rid}/stt-runs")).json()
        assert run[0]["settings"]["also"] == ["en", "de"] and run[0]["language"] == "el"

        async def made():
            return len(groups(db, j["stt_run_id"])) == 1
        await wait_until(made, what="analysis created", timeout=40)
        (gid, kind, model), = groups(db, j["stt_run_id"])
        assert (kind, model) == ("brief", "gemma-12b")
        g = None

        async def done():
            nonlocal g
            g = await (await c.get(f"/api/analyses/{gid}")).json()
            return g["status"] in ("done", "failed", "cancelled")
        await wait_until(done, what="analysis finished", timeout=40)
        assert g["status"] == "done" and g["job_id"] and g["job_id"] != j["job_id"]
        assert (await (await c.get(f"/api/jobs/{j['job_id']}")).json())["status"] == "done"
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE))


def test_overrides_are_used(db, db_url, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path)
    rid = rec(db, mk_settings(db_url), seconds=2)

    async def body(c, s):
        r = await post(c, rid, stt_model="whisper-turbo", also=[], llm_model="gemma-cheap", kinds=["tags", "brief"])
        assert r.status == 202
        j = await r.json()
        job = await (await c.get(f"/api/jobs/{j['job_id']}")).json()
        assert job["steps"][1]["params"]["llm_model"] == "gemma-cheap" and job["steps"][1]["params"]["kinds"] == ["tags", "brief"]
        run = await (await c.get(f"/api/stt-runs/{j['stt_run_id']}")).json()
        assert run["model_id"] == "whisper-turbo" and run["settings"]["also"] == []
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE))


def test_bad_overrides_422_and_nothing_is_created(db, db_url, mk_settings, tmp_path):
    rid = rec(db, mk_settings(db_url))

    async def body(c, s):
        for bad in ({"stt_model": "gemma-12b"}, {"stt_model": "nope"}, {"llm_model": "whisper-turbo"}, {"llm_model": "nope"},
                    {"kinds": ["poem"]}, {"kinds": []}, {"kinds": "brief"}, {"also": ["fr"]}, {"also": "en"}, {"llm_model": 5}):
            r = await post(c, rid, **bad)
            assert r.status == 422, bad
        r = await c.post(f"/api/recordings/{rid}/pipeline", data=b"[1]", headers={"Content-Type": "application/json"})
        assert r.status == 422
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE))
    for t in ("stt_run", "job", "analysis_run"):
        assert db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0, t


def test_model_not_installed_409(db, db_url, mk_settings, tmp_path):
    rid = rec(db, mk_settings(db_url))

    async def body(c, s):
        r = await post(c, rid)                               # whisper-large is not in this hub
        assert r.status == 409 and "whisper-large-v3-mlx" in (await r.json())["error"]
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO))
    assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 0


def test_unknown_recording_404(db, db_url, mk_settings, tmp_path):
    async def body(c, s):
        assert (await post(c, "00000000-0000-0000-0000-000000000000")).status == 404
        assert (await post(c, "not-a-uuid")).status == 404
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE))


def test_stt_failure_never_starts_the_analysis(db, db_url, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path, die_at=1)
    rid = rec(db, mk_settings(db_url), seconds=3)

    async def body(c, s):
        j = await (await post(c, rid)).json()

        async def failed():
            jj = await (await c.get(f"/api/jobs/{j['job_id']}")).json()
            return jj["status"] == "failed"
        await wait_until(failed, what="stt job failed", timeout=40)
        await asyncio.sleep(0.5)
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE), DETAILS_STT_OVERLAP_S="0")
    assert db.execute("SELECT count(*) FROM analysis_run").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM job WHERE kind='analyse'").fetchone()[0] == 0


def test_refused_analysis_fails_the_step_with_the_message_and_keeps_the_transcript(db, db_url, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path)
    rid = rec(db, mk_settings(db_url), seconds=2)
    (tmp_path / "noprompts").mkdir()                # no templates: start_analysis refuses with a plain message

    async def body(c, s):
        j = await (await post(c, rid)).json()
        job = None

        async def failed():
            nonlocal job
            job = await (await c.get(f"/api/jobs/{j['job_id']}")).json()
            return job["status"] in ("failed", "done")
        await wait_until(failed, what="chain job ended", timeout=40)
        assert job["status"] == "failed" and "no prompt template for brief" in job["error"]
        run = await (await c.get(f"/api/stt-runs/{j['stt_run_id']}")).json()
        assert run["status"] == "done"
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE),
        DETAILS_PATHS_PROMPTS_DIR=str(tmp_path / "noprompts"))
    assert db.execute("SELECT count(*) FROM analysis_run").fetchone()[0] == 0


def test_second_start_while_a_job_is_open_is_409_and_adds_nothing(db, db_url, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path, delay=1)            # 1 s per window: the first job is still open
    rid = rec(db, mk_settings(db_url), seconds=8)

    async def body(c, s):
        assert (await post(c, rid)).status == 202
        r = await post(c, rid)
        assert r.status == 409 and "already" in (await r.json())["error"]
        item = await (await c.get(f"/api/recordings/{rid}")).json()
        assert item["activity"]["step"] == "stt" and item["activity"]["state"] in ("queued", "running")
    api(db_url, mk_settings, body, hub_with(tmp_path, TURBO, LARGE))
    assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM stt_run").fetchone()[0] == 1


def test_a_cancelling_or_queued_job_blocks_a_new_start_and_finished_ones_do_not(db, db_url, mk_settings, tmp_path):
    """pipeline.start on its own pool (no app, so no runner picks up the inserted jobs)."""
    from details.db import open_pool
    from details.services import pipeline
    from details.services.models import load_registry
    from details.services.stt_runs import StartError
    from details.settings import REPO_ROOT
    s = mk_settings(db_url, DETAILS_PATHS_HF_HUB=str(hub_with(tmp_path, TURBO, LARGE)))
    registry = load_registry(REPO_ROOT / "models.toml")
    got = {}
    for status in ("queued", "running", "cancelling", "done", "failed", "cancelled"):
        rid = rec(db, s, title=status)
        db.execute("INSERT INTO job (recording_id, kind, status) VALUES (%s, 'diarize', %s)", (rid, status))

        async def go():
            pool = await open_pool(db_url)
            try:
                await pipeline.start(pool, None, registry, s, rid)    # jobs=None: a start that passes the check fails later
            except StartError as e:
                return e.status
            except AttributeError:
                return "passed the check"
            finally:
                await pool.close()
        got[status] = asyncio.run(go())
    assert got == {"queued": 409, "running": 409, "cancelling": 409, "done": "passed the check",
                   "failed": "passed the check", "cancelled": "passed the check"}
