"""Follow-up email text from a stored brief only (deterministic; no model call, nothing is sent). Left out: decisions that
were replaced or marked wrong, ticked to-dos, quotes and times. Headings follow the write-up's language ('Greek' or English)."""
WORDS = {"Greek": {"decided": "Αποφασίστηκε", "todo": "Εκκρεμότητες", "questions": "Ανοιχτά ερωτήματα",
                   "no_owner": "χωρίς υπεύθυνο", "by": "έως"},
         "English": {"decided": "Decided", "todo": "To do", "questions": "Open questions",
                     "no_owner": "no owner yet", "by": "by"}}


def _one(s):
    return " ".join(str(s).split())


def _date(iso):
    """'2026-12-01' -> '01/12/2026'; anything else is shown as written."""
    p = str(iso).split("-")
    return f"{p[2]}/{p[1]}/{p[0]}" if len(p) == 3 and all(x.isdigit() for x in p) else _one(iso)


def render(content, title, day, language):
    """content: stored brief; day: datetime.date of the recording (local); language: 'Greek' | 'English'."""
    w = WORDS.get(language, WORDS["English"])
    decided = [f"- {_one(d['text'])}" for d in content.get("decisions") or []
               if d.get("status") != "replaced" and d.get("feedback") != "wrong"]
    todo = [f"- {_one(a['text'])} — {_one(a['owner']) if a.get('owner') else w['no_owner']}"
            + (f", {w['by']} {_date(a['due'])}" if a.get("due") else "")
            for a in content.get("action_items") or [] if not a.get("done")]
    questions = [f"- {_one(q['text'])}" for q in content.get("open_questions") or []]
    blocks = [f"Subject: {_one(title)} — follow-up ({day.strftime('%d/%m/%Y')})", _one(content.get("summary", ""))]
    blocks += [f"{w[k]}:\n" + "\n".join(lines) for k, lines in (("decided", decided), ("todo", todo), ("questions", questions)) if lines]
    if not (decided or todo or questions):
        blocks.append("Nothing was decided or assigned.")
    return "\n\n".join(blocks) + "\n"
