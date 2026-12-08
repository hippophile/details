# quote-support-check: does the quote actually back the point?

## Driver
Roast 2026-11-27: "found" only proves the words were said. Example: a Notes bullet said irregular verbs take no
"ge-" while its quote said it had not; still "found". Backlog item "Check that a quote supports its claim".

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
`lesson-B`'s old Krikri analysis and check that the known bad pair (release day) gets `no`;
report all verdicts and time.

## Caveats
The checker is the same kind of small local model: it can be wrong too. It reduces, not removes, the need to click ▶.

## Corrections after the independent audit (2026-11-27)
- `details.runner.steps_support` is added to `STEP_MODULES` (with `bind`).
- **Only items with `verified: true`** are checked (a quote that was found), regardless of `at_ms`.
- **Claim field per item:**

| Kind | Items | Claim field |
|---|---|---|
| debrief | decisions, action_items, risks, open_questions | `text` |
| notes | sections[].bullets | `text` |
| checklist | items | `text` |
| tags | tags | `name` |
| brief | decisions, action_items, open_questions | `text` |
| brief | chapters | `title` |
| brief | disagreements[].positions | `stance` (prefixed with the disagreement `topic`) |

- **Schemas:** `support` (`{verdict: enum supports|partly|no|unchecked, reason: string}`) is added to every item
  definition above in the five schema files (all have `additionalProperties:false`) and to `CODE_FIELDS`.
- `POST .../support` answers 409 while any analysis of the group is queued or running.

## Refresh 2026-12-08
- A verdict is a hint, never a deletion: small local judges are unreliable (arxiv.org/pdf/2508.18076), so items stay
  and the page text says the check itself can be wrong.
- Real check: before trusting it, compare at least 10 verdicts on a real analysis with a hand reading and report the
  agreement; real quotes stay out of tests, specs and commits.

## Real check 2026-12-08: the expected result was NOT met (change stays open)
29 quotes of one old analysis. krikri-8b: 10 supports, 9 partly, 10 no (59 s). gemma-12b: 14, 2, 13 (95 s). The known
contradicting pair got `partly` from krikri-8b and `supports` from gemma-12b, never `no`. Hand reading of 10 krikri
verdicts: 6 agree. The mechanics work; the judgement is not reliable enough to trust a "supports".

## Decision 2026-12-08 after the real check (owner)
Show warnings only. `supports` has no badge and no count; the count line says that no warning does not mean the quote
is right. The change is closed on that basis: the check is a hint for where to look, not a verification.
