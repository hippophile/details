"""ask-meeting: question -> job -> stored answer with located quotes. Fakes only; the transcript is made up."""
import asyncio, shutil, subprocess, sys, uuid

import pytest

from conftest import client_for
from details import app as app_mod
from details.app import create_app
from details.settings import REPO_ROOT
from diar_helpers import insert_diar_run
from fakes.lmstudio import FakeLMStudio, FakeMemInfo
from jobs_helpers import wait_until
from llm_helpers import kind_of, seed_run

SEGS = ["Good morning, let us start.", "No popups on the first page.", "Anna writes the test plan.",
        "There is a risk with the old data."]
FOUND = {"answer": "No popups on the first page.", "found": True,
         "quotes": [{"quote": "No popups on the first page"}, {"quote": "words nobody said"}]}


def api(db_url, mk_settings, body, reply=FOUND):
    fake = FakeLMStudio()
    fake.responder = lambda b: reply

    async def run():
        url = await fake.start_http()
        s = mk_settings(db_url, DETAILS_LMSTUDIO_URL=url, DETAILS_RUNNER_CANCEL_GRACE_S="1")
        try:
            async with client_for(create_app(s, lm_transport=fake, meminfo=FakeMemInfo())) as c:
                await body(c, fake)
        finally:
            await fake.stop_http()
    asyncio.run(asyncio.wait_for(run(), 40))


async def ask(c, run_id, text, model_id="gemma-cheap"):
    return await c.post(f"/api/stt-runs/{run_id}/questions", json={"text": text, "model_id": model_id})


async def answered(c, rid):
    async def done():
        q = (await (await c.get(f"/api/recordings/{rid}/questions")).json())[0]
        return q if q["status"] in ("done", "failed", "cancelled") else None
    return await wait_until(done, what="question answered")


def test_the_ask_step_module_is_registered():
    assert "details.runner.steps_ask" in app_mod.STEP_MODULES


def test_answer_is_stored_with_the_moment_of_each_found_quote(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS, language="en")

    async def body(c, fake):
        r = await ask(c, run_id, "what did we say about popups?")
        assert r.status == 202
        j = await r.json()
        q = await answered(c, rid)
        assert q["status"] == "done" and q["id"] == j["question_id"] and q["stt_run_id"] == run_id, q
        assert q["text"] == "what did we say about popups?" and q["answer"]["found"] is True
        first, second = q["answer"]["quotes"]
        assert first["verified"] is True and first["at_ms"] == 1000
        assert second["verified"] is False and "at_ms" not in second
        job = await (await c.get(f"/api/jobs/{j['job_id']}")).json()
        assert job["kind"] == "ask" and [s["name"] for s in job["steps"]] == ["lm_load", "ask", "lm_unload"]
        assert job["params"]["model_id"] == "gemma-cheap"
        assert [kind_of(b) for b in fake.requests] == ["ask"]
        assert "[00:01] No popups on the first page." in fake.requests[0]["messages"][0]["content"]
    api(db_url, mk_settings, body)


def test_speaker_names_are_in_the_excerpts_and_quotes_still_found(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS, language="en")
    insert_diar_run(db, rid, turns=[("SPEAKER_00", 0, 4000)], names={1: "Anna"}, audio_ms=4000)

    async def body(c, fake):
        assert (await ask(c, run_id, "popups?")).status == 202
        q = await answered(c, rid)
        assert "[00:01] Anna: No popups on the first page." in fake.requests[0]["messages"][0]["content"]
        assert q["answer"]["quotes"][0]["at_ms"] == 1000
    api(db_url, mk_settings, body)


def test_a_repeated_phrase_is_placed_where_the_excerpt_said_it(db, db_url, mk_settings):
    segs = ["yes I agree"] + [f"filler {i}" for i in range(200)] + ["About the popups:", "yes I agree"]
    rid, run_id = seed_run(db, mk_settings(db_url), segs=segs, language="en")

    async def body(c, fake):
        assert (await ask(c, run_id, "popups?")).status == 202
        q = await answered(c, rid)
        assert q["answer"]["quotes"][0]["at_ms"] == 202_000
    api(db_url, mk_settings, body, reply={"answer": "Agreed.", "found": True, "quotes": [{"quote": "yes I agree"}]})


def test_no_matching_words_means_not_found_without_a_model_call(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS, language="en")

    async def body(c, fake):
        assert (await ask(c, run_id, "budget?")).status == 202
        q = await answered(c, rid)
        assert q["status"] == "done" and q["answer"]["found"] is False and q["answer"]["quotes"] == []
        assert fake.requests == []
    api(db_url, mk_settings, body)


def test_an_answer_without_a_quote_twice_is_not_shown_and_does_not_fail(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS, language="en")

    async def body(c, fake):
        assert (await ask(c, run_id, "popups?")).status == 202
        q = await answered(c, rid)
        assert q["status"] == "done", q
        assert q["answer"] == {"found": False, "unbacked": True, "answer": "", "quotes": []}
        assert len(fake.requests) == 2
    api(db_url, mk_settings, body, reply={"answer": "Nobody.", "found": True, "quotes": []})


def test_a_model_that_never_answers_in_shape_fails_the_question(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS, language="en")

    async def body(c, fake):
        assert (await ask(c, run_id, "popups?")).status == 202
        q = await answered(c, rid)
        assert q["status"] == "failed" and q["error"] and q["answer"] is None
        assert len(fake.requests) == 2
    api(db_url, mk_settings, body, reply={"nonsense": 1})


def test_refusals_store_nothing(db, db_url, mk_settings):
    _, run_id = seed_run(db, mk_settings(db_url), segs=SEGS)
    _, unfinished = seed_run(db, mk_settings(db_url), segs=[], status="failed", title="other")

    async def body(c, fake):
        for rid, payload, want in ((str(uuid.uuid4()), {"text": "x", "model_id": "gemma-cheap"}, 404),
                                   (run_id, {"text": "   ", "model_id": "gemma-cheap"}, 422),
                                   (run_id, {"text": "x" * 501, "model_id": "gemma-cheap"}, 422),
                                   (run_id, {"text": "x", "model_id": "nope"}, 422),
                                   (run_id, [], 422),
                                   (unfinished, {"text": "x", "model_id": "gemma-cheap"}, 409)):
            r = await c.post(f"/api/stt-runs/{rid}/questions", json=payload)
            assert r.status == want, (payload, r.status, await r.text())
    api(db_url, mk_settings, body)
    assert db.execute("SELECT count(*) FROM question").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 0


def test_page_has_the_ask_card(mk_settings):
    async def run():
        async with client_for(create_app(mk_settings())) as c:
            return [await (await c.get(p)).text() for p in ("/analyse", "/analyse/ask.js", "/analyse/analyse.js")]
    html, js, main = asyncio.run(run())
    for needle in ('id="askCard"', 'id="askText"', 'id="askModel"', 'id="askGo"', "/analyse/ask.js"):
        assert needle in html, needle
    assert "/questions" in js and "innerHTML" not in js and "window.Ask" in main


def test_node_ask_view():
    node = shutil.which("node")
    if not node:
        sys.__stderr__.write("\nSKIP: node not found (ask JS tests not run)\n")
        pytest.skip("node not found")
    r = subprocess.run([node, "--test", str(REPO_ROOT / "tests" / "js" / "ask.test.mjs")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
