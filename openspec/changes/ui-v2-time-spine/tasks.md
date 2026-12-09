# Tasks: ui-v2-time-spine
Reference (visual spec): artifact Bym6yg4cnMrZjTh4VwDX56 and renders in
`/private/tmp/claude-501/s/475807304705/scratchpad/ui-mock2/standalone/*.html`. Keep every element id, URL and API shape.
## 1. Shell and palette (all pages)  [phase 1]
- [x] 1.1 Red: contrast test from the CSS tokens; "no gradient/blur/glow token" test; nav wordmark test.
- [x] 1.2 Tokens, flat surfaces, type and spacing scale, top bar with underline, wordmark "det" + orange "AI". Green. `make test`.
## 2. Analyse  [phase 2]
- [ ] 2.1 Red: `web/analyse/strip.js` pure tests (pin x, lane blocks, chapter ticks, nearest pin) + page markup tests.
- [ ] 2.2 Two columns, pinned title and player, grouped actions, strip, pins on lines and on Ask answers, hover/focus link, click plays.
## 3. Library  [phase 3]
- [ ] 3.1 Red: API test for `speakers` summary on the list; `fingerprint.js` tests.
- [ ] 3.2 Rows with fingerprint bar; status and actions keep their place.
## 4. Record  [phase 4]
- [ ] 4.1 Red: markup/JS tests for state words and timer. 4.2 Large waveform, big timer, End red only while recording.
## 5. Prompts  [phase 5]
- [ ] 5.1 Versions list left, text right, same tokens.
## 6. Close (orchestrator)
- [ ] 6.1 Screenshots of 4 pages x 3 widths read; `make test`; validate; archive; commit per phase; sync public copy.
