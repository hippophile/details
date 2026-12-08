import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const { supportBadge, supportLine, greyed, briefView } = createRequire(import.meta.url)("../../web/analyse/outputs.js");

const no = { verdict: "no", reason: "the quote says Monday" };

test("a badge per verdict: glyph, words, reason in the title and in text for screen readers", () => {
  // "supports" is not shown: on real meetings the model passed quotes that contradict their point
  assert.equal(supportBadge({ quote: "q", support: { verdict: "supports", reason: "same point" } }), null);
  const b = supportBadge({ quote: "q", support: no });
  assert.equal(b.glyph, "✕");
  assert.equal(b.cls, "sup no");
  assert.match(b.title, /does not support.*the quote says Monday/);
  assert.equal(supportBadge({ quote: "q", support: { verdict: "partly", reason: "" } }).glyph, "≈");
  assert.equal(supportBadge({ quote: "q", support: { verdict: "unchecked", reason: "not in the reply" } }).words, "not checked");
  assert.equal(supportBadge({ quote: "q" }), null);
  assert.equal(supportBadge(null), null);
});

test("an item whose quote does not support it is greyed like an unfound quote", () => {
  assert.equal(greyed({ verified: false }), true);
  assert.equal(greyed({ verified: true, support: no }), true);
  assert.equal(greyed({ verified: true, support: { verdict: "partly", reason: "" } }), false);
  assert.equal(greyed({ verified: true }), false);
});

test("the count line reports only warnings and never reads as approval", () => {
  const c = { sections: [{ heading: "h", bullets: [
    { text: "a", quote: "q", support: { verdict: "supports", reason: "" } },
    { text: "b", quote: "q", support: { verdict: "supports", reason: "" } },
    { text: "c", quote: "q", support: { verdict: "partly", reason: "" } },
    { text: "d", quote: "q", support: no },
    { text: "e", quote: "q", support: { verdict: "unchecked", reason: "" } },
    { text: "f", quote: "q" }] }] };
  const line = supportLine(c);
  assert.match(line, /^Checked 4: 1 does not support its point \(greyed out\), 1 only partly\./);
  assert.match(line, /No warning does not mean the quote is right/);
  assert.doesNotMatch(line, /2 support/);
  assert.match(line, /1 could not be checked/);
  assert.match(supportLine({ bullets: [{ support: { verdict: "supports", reason: "" } }] }), /^Checked 1: no warnings\./);
  assert.equal(supportLine({ sections: [{ heading: "h", bullets: [{ text: "a", quote: "q" }] }] }), "");
});

test("brief: a contradicted decision, position or chapter is greyed and carries its verdict", () => {
  const v = briefView({ kind_of_recording: "meeting", summary: "s",
    decisions: [{ id: "d1", text: "Release on Friday", quote: "stays on Monday", verified: true, status: "final", replaces: [], support: no }],
    disagreements: [{ topic: "Day", positions: [{ who: null, stance: "Friday", quote: "q", verified: true, support: no },
      { who: null, stance: "Monday", quote: "q", verified: true }] }],
    action_items: [], open_questions: [], chapters: [{ title: "Start", quote: "q", verified: true, support: no, at_ms: 0 }] });
  const decided = v.sections.find((s) => s.key === "decided").items[0];
  assert.equal(decided.unverified, true);
  assert.deepEqual(decided.support, no);
  const pos = v.sections.find((s) => s.key === "disagreed").items[0].sub;
  assert.equal(pos[0].unverified, true);
  assert.equal(pos[1].unverified, false);
  assert.deepEqual(v.sections.find((s) => s.key === "chapters").items[0].support, no);
  assert.equal(v.sections.find((s) => s.key === "chapters").items[0].unverified, true);
});
