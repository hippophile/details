# followup-email: copy a follow-up email from the Brief

## Driver
Owner backlog N5 (2026-11-27): after the meeting, send people what was decided and who owes what.

## Depends on
`brief-feedback` (wrong decisions and ticked to-dos are respected).

## Decision
1. `GET /api/outputs/{id}/email` (brief outputs only, 409 otherwise) → `text/plain; charset=utf-8`. Built by
   deterministic code from the stored JSON (no model call), in `llm/email.py`:
   ```
   Subject: <recording title> — follow-up (<date>)

   <summary>

   Decided:
   - <final decision text, not marked wrong>
   To do:
   - <text> — <owner or "no owner yet"><, by due>
   Open questions:
   - <text>
   ```
   Empty sections are left out; if nothing is left at all the body says "Nothing was decided or assigned."
   Done to-dos and replaced or wrong decisions are left out. No quotes, no timestamps (it goes to people).
2. **Language.** Headings in Greek when the analysis wrote Greek (`language_name(...) == "Greek"`: "Αποφασίστηκε",
   "Εκκρεμότητες", "Ανοιχτά ερωτήματα", "χωρίς υπεύθυνο", "έως"), else English. Date as `27/11/2026`.
3. **Page.** Brief tab gains "Copy follow-up email" next to Copy Markdown; success "Copied the email.", failure as
   Copy Markdown. Nothing is sent: the app has no mail access and must not get any.

## Verification
Red first: golden files (Greek, English, all-empty), 409 for a notes output, wrong/replaced/done exclusion, JS test
for the button. Real (orchestrator): copy from `meeting-A`'s Brief and paste the text into the report.

## Caveats
Owners are mostly empty until speaker names exist (Hugging Face token). Text is the model's wording; check before
sending.

## Corrections after the independent audit (2026-11-27)
- The route joins `output → analysis_run → stt_run → recording` for title, `recording.started_at`, run language and
  `analysis_run.output_language`, and calls `language_name(run_language, text, output_language)`; the transcript
  text is loaded only when the run language is NULL/auto.
- The date is `recording.started_at` in the server's local time zone, formatted `dd/mm/yyyy`.
