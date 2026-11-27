# quote-support-check: does the quote actually back the point?

## Driver
Roast 2026-11-27: "found" only proves the words were said. Example: a Notes bullet said irregular verbs take no
"ge-" while its quote said they do; still "found". Backlog item "Check that a quote supports its claim".

## Decision
1. **On request, not by default** (it costs a model call per batch). Button "Check quotes" on the Write-up card for
   the shown analysis group → `POST /api/analyses/{group_id}/support {model_id?}` (default: the group's model) →
   202 `{job_id}`; job kind `support`: `lm_load → support_check → lm_unload`.
2. **Step:** for every stored output of the group, collect items with a found quote; batches of 15 pairs
   `{n, claim, quote}` to a code-held prompt: "Does the quote support the claim? supports | partly | no, plus a reason
   under 15 words, same language as the claim." JSON validated, one retry; a pair missing from the reply is
   `unchecked`.
3. **Stored** on each item as `support: {verdict, reason}` (code field in `CODE_FIELDS` and stored schemas of all
   kinds). Re-running replaces it.
4. **Page:** a small badge next to each quote: ✓ supports / ≈ partly / ✕ no (with reason in `title` and visible text
   for screen readers); count line "Checked N: S support, P partly, X do not."; items with `no` are greyed like
   unverified ones. Markdown adds `(quote does not support this)` for `no`.

## Verification
Red first with fake LM Studio: batching (31 pairs → 3 calls), missing pair → unchecked, invalid reply retried,
stored on the right items across kinds, Markdown marker, page badges. Real (orchestrator): run on
`lesson-B`'s old Krikri analysis and check that the known bad pair (irregular verbs / "ge-") gets `no`;
report all verdicts and time.

## Caveats
The checker is the same kind of small local model: it can be wrong too. It reduces, not removes, the need to click ▶.
