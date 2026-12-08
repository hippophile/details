"""quote-support-check: does each found quote back its item? Pairs per kind, batches of 15, one retry, missing pair =
unchecked, storage on the right items (never removing or editing one), API, Markdown marker, page badges.
Fakes only (ScriptedChat, FakeLMStudio in HTTP mode); the transcript and items are made up for the tests."""
import asyncio, json, re, shutil, subprocess, sys, uuid

import pytest
from psycopg.types.json import Jsonb

from conftest import client_for
from details import app as app_mod
from details.app import create_app
from details.llm import markdown, schemas, support
from details.settings import REPO_ROOT
from fakes.lmstudio import FakeLMStudio, FakeMemInfo
from jobs_helpers import wait_until
from llm_helpers import ScriptedChat, good, kind_of, seed_run

SEGS = ["Good morning, let us start.", "The release stays on Monday, not Friday.", "Anna writes the test plan.",
        "There is a risk with the old data.", "Who owns the budget is still open."]


def found(c):
    """Mark every quote found (verified) the way the analyse step stores it."""
    def walk(n):
        if isinstance(n, dict):
            if "quote" in n:
                n["verified"] = True
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(c)
    return c


def brief():
    c = good("brief")
    c["disagreements"] = [{"topic": "Release day", "positions": [
        {"who": None, "stance": "Friday", "quote": "not Friday"}, {"who": None, "stance": "Monday", "quote": "stays on Monday"}]}]
    return found(c)


# ---- pairs: the claim field table ------------------------------------------------------------------------------

def test_pairs_follow_the_claim_field_table_for_every_kind():
    d = found(good("debrief"))
    assert [(p["path"], p["claim"]) for p in support.pairs("debrief", d)] == [
        (("decisions", 0), d["decisions"][0]["text"]), (("action_items", 0), d["action_items"][0]["text"]),
        (("risks", 0), d["risks"][0]["text"]), (("open_questions", 0), d["open_questions"][0]["text"])]
    n = found(good("notes"))
    assert [(p["path"], p["claim"], p["quote"]) for p in support.pairs("notes", n)] == [
        (("sections", 0, "bullets", 0), n["sections"][0]["bullets"][0]["text"], n["sections"][0]["bullets"][0]["quote"])]
    assert [p["path"] for p in support.pairs("checklist", found(good("checklist")))] == [("items", 0), ("items", 1), ("items", 2)]
    assert [p["claim"] for p in support.pairs("tags", found(good("tags")))] == ["deploy", "gdpr"]
    b = brief()
    got = [(p["path"], p["claim"]) for p in support.pairs("brief", b)]
    assert (("decisions", 0), b["decisions"][0]["text"]) in got
    assert (("action_items", 0), b["action_items"][0]["text"]) in got
    assert (("open_questions", 0), b["open_questions"][0]["text"]) in got
    assert (("chapters", 0), b["chapters"][0]["title"]) in got and (("chapters", 1), b["chapters"][1]["title"]) in got
    assert (("disagreements", 0, "positions", 1), "Release day: Monday") in got
    assert len(got) == 1 + 1 + 1 + 2 + 2


def test_only_items_with_a_found_quote_are_checked():
    c = found(good("checklist"))
    c["items"][1]["verified"] = False
    del c["items"][2]["verified"]
    c["items"][0]["at_ms"] = None                       # the time does not matter, only `verified: true`
    assert [p["path"] for p in support.pairs("checklist", c)] == [("items", 0)]
    assert support.pairs("checklist", good("checklist")) == []


# ---- batches, missing pair, retry -----------------------------------------------------------------------------

def numbers(call):
    """The pair numbers sent in one call (one JSON object per line in the prompt)."""
    return [json.loads(l)["n"] for l in call["messages"][0]["content"].splitlines() if l.startswith('{"n"')]


def answer_all(verdict="supports", skip=()):
    return lambda call: {"verdicts": [{"n": n, "verdict": verdict, "reason": "ok"} for n in numbers(call) if n not in skip]}


def items(k):
    return [{"path": ("items", i), "claim": f"claim {i}", "quote": f"quote {i}"} for i in range(k)]


def go(coro):
    return asyncio.run(asyncio.wait_for(coro, 20))


def test_31_pairs_go_in_3_calls_of_15_15_and_1():
    chat = ScriptedChat(default=answer_all())
    verdicts, attempts = go(support.check(chat, items(31), max_tokens=900))
    assert [len(numbers(c)) for c in chat.calls] == [15, 15, 1]
    assert {c["kind"] for c in chat.calls} == {"support"} and chat.calls[0]["max_tokens"] == 900
    assert len(verdicts) == 31 and {v["verdict"] for v in verdicts} == {"supports"} and len(attempts) == 3


def test_a_pair_missing_from_the_reply_is_unchecked():
    chat = ScriptedChat(answer_all(skip=(15,)))
    verdicts, _ = go(support.check(chat, items(15), max_tokens=900))
    assert [v["verdict"] for v in verdicts[:14]] == ["supports"] * 14
    assert verdicts[14]["verdict"] == "unchecked" and verdicts[14]["reason"]
    assert len(chat.calls) == 1                          # a missing pair is not a reason to retry


def test_an_invalid_reply_is_retried_once_with_the_error():
    chat = ScriptedChat("{not json", answer_all("partly"))
    verdicts, attempts = go(support.check(chat, items(3), max_tokens=900))
    assert len(chat.calls) == 2 and [a.valid for a in attempts] == [False, True]
    assert chat.calls[1]["messages"][-2] == {"role": "assistant", "content": "{not json"}
    assert [v["verdict"] for v in verdicts] == ["partly"] * 3


@pytest.mark.parametrize("bad", [
    {"verdicts": [{"n": 99, "verdict": "no", "reason": "x"}]},                                   # not a pair number
    {"verdicts": [{"n": 1, "verdict": "no", "reason": "x"}, {"n": 1, "verdict": "partly", "reason": "y"}]},   # twice
    {"verdicts": [{"n": 1, "verdict": "maybe", "reason": "x"}]},                                 # not a verdict
])
def test_unknown_twice_or_odd_verdicts_are_invalid_and_retried(bad):
    chat = ScriptedChat(bad, answer_all("no"))
    verdicts, _ = go(support.check(chat, items(2), max_tokens=900))
    assert len(chat.calls) == 2 and [v["verdict"] for v in verdicts] == ["no", "no"]


def test_two_invalid_replies_leave_that_batch_unchecked_and_the_next_batch_still_runs():
    chat = ScriptedChat("{bad", "{still bad", answer_all())
    verdicts, _ = go(support.check(chat, items(16), max_tokens=900))
    assert len(chat.calls) == 3
    assert {v["verdict"] for v in verdicts[:15]} == {"unchecked"} and verdicts[15]["verdict"] == "supports"


def test_prompt_sends_claim_and_quote_and_asks_for_a_short_reason_in_the_claims_language():
    chat = ScriptedChat(default=answer_all())
    go(support.check(chat, [{"path": ("x", 0), "claim": "Η κυκλοφορία πάει Παρασκευή", "quote": "μένει Δευτέρα"}], max_tokens=900))
    p = chat.calls[0]["messages"][0]["content"]
    assert "Η κυκλοφορία πάει Παρασκευή" in p and "μένει Δευτέρα" in p
    assert "supports" in p and "partly" in p and '"no"' in p and "15 words" in p and "same language as the claim" in p
    assert chat.calls[0]["schema"]["properties"]["verdicts"]["items"]["properties"]["verdict"]["enum"] == ["supports", "partly", "no"]


# ---- schemas -------------------------------------------------------------------------------------------------

SUP = {"verdict": "no", "reason": "the quote says the opposite"}


@pytest.mark.parametrize("kind,path", [("debrief", ("decisions", 0)), ("debrief", ("action_items", 0)), ("debrief", ("risks", 0)),
                                       ("debrief", ("open_questions", 0)), ("notes", ("sections", 0, "bullets", 0)),
                                       ("checklist", ("items", 0)), ("tags", ("tags", 0)), ("brief", ("decisions", 0)),
                                       ("brief", ("action_items", 0)), ("brief", ("open_questions", 0)), ("brief", ("chapters", 0)),
                                       ("brief", ("disagreements", 0, "positions", 0))])
def test_support_is_a_stored_field_never_asked_of_the_model(kind, path):
    c = brief() if kind == "brief" else found(good(kind))
    node = c
    for k in path:
        node = node[k]
    node["support"] = dict(SUP)
    assert schemas.validate(kind, c, stored=True) == []
    assert schemas.validate(kind, c)                                  # the model may not send it
    node["support"] = {"verdict": "unchecked", "reason": ""}
    assert schemas.validate(kind, c, stored=True) == []
    node["support"] = {"verdict": "maybe", "reason": "x"}
    assert schemas.validate(kind, c, stored=True)
    assert "support" in schemas.CODE_FIELDS and "support" not in json.dumps(schemas.model_schema(kind))


# ---- Markdown ------------------------------------------------------------------------------------------------

def test_markdown_marks_a_quote_that_does_not_support_its_item():
    n = found(good("notes"))
    n["sections"][0]["bullets"][0]["support"] = dict(SUP)
    assert "(quote does not support this)" in markdown.render_output("notes", n)
    n["sections"][0]["bullets"][0]["support"] = {"verdict": "supports", "reason": "same words"}
    assert "does not support" not in markdown.render_output("notes", n)
    b = brief()
    b["decisions"][0].update(id="d1", status="final", replaces=[], replaced_by=None, support=dict(SUP))
    b["chapters"][1]["support"] = dict(SUP)
    b["disagreements"][0]["positions"][0]["support"] = dict(SUP)
    md = markdown.render_output("brief", b)
    assert md.count("quote does not support this") == 3
    t = found(good("tags"))
    t["tags"][0]["support"] = {"verdict": "partly", "reason": "close"}
    assert "support" not in markdown.render_output("tags", t)


# ---- step + API on the real app --------------------------------------------------------------------------------

def test_the_support_step_module_is_registered():
    assert "details.runner.steps_support" in app_mod.STEP_MODULES


def seed_group(db, run_id, contents, model_id="gemma-cheap", status="done"):
    """One analysis group (done runs + outputs) written straight to the DB. -> (group_id, {kind: output_id})."""
    gid, outs = str(uuid.uuid4()), {}
    for kind, content in contents.items():
        aid = db.execute("INSERT INTO analysis_run (group_id, stt_run_id, kind, model_id, status, schema_valid, created_at) "
                         "VALUES (%s,%s,%s,%s,%s,true,clock_timestamp()) RETURNING id", (gid, run_id, kind, model_id, status)).fetchone()[0]
        if content is not None:
            outs[kind] = str(db.execute("INSERT INTO output (analysis_run_id, kind, schema_version, content) VALUES (%s,%s,1,%s) "
                                        "RETURNING id", (aid, kind, Jsonb(content))).fetchone()[0])
    return gid, outs


def judge(body):
    """FakeLMStudio responder for support calls: a claim naming Friday is contradicted, the rest is supported."""
    assert kind_of(body) == "support"
    pairs = [json.loads(l) for l in body["messages"][0]["content"].splitlines() if l.startswith('{"n"')]
    return {"verdicts": [{"n": p["n"], "verdict": "no" if "Friday" in p["claim"] else "supports",
                          "reason": "says Monday" if "Friday" in p["claim"] else "same point"} for p in pairs]}


def api(db_url, mk_settings, body, responder=judge):
    fake = FakeLMStudio()
    fake.responder = responder

    async def run():
        url = await fake.start_http()
        s = mk_settings(db_url, DETAILS_LMSTUDIO_URL=url, DETAILS_RUNNER_CANCEL_GRACE_S="1")
        try:
            async with client_for(create_app(s, lm_transport=fake, meminfo=FakeMemInfo())) as c:
                await body(c, fake)
        finally:
            await fake.stop_http()
    asyncio.run(asyncio.wait_for(run(), 40))


async def job_end(c, jid):
    async def done():
        j = await (await c.get(f"/api/jobs/{jid}")).json()
        return j if j["status"] in ("done", "failed", "cancelled") else None
    return await wait_until(done, what="support job finished")


def contents(db, gid):
    return {r[0]: r[1] for r in db.execute("SELECT o.kind, o.content FROM output o JOIN analysis_run a ON a.id=o.analysis_run_id "
                                           "WHERE a.group_id=%s", (gid,)).fetchall()}


def mixed():
    notes = found(good("notes"))
    notes["sections"][0]["bullets"] = [{"text": "The release moves to Friday", "quote": "stays on Monday", "verified": True},
                                       {"text": "Anna writes the test plan", "quote": "Anna writes the test plan", "verified": True},
                                       {"text": "Budget agreed", "quote": "the budget was agreed", "verified": False}]
    check = found(good("checklist"))
    check["items"][1]["done"] = True
    return {"notes": notes, "checklist": check, "tags": found(good("tags")), "brief": brief(), "debrief": found(good("debrief"))}


def test_check_quotes_stores_verdicts_on_the_right_items_across_kinds_and_keeps_every_item(db, db_url, mk_settings):
    _, run_id = seed_run(db, mk_settings(db_url), segs=SEGS)
    before = mixed()
    gid, _ = seed_group(db, run_id, before)

    async def body(c, fake):
        r = await c.post(f"/api/analyses/{gid}/support", json={})
        assert r.status == 202
        jid = (await r.json())["job_id"]
        j = await job_end(c, jid)
        assert j["status"] == "done", j
        assert [s["name"] for s in j["steps"]] == ["lm_load", "support_check", "lm_unload"] and j["kind"] == "support"
        assert j["steps"][0]["params"]["model_id"] == "gemma-cheap" and j["params"]["model_id"] == "gemma-cheap"
        assert {kind_of(b) for b in fake.requests} == {"support"}
        g = await (await c.get(f"/api/analyses/{gid}")).json()
        notes = next(k for k in g["kinds"] if k["kind"] == "notes")["output"]["content"]
        b = notes["sections"][0]["bullets"]
        assert b[0]["support"] == {"verdict": "no", "reason": "says Monday"}
        assert b[1]["support"]["verdict"] == "supports" and "support" not in b[2]
    api(db_url, mk_settings, body)
    after = contents(db, gid)
    pairs = sum(len(support.pairs(k, c)) for k, c in before.items())
    seen = sum(1 for k, c in after.items() for p in support.pairs(k, c) if "support" in _at(c, p["path"]))
    assert seen == pairs
    pos = after["brief"]["disagreements"][0]["positions"]
    assert pos[0]["support"]["verdict"] == "no" and pos[1]["support"]["verdict"] == "supports"
    assert after["checklist"]["items"][1]["done"] is True               # other fields untouched
    for k, c in after.items():                                          # a verdict never removes or edits an item
        assert strip(c) == strip(before[k]), k
        assert schemas.validate(k, c, stored=True) == [], k


def _at(c, path):
    for k in path:
        c = c[k]
    return c


def strip(n):
    if isinstance(n, dict):
        return {k: strip(v) for k, v in n.items() if k != "support"}
    if isinstance(n, list):
        return [strip(v) for v in n]
    return n


def test_a_second_check_replaces_the_verdicts(db, db_url, mk_settings):
    _, run_id = seed_run(db, mk_settings(db_url), segs=SEGS)
    gid, _ = seed_group(db, run_id, {"tags": found(good("tags"))})
    answers = iter(["no", "partly"])

    def responder(body):
        v = next(answers)
        pairs = [json.loads(l) for l in body["messages"][0]["content"].splitlines() if l.startswith('{"n"')]
        return {"verdicts": [{"n": p["n"], "verdict": v, "reason": v} for p in pairs]}

    async def body(c, fake):
        for _ in range(2):
            j = await job_end(c, (await (await c.post(f"/api/analyses/{gid}/support", json={})).json())["job_id"])
            assert j["status"] == "done"
    api(db_url, mk_settings, body, responder)
    assert [t["support"] for t in contents(db, gid)["tags"]["tags"]] == [{"verdict": "partly", "reason": "partly"}] * 2


def test_api_refusals_enqueue_nothing(db, db_url, mk_settings):
    _, run_id = seed_run(db, mk_settings(db_url), segs=SEGS)
    done, _ = seed_group(db, run_id, {"tags": found(good("tags"))})
    busy, _ = seed_group(db, run_id, {"tags": found(good("tags")), "notes": None})
    db.execute("UPDATE analysis_run SET status='running' WHERE group_id=%s AND kind='notes'", (busy,))
    empty, _ = seed_group(db, run_id, {"tags": good("tags")})               # no quote was found: nothing to check

    async def body(c, fake):
        cases = [(str(uuid.uuid4()), {}, 404), ("not-a-uuid", {}, 404), (busy, {}, 409),
                 (done, {"model_id": "nope"}, 422), (done, {"model_id": "whisper-large"}, 422), (done, [], 422),
                 (empty, {}, 422)]
        for gid, payload, want in cases:
            r = await c.post(f"/api/analyses/{gid}/support", json=payload)
            assert r.status == want, (gid, payload, r.status, await r.text())
            assert (await r.json())["error"]
    api(db_url, mk_settings, body)
    assert db.execute("SELECT count(*) FROM job").fetchone()[0] == 0


def test_a_check_already_queued_or_running_answers_409_and_a_chosen_model_is_used(db, db_url, mk_settings):
    rid, run_id = seed_run(db, mk_settings(db_url), segs=SEGS)
    gid, _ = seed_group(db, run_id, {"tags": found(good("tags"))})

    async def body(c, fake):
        db.execute("INSERT INTO job (kind, recording_id, params, steps, status) VALUES ('support', %s, %s, %s, 'running')",
                   (rid, Jsonb({"group_id": gid, "model_id": "gemma-cheap"}), Jsonb([{"name": "support_check", "params": {}}])))
        r = await c.post(f"/api/analyses/{gid}/support", json={})
        assert r.status == 409 and "already" in (await r.json())["error"]
        db.execute("UPDATE job SET status='done'")
        r = await c.post(f"/api/analyses/{gid}/support", json={"model_id": "gemma-nice"})
        assert r.status == 202
        j = await (await c.get(f"/api/jobs/{(await r.json())['job_id']}")).json()
        assert j["steps"][0]["params"] == {"model_id": "gemma-nice"} and j["params"]["model_id"] == "gemma-nice"
    api(db_url, mk_settings, body)


# ---- page ----------------------------------------------------------------------------------------------------

def fetch(mk_settings, *paths):
    async def run():
        async with client_for(create_app(mk_settings())) as c:
            return [await (await c.get(p)).text() for p in paths]
    return asyncio.run(run())


def test_write_up_card_has_a_check_quotes_button_wired_to_the_support_route(mk_settings):
    html, js, css = fetch(mk_settings, "/analyse", "/analyse/outputs.js", "/analyse/outputs.css")
    assert re.search(r'<button[^>]*id="aiSupport"[^>]*>Check quotes</button>', html)
    for needle in ("/support", "supportBadge", "supportLine", "aiSupport"):
        assert needle in js, needle
    assert ".sup" in css and "innerHTML" not in js


def test_node_support_badges():
    node = shutil.which("node")
    if not node:
        sys.__stderr__.write("\nSKIP: node not found (support badge JS tests not run)\n")
        pytest.skip("node not found")
    r = subprocess.run([node, "--test", str(REPO_ROOT / "tests" / "js" / "support.test.mjs")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
