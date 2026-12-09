# ui-v2-time-spine: build the approved version-2 look in the real app

## Driver
Owner, 2026-12-09: saw the design mock "detAIls UI: unslop proposal" (artifact Bym6yg4cnMrZjTh4VwDX56, version 2,
boards AnalyseV2, LibraryV2, RecordV2, PromptsV2, SystemV2, MainV2): "please build version 2, I like it." Wants a
purple look, and asked if the "AI" in the wordmark could be a warm colour.

## Decision
1. **Palette** (tokens in `web/shared/shared.css`, one place): ground stays `#0b0d14`; accent is one purple family
   (about `#9a86ff`, 6.7:1 on the ground, our estimate from the WCAG formula); the one warm signal colour is orange
   `#ff7a3d` (7.5:1). Orange means "live / now": the playhead, the recording state, and the "AI" in the wordmark.
   The wordmark is "det" in the text colour and "AI" in orange, flat (no gradient). Status keeps green, amber, red with
   a glyph and words. Speaker colours: blue, pink, lime, teal (the mock's violet is dropped so it never looks like the
   accent), always with the name beside the colour. Light theme keeps working with its own token values.
2. **Flat surfaces:** no blur, glow, gradient or heavy border; surfaces differ by lightness. One type scale
   (12/14/16/20/28 plus a large timer) and one spacing scale. System fonts only.
3. **Analyse:** two columns on wide screens (write-up and Ask left, transcript right in its own scroll area); the
   title and audio player stay pinned; the 8 equal buttons become 3 groups with one filled button; a timeline strip
   shows the speaker lanes of the picked "Who talked" run, chapter ticks, and one pin per found quote at its time;
   every write-up line shows its pin shape and mm:ss; hover or focus of a line lights its pin and the other way round;
   click plays from there; a filled pin means the quote was found, a hollow pin not found.
4. **Library:** each row gets a fingerprint bar: its length follows the recording length, its colours follow each
   speaker's talk share (`share_pct` already stored on the speaker run); no speaker run gives a grey bar and words.
5. **Record:** large live waveform, large timer with state in words, End is red only while recording.
6. **Prompts:** versions as a list on the left, text on the right.
7. **Not in this change (needs new data or work, listed in the mock):** the loudness bars on the strip (needs a stored
   loudness curve), the same colour for the same person across meetings (needs voice matching), strip scrubbing.
   Until then the strip shows lanes, chapters and pins only. Nothing is drawn that the data cannot support.
8. **Kept:** every control and element id the scripts and tests use, all URLs and API shapes (one additive field on
   the library list), the wordmark mark, native controls, the "on-device" label.

## Verification
Tests first: pure functions in `web/analyse/strip.js` (pin placement, lane blocks, near-pin lookup) and
`web/library/fingerprint.js` (segment widths) with node tests; a test that computes the contrast of every text/ground
token pair from the CSS (at least 4.5:1) and that no gradient/blur/glow token is left; API test for the added library
field; existing page tests stay green. Real check: screenshots of all four pages at 1440, 1024 and 390 px, read by the
orchestrator; the owner's real meetings are used only on his own screen, never in tests, specs or commits.

## Caveats
This is the largest visual change so far. Phase order keeps each step reviewable and revertible by commit. The
inspector's `covered-text` note (headings scroll under the pinned strip) is accepted: a pinned bar does that.
