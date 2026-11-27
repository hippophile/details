"""followup-email: the follow-up text built from the stored brief only (golden files), and its API route."""
import datetime
import pathlib

from details.llm import email
from fakes.lmstudio import FakeLMStudio
from llm_helpers import seed_run, sync_prompts
from test_llm_api import api, brief_responder, finish, post

GOLDEN = pathlib.Path(__file__).parent / "golden"
DAY = datetime.date(2026, 11, 27)


def brief(**over):
    c = {"schema_version": 1, "kind_of_recording": "meeting", "summary": "Συζήτηση για το  deploy.\nΣυμφωνήσαμε.",
         "chapters": [{"title": "Έναρξη", "quote": "q", "at_ms": 0}],
         "decisions": [{"id": "d1", "text": "Deploy σε όλα", "quote": "q1", "status": "replaced", "replaces": [], "replaced_by": "d2"},
                       {"id": "d2", "text": "Deploy πρώτα σε 2 υποκαταστήματα", "quote": "q2", "at_ms": 9000, "status": "final",
                        "replaces": ["d1"], "replaced_by": None},
                       {"id": "d3", "text": "Λάθος απόφαση", "quote": "q3", "status": "final", "replaces": [], "feedback": "wrong"}],
         "disagreements": [],
         "action_items": [{"text": "Ετοιμασία documentation", "owner": None, "due": None, "done": False, "quote": "q4"},
                          {"text": "Αποστολή προσφοράς", "owner": "Νίκος", "due": "2026-12-01", "done": False, "quote": "q5"},
                          {"text": "Ήδη έτοιμο", "owner": "Μαρία", "due": None, "done": True, "quote": "q6"}],
         "open_questions": [{"text": "Ποιο μοντέλο;", "quote": "q7", "at_ms": 6000}]}
    c.update(over)
    return c


def test_greek_golden_final_decision_open_todos_questions_and_no_quotes_or_times():
    out = email.render(brief(), "Συνάντηση ομάδας", DAY, "Greek")
    assert out == (GOLDEN / "email-el.txt").read_text()
    assert "Deploy σε όλα" not in out and "Λάθος" not in out and "Ήδη έτοιμο" not in out
    assert "q2" not in out and "[" not in out and "χωρίς υπεύθυνο" in out


def test_english_golden():
    c = brief(summary="We talked about the deploy.")
    c["decisions"][1]["text"] = "Deploy to 2 branches first"
    c["action_items"][0].update(text="Write the documentation")
    c["action_items"][1].update(text="Send the offer", owner="Nick")
    c["open_questions"][0]["text"] = "Which model?"
    out = email.render(c, "Team meeting", DAY, "English")
    assert out == (GOLDEN / "email-en.txt").read_text()
    assert "no owner yet" in out and "by 01/12/2026" in out


def test_nothing_left_says_so_and_empty_sections_are_left_out():
    c = brief(decisions=[], action_items=[{"text": "x", "owner": None, "due": None, "done": True, "quote": "q"}],
              open_questions=[], summary="Σύνοψη")
    out = email.render(c, "Μάθημα", DAY, "English")
    assert out == (GOLDEN / "email-empty.txt").read_text()
    only_q = email.render(brief(decisions=[], action_items=[]), "T", DAY, "English")
    assert "Decided:" not in only_q and "To do:" not in only_q and "Open questions:" in only_q
    assert "Nothing was decided or assigned." not in only_q


def test_is_deterministic():
    assert email.render(brief(), "T", DAY, "Greek").encode() == email.render(brief(), "T", DAY, "Greek").encode()


def test_route_409_for_notes_404_unknown_200_plain_text_in_the_runs_language(db, db_url, mk_settings):
    sync_prompts(db_url)
    _, run_id = seed_run(db, mk_settings(db_url), title="Συνάντηση ομάδας")
    fake = FakeLMStudio()
    fake.responder = brief_responder
    started = db.execute("SELECT started_at FROM recording").fetchone()[0].astimezone().strftime("%d/%m/%Y")

    async def body(c, s):
        g = await finish(c, (await (await post(c, run_id, kinds=["brief", "tags"])).json())["group_id"])
        ids = {k["kind"]: k["output"]["id"] for k in g["kinds"]}
        assert (await c.get(f"/api/outputs/{ids['tags']}/email")).status == 409
        assert (await c.get("/api/outputs/00000000-0000-0000-0000-000000000000/email")).status == 404
        r = await c.get(f"/api/outputs/{ids['brief']}/email")
        assert r.status == 200 and r.headers["Content-Type"] == "text/plain; charset=utf-8"
        t = await r.text()
        assert t.startswith(f"Subject: Συνάντηση ομάδας — follow-up ({started})\n")
        assert "Αποφασίστηκε:\n- Documentation\n" in t and "Deploy" not in t.split("Αποφασίστηκε:")[1].split("\n\n")[0]
        assert "Εκκρεμότητες:\n- Ετοιμασία documentation — Νίκος" in t
        await c.patch(f"/api/outputs/{ids['brief']}/decisions/1", json={"feedback": "wrong"})
        await c.patch(f"/api/outputs/{ids['brief']}/items/0", json={"done": True})
        t = await (await c.get(f"/api/outputs/{ids['brief']}/email")).text()
        assert "Documentation" not in t and "Nothing was decided or assigned." not in t      # the question list remains
        # the English switch wins over the Greek run
        g2 = await finish(c, (await (await post(c, run_id, kinds=["brief"], output_language="en")).json())["group_id"])
        oid = g2["kinds"][0]["output"]["id"]
        t = await (await c.get(f"/api/outputs/{oid}/email")).text()
        assert "Decided:" in t and "Αποφασίστηκε" not in t and "To do:\n- " in t
    api(db_url, mk_settings, body, fake=fake)


def test_route_reads_the_transcript_for_the_language_when_the_run_has_none(db, db_url, mk_settings):
    sync_prompts(db_url)
    _, run_id = seed_run(db, mk_settings(db_url), language=None)
    fake = FakeLMStudio()
    fake.responder = brief_responder

    async def body(c, s):
        g = await finish(c, (await (await post(c, run_id, kinds=["brief"])).json())["group_id"])
        t = await (await c.get(f"/api/outputs/{g['kinds'][0]['output']['id']}/email")).text()
        assert "Αποφασίστηκε:" in t
    api(db_url, mk_settings, body, fake=fake)
