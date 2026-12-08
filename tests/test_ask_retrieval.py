"""ask-meeting: retrieval over one transcript (pure): tokens, ~60 s windows with 50% overlap, BM25, top-k, merge, prompt
size bound. The transcript lines are made up for the tests."""
import math

import pytest

from details.llm import ask

# (start_ms, text): one line every 10 s; the interesting lines are far apart
FILLER = [(i * 10_000, f"filler line {i} about nothing much") for i in range(60)]


def with_lines(*extra):
    return sorted(FILLER + list(extra))


def test_tokens_are_normalised_words_cut_to_5_characters():
    assert ask.tokens("Αποφάσεις, POPUPS!") == ["αποφα", "popup"]
    assert ask.tokens("απόφαση") == ["αποφα"]
    assert ask.tokens("popups no") == ["popup", "no"]
    assert ask.tokens("  ") == []


def test_windows_are_about_window_s_long_with_half_overlap_and_reach_the_end():
    starts = [ms for ms, _ in FILLER]                     # 0..590 s, every 10 s
    w = ask.windows(starts, 60_000)
    assert w[0] == (0, 6) and w[1] == (3, 9)               # 0-50 s, then 30-80 s
    assert all(starts[b - 1] - starts[a] < 60_000 for a, b in w)
    assert w[-1][1] == len(starts)
    assert all(w[k + 1][0] > w[k][0] for k in range(len(w) - 1))
    assert ask.windows([], 60_000) == [] and ask.windows([5], 60_000) == [(0, 1)]


def test_a_long_gap_still_moves_forward():
    assert ask.windows([0, 200_000, 400_000], 60_000) == [(0, 1), (1, 2), (2, 3)]


def test_bm25_matches_the_formula():
    s = ask.bm25([["a", "b"], ["b", "c", "c"]], ["c"])
    idf = math.log((2 - 1 + 0.5) / (1 + 0.5) + 1)
    assert s[0] == 0
    assert s[1] == pytest.approx(idf * 2 * 2.2 / (2 + 1.2 * (1 - 0.75 + 0.75 * 3 / 2.5)))


@pytest.mark.parametrize("question,line", [
    ("Τι είπαμε για το DEPLOY;", (300_000, "Θα κάνουμε deploy την Τρίτη.")),               # English term, any case
    ("τι λέει το documentation;", (450_000, "Το documentaton είναι έτοιμο.")),              # Whisper misspelling
    ("ποια απόφαση πήραμε;", (120_000, "ΟΙ ΑΠΟΦΆΣΕΙΣ ΘΑ ΓΡΑΦΤΟΥΝ ΑΥΡΙΟ.")),                 # accents, capitals, word form
    ("what did we say about popups?", (520_000, "No popups on the first page.")),
])
def test_the_matching_part_is_sent_and_far_away_filler_is_not(question, line):
    ex = ask.retrieve(with_lines(line), question, window_s=60, top_k=6, max_chars=50_000)
    text = ask.render(ex)
    assert line[1] in text
    assert "filler line 0 about" not in text or line[0] < 60_000


def test_lines_are_prefixed_with_their_time_and_excerpts_are_in_time_order():
    lines = with_lines((300_000, "deploy one"), (100_000, "deploy two"))
    text = ask.render(ask.retrieve(lines, "deploy", window_s=60, top_k=6, max_chars=50_000))
    assert "[05:00] deploy one" in text and "[01:40] deploy two" in text
    assert text.index("deploy two") < text.index("deploy one")


def test_overlapping_windows_are_merged_into_one_excerpt():
    lines = with_lines((101_000, "budget talk"), (105_000, "budget again"))
    ex = ask.retrieve(lines, "budget", window_s=60, top_k=6, max_chars=50_000)
    assert len(ex) == 1                                        # the windows around both lines overlap: one excerpt
    starts = [ms for ms, _ in ex[0]]
    assert starts == sorted(set(starts))                       # no line twice


def test_top_k_windows_at_most():
    lines = [(i * 10_000, f"budget {i}") for i in range(200)]
    ex = ask.retrieve(lines, "budget", window_s=60, top_k=2, max_chars=50_000)
    assert sum(len(e) for e in ex) <= 2 * 6


def test_prompt_size_is_bounded_and_keeps_the_best_window():
    lines = with_lines((300_000, "deploy deploy deploy"), (100_000, "deploy once"))
    text = ask.render(ask.retrieve(lines, "deploy", window_s=60, top_k=6, max_chars=220))
    assert len(text) <= 220 and "deploy deploy deploy" in text


def test_nothing_matches_gives_no_excerpts():
    assert ask.retrieve(FILLER, "budget", window_s=60, top_k=6, max_chars=50_000) == []
    assert ask.retrieve([], "budget", window_s=60, top_k=6, max_chars=50_000) == []


def test_a_topic_said_often_is_not_thrown_away_for_the_question_words():
    lines = [(i * 10_000, f"filler {i}") for i in range(12)]
    lines[2] = (20_000, "το deploy θα γίνει την Τρίτη")
    lines[8] = (80_000, "το deploy το ξαναλέμε")
    lines[11] = (110_000, "όπως είπαμε, καφές")
    text = ask.render(ask.retrieve(lines, "τι είπαμε για το deploy;", window_s=60, top_k=6, max_chars=50_000))
    assert "θα γίνει την Τρίτη" in text


def test_a_found_answer_without_a_quote_is_rejected_so_the_model_tries_again():
    assert ask.errors({"found": True, "answer": "Yes.", "quotes": []})
    assert ask.errors({"found": True, "answer": "Yes.", "quotes": [{"quote": "  "}]})
    assert ask.errors({"found": True, "answer": "Yes.", "quotes": [{"quote": "said"}]}) == []
    assert ask.errors({"found": False, "answer": "No.", "quotes": []}) == []


def test_the_question_comes_after_the_excerpts_with_its_language_rule():
    p = ask.messages("what about it?", [[(0, "κάτι")]])[0]["content"]
    assert p.index("κάτι") < p.index("what about it?") < p.index("language of the question")
