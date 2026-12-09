import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
const R = createRequire(import.meta.url)("../../web/record/state.js");
const read = (p) => fs.readFileSync(new URL("../../web/record/" + p, import.meta.url), "utf8");

// ---- state words: never colour only, always words + a glyph ----
test("idle says Not recording", () => {
  const s = R.stateInfo({ recording: false });
  assert.equal(s.key, "idle"); assert.equal(s.word, "Not recording"); assert.ok(s.glyph.length > 0);
});
test("recording, paused, finishing, saved each have their own word and glyph", () => {
  const all = [
    R.stateInfo({ recording: true }),
    R.stateInfo({ recording: true, paused: true }),
    R.stateInfo({ recording: false, stopping: true }),
    R.stateInfo({ recording: false, saved: true }),
    R.stateInfo({ recording: false }),
  ];
  assert.deepEqual(all.map((s) => s.word), ["Recording", "Paused", "Finishing", "Saved", "Not recording"]);
  assert.equal(new Set(all.map((s) => s.glyph)).size, 5);
});
test("finishing wins over recording, saved never shows while recording", () => {
  assert.equal(R.stateInfo({ recording: true, stopping: true }).key, "finishing");
  assert.equal(R.stateInfo({ recording: true, saved: true }).key, "recording");
});
test("paused only counts while recording", () => {
  assert.equal(R.stateInfo({ recording: false, paused: true }).key, "idle");
});

// ---- timer ----
test("timer is mm:ss, then h:mm:ss after an hour", () => {
  assert.equal(R.fmtTimer(0), "00:00");
  assert.equal(R.fmtTimer(59.9), "00:59");
  assert.equal(R.fmtTimer(754), "12:34");
  assert.equal(R.fmtTimer(3600), "1:00:00");
  assert.equal(R.fmtTimer(3725), "1:02:05");
});
test("timer survives bad input", () => {
  for (const x of [-5, NaN, undefined, null]) assert.equal(R.fmtTimer(x), "00:00");
});

// ---- markup / css / js contracts ----
test("the page has a state word element next to the timer and loads state.js before record.js", () => {
  const h = read("index.html");
  assert.match(h, /id="stateword"/);
  assert.match(h, /id="timer"/);
  assert.ok(h.indexOf("/record/state.js") > 0 && h.indexOf("/record/state.js") < h.indexOf("/record/record.js"));
  assert.ok(h.indexOf("/record/state.js") < h.indexOf("/record/fx.js"));
});
test("the waveform canvas is in the markup and uses flat token colours (no gradient, no accent-2)", () => {
  assert.match(read("index.html"), /<canvas[^>]*id="wave"/);
  const fx = read("fx.js");
  assert.doesNotMatch(fx, /gradient|accent-2|#[0-9a-f]{3,8}\b/i);
  assert.match(fx, /--signal/); assert.match(fx, /--accent/);
  assert.match(fx, /prefers-reduced-motion/);
});
test("nothing in web/record uses gradient or accent-2", () => {
  for (const f of ["index.html", "live.css", "record.js", "fx.js", "live.js", "pause.js"]) assert.doesNotMatch(read(f), /gradient|accent-2/i, f);
});
test("timer uses --fs-timer with tabular numerals; recording turns the hero warm; saved uses the good field", () => {
  const css = read("live.css");
  assert.match(css, /#timer\s*{[^}]*var\(--fs-timer\)/);
  assert.match(css, /#timer\s*{[^}]*tabular-nums/);
  assert.match(css, /body\.recording\s+#hero\s*{[^}]*--signal-field/);
  assert.match(css, /#saved[^{]*{[^}]*--good-field/);
  assert.match(css, /prefers-reduced-motion/);
});
test("End is only red through the .bad class that pause.js sets while recording", () => {
  assert.doesNotMatch(read("index.html"), /id="end"[^>]*class="[^"]*bad/);
  assert.match(read("index.html"), /id="mic"/);
  const P = createRequire(import.meta.url)("../../web/record/pause.js");
  assert.equal(P.view({ recording: false, recId: null, stopping: false, paused: false }).end.bad, false);
  assert.equal(P.view({ recording: true, recId: "x", stopping: false, paused: false }).end.bad, true);
});
test("Start is the only accent-filled button at rest: Pause is ghost", () => {
  assert.match(read("index.html"), /class="btn ghost" id="pause"/);
});
test("script tabs are underline tabs and speaker names are plain coloured labels", () => {
  const css = read("live.css");
  assert.match(css, /#tabs \.tab\.active\s*{[^}]*border-bottom-color/);
  assert.doesNotMatch(css, /\.script p b\s*{[^}]*background:var\(--c-field\)/);
});
