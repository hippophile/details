"""compare-runs: output_counts table (pure)."""
import pytest

from compare_helpers import good_checklist
from details.services.comparison import output_counts
from llm_helpers import good


def test_debrief_counts_and_unverified():
    c = good("debrief")
    c["risks"].append({"text": "x", "severity": "low", "quote": "q", "verified": False})
    c["decisions"][0]["verified"] = True
    assert output_counts("debrief", c) == {"decisions": 1, "action_items": 1, "risks": 2, "open_questions": 1,
                                           "unverified": 1}


def test_notes_counts_sections_and_bullets():
    c = good("notes")
    c["sections"].append({"heading": "h", "bullets": [{"text": "a", "quote": "q", "verified": False},
                                                       {"text": "b", "quote": "q"}]})
    assert output_counts("notes", c) == {"sections": 2, "bullets": 3, "unverified": 1}


def test_checklist_items_done_unverified():
    c = good_checklist(5, 2)
    c["items"][4]["verified"] = False
    assert output_counts("checklist", c) == {"items": 5, "done": 2, "with_due": 0, "unverified": 1}


def test_tags_counts():
    c = good("tags")
    c["tags"][0]["verified"] = False
    assert output_counts("tags", c) == {"tags": 2, "unverified": 1}


@pytest.mark.parametrize("kind", ["brief", "debrief", "notes", "checklist", "tags"])
def test_empty_or_odd_content_never_raises(kind):
    counts = output_counts(kind, {})
    assert counts["unverified"] == 0 and all(v == 0 for v in counts.values())
    assert output_counts(kind, None)["unverified"] == 0


def test_checklist_with_due_counts_items_that_have_a_due_date():
    c = good_checklist(4, 0)
    c["items"][0]["due"] = "2026-11-12"
    c["items"][2]["due"] = "2026-12-01"
    assert output_counts("checklist", c)["with_due"] == 2
    assert output_counts("checklist", good_checklist(3, 1))["with_due"] == 0


def test_brief_counts_final_replaced_open_settled_and_unverified():
    c = good("brief")
    c["decisions"] = [{"id": "d1", "text": "a", "quote": "q", "status": "replaced", "verified": True},
                      {"id": "d2", "text": "b", "quote": "q", "status": "final", "verified": False},
                      {"id": "d3", "text": "c", "quote": "q", "status": "final"}]
    pos = lambda v: {"who": None, "stance": "s", "quote": "q", "verified": v}
    c["disagreements"] = [{"id": "x1", "topic": "t", "settled_by": "d3", "positions": [pos(True), pos(False)]},
                          {"id": "x2", "topic": "u", "settled_by": None, "positions": [pos(True), pos(True)]}]
    assert output_counts("brief", c) == {
        "decisions_final": 2, "decisions_replaced": 1, "disagreements_open": 1, "disagreements_settled": 1,
        "action_items": 1, "open_questions": 1, "chapters": 2, "marked_wrong": 0, "unverified": 2}


def test_brief_marked_wrong_counts_final_and_replaced_and_final_count_excludes_them():
    c = good("brief")
    c["decisions"] = [{"id": "d1", "text": "a", "quote": "q", "status": "replaced", "feedback": "wrong"},
                      {"id": "d2", "text": "b", "quote": "q", "status": "final", "feedback": "wrong"},
                      {"id": "d3", "text": "c", "quote": "q", "status": "final", "feedback": "right"},
                      {"id": "d4", "text": "d", "quote": "q", "status": "final"}]
    n = output_counts("brief", c)
    assert n["marked_wrong"] == 2 and n["decisions_final"] == 2 and n["decisions_replaced"] == 1
