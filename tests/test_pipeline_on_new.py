"""one-click-brief: [pipeline] on_new starts the chain after a take is saved or a file is imported; never otherwise."""
import asyncio

from conftest import _test_url, client_for
from details.app import create_app
from fakes.lmstudio import FakeLMStudio, FakeMemInfo
from jobs_helpers import wait_until
from library_helpers import make_media, need_ffmpeg
from llm_helpers import good_responder
from stt_helpers import LARGE, TURBO, fake_worker_env, hub_with
from test_library_import import form
from test_recording_ws import send_audio, start


def with_app(mk_settings, fn, hub, **env):
    fake = FakeLMStudio()
    fake.responder = good_responder

    async def go():
        url = await fake.start_http()
        s = mk_settings(_test_url(), DETAILS_STT_PLUGINS="fakes.stt", DETAILS_RUNNER_CANCEL_GRACE_S="1",
                        DETAILS_LMSTUDIO_URL=url, DETAILS_PATHS_HF_HUB=str(hub), **env)
        try:
            async with client_for(create_app(s, lm_transport=fake, meminfo=FakeMemInfo())) as c:
                return await fn(c, s)
        finally:
            await fake.stop_http()
    return asyncio.run(asyncio.wait_for(go(), 60))


def chain_jobs(db):
    return db.execute("SELECT j.recording_id, j.steps->1->>'name' FROM job j WHERE j.kind='stt'").fetchall()


async def import_one(c, src):
    r = await c.post("/api/recordings/import", data=form(src))
    return r.status, await r.json()


def test_import_with_on_new_starts_the_pipeline(db, mk_settings, tmp_path, monkeypatch):
    need_ffmpeg()
    fake_worker_env(monkeypatch, tmp_path)
    src = make_media(tmp_path / "a.m4a", seconds=2)
    st, j = with_app(mk_settings, lambda c, s: import_one(c, src), hub_with(tmp_path, TURBO, LARGE),
                     DETAILS_PIPELINE_ON_NEW="true")
    assert st == 201
    assert [(str(r), n) for r, n in chain_jobs(db)] == [(j["id"], "then_analyse")]
    assert db.execute("SELECT model_id, settings->'also' FROM stt_run").fetchone() == ("whisper-large", ["en", "de"])


def test_import_without_on_new_starts_nothing(db, mk_settings, tmp_path):
    need_ffmpeg()
    src = make_media(tmp_path / "a.m4a", seconds=2)
    st, _ = with_app(mk_settings, lambda c, s: import_one(c, src), hub_with(tmp_path, TURBO, LARGE))
    assert st == 201 and db.execute("SELECT count(*) FROM job").fetchone()[0] == 0


def test_failing_start_never_fails_the_import(db, mk_settings, tmp_path):
    need_ffmpeg()
    src = make_media(tmp_path / "a.m4a", seconds=2)
    st, j = with_app(mk_settings, lambda c, s: import_one(c, src), hub_with(tmp_path, TURBO),    # large not installed
                     DETAILS_PIPELINE_ON_NEW="true")
    assert st == 201 and db.execute("SELECT count(*) FROM recording").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM stt_run").fetchone()[0] == 0


async def take(c, s):
    ws = await c.ws_connect("/api/record/ws")
    rid = (await start(ws))["recording_id"]
    await send_audio(ws, 1)
    await ws.send_json({"type": "stop"})
    return rid, await ws.receive_json()


def test_record_stop_with_on_new_starts_the_pipeline(db, mk_settings, tmp_path, monkeypatch):
    fake_worker_env(monkeypatch, tmp_path)
    rid, saved = with_app(mk_settings, take, hub_with(tmp_path, TURBO, LARGE), DETAILS_PIPELINE_ON_NEW="true")
    assert saved["type"] == "saved"
    assert [(str(r), n) for r, n in chain_jobs(db)] == [(rid, "then_analyse")]


def test_record_stop_failing_start_still_saves(db, mk_settings, tmp_path):
    rid, saved = with_app(mk_settings, take, hub_with(tmp_path, TURBO), DETAILS_PIPELINE_ON_NEW="true")
    assert saved["type"] == "saved" and saved["recording"]["id"] == rid
    assert db.execute("SELECT count(*) FROM recording").fetchone()[0] == 1
    assert db.execute("SELECT count(*) FROM stt_run").fetchone()[0] == 0


def test_record_stop_without_on_new_starts_nothing(db, mk_settings, tmp_path):
    _, saved = with_app(mk_settings, take, hub_with(tmp_path, TURBO, LARGE))
    assert saved["type"] == "saved" and db.execute("SELECT count(*) FROM job").fetchone()[0] == 0


def test_interrupted_take_does_not_start_it(db, mk_settings, tmp_path):
    async def fn(c, s):
        ws = await c.ws_connect("/api/record/ws")
        await start(ws)
        await send_audio(ws, 1)
        await ws.close()
        await wait_until(lambda: db.execute("SELECT count(*) FROM recording").fetchone()[0] == 1, what="auto-finalized")
        await asyncio.sleep(0.3)
    with_app(mk_settings, fn, hub_with(tmp_path, TURBO, LARGE), DETAILS_PIPELINE_ON_NEW="true",
             DETAILS_RECORD_GRACE_S="0.2")
    assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 0
