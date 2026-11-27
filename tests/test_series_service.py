"""meeting-series: the pure rules of services/series.py."""
from details.services import series

SEGS = [(0, "Καλημέρα σε όλους"), (3000, "Ο Νίκος θα ετοιμάσει το documentation"), (6000, "Ποιο μοντέλο θα χρησιμοποιήσουμε")]
CONTENT = {"action_items": [
    {"text": "a", "owner": "Νίκος", "due": "2026-11-20", "done": True, "quote": "Καλημέρα"},
    {"text": "b", "owner": None, "due": None, "done": False, "quote": "ετοιμάσει το documentation"},
    {"text": "c", "owner": None, "due": None, "quote": "not said"}],
    "open_questions": [{"text": "q1", "quote": "Ποιο μοντέλο"}, {"text": "q2", "quote": ""}]}


def test_open_items_skip_done_keep_index_and_locate():
    todos, qs = series.open_items(CONTENT, SEGS, "out-1", "run-1")
    assert [(t["idx"], t["text"], t["at_ms"]) for t in todos] == [(1, "b", 3000), (2, "c", None)]
    assert [(q["idx"], q["text"], q["at_ms"]) for q in qs] == [(0, "q1", 6000), (1, "q2", None)]
    assert all(i["output_id"] == "out-1" and i["stt_run_id"] == "run-1" for i in todos + qs)
    assert todos[0]["owner"] is None and todos[0]["due"] is None


def test_open_items_only_literal_true_counts_as_done_and_empty_content_is_fine():
    c = {"action_items": [{"text": "x", "done": "yes"}], "open_questions": []}
    assert [t["idx"] for t in series.open_items(c, [], "o", "r")[0]] == [0]
    assert series.open_items({}, [], "o", "r") == ([], [])


def test_clean_series():
    assert series.clean_series("  Weekly  ") == "Weekly"
    assert series.clean_series("Café") == "Café"
    assert series.clean_series("   ") is None and series.clean_series(None) is None and series.clean_series("") is None
    assert series.clean_series("x" * 80) == "x" * 80
    for bad in ("x" * 81, 5, "a\x00b", "a\tb", "a\x7fb", ["x"], True):
        try:
            series.clean_series(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} should be refused")
