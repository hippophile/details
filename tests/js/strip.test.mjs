import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const S = createRequire(import.meta.url)("../../web/analyse/strip.js");

test("xPct: position of a time, clamped, zero-length audio is 0", () => {
  assert.equal(S.xPct(0, 100000), 0);
  assert.equal(S.xPct(50000, 100000), 50);
  assert.equal(S.xPct(-5, 100000), 0);
  assert.equal(S.xPct(250000, 100000), 100);
  assert.equal(S.xPct(5000, 0), 0);
  assert.equal(S.xPct(5000, NaN), 0);
  assert.equal(S.msAtPct(25, 80000), 20000);
  assert.equal(S.msAtPct(150, 80000), 80000);
});

test("laneBlocks: one lane per speaker, no merging, clamped to the audio", () => {
  const speakers = [{ speaker: 1, display: "Anna" }, { speaker: 2, display: "Sam" }];
  const turns = [
    { start_ms: 0, end_ms: 10000, speaker: 1 }, { start_ms: 10000, end_ms: 20000, speaker: 1 },
    { start_ms: 20000, end_ms: 150000, speaker: 2 }, { start_ms: 200000, end_ms: 210000, speaker: 2 },
  ];
  const lanes = S.laneBlocks(turns, speakers, 100000);
  assert.deepEqual(lanes.map((l) => [l.speaker, l.name, l.cls]), [[1, "Anna", "spk-c1"], [2, "Sam", "spk-c2"]]);
  assert.equal(lanes[0].blocks.length, 2, "adjacent turns of one speaker stay two blocks");
  assert.deepEqual(lanes[1].blocks.map((b) => [b.left, b.width]), [[20, 80]]);
  assert.deepEqual(S.laneBlocks(turns, speakers, 0).map((l) => l.blocks.length), [0, 0]);
});

test("laneBlocks: a turn of an unlisted speaker still gets a lane; no run gives one neutral lane", () => {
  const lanes = S.laneBlocks([{ start_ms: 0, end_ms: 1000, speaker: 3 }], [], 10000);
  assert.equal(lanes[0].name, "Speaker 3");
  const n = S.neutralLane();
  assert.equal(n.cls, "spk-c0");
  assert.deepEqual(n.blocks, []);
});

test("chapterTicks: only chapters with a time, clamped, ids by position", () => {
  const t = S.chapterTicks([{ title: "A", at_ms: 0 }, { title: "B" }, { title: "C", at_ms: 90000 }, { title: "D", at_ms: 500000 }], 100000);
  assert.deepEqual(t.map((x) => [x.id, x.left, x.title]), [["c0", 0, "A"], ["c2", 90, "C"], ["c3", 100, "D"]]);
  assert.deepEqual(S.chapterTicks(undefined, 1000), []);
});

const Q = (quote, at_ms, extra) => Object.assign({ text: "t " + quote, quote, at_ms, verified: at_ms !== undefined }, extra);

test("pinsFromContent: debrief kinds", () => {
  const c = { summary: "s", decisions: [Q("a", 1000)], action_items: [Q("b", 2000)], risks: [Q("c", 3000)], open_questions: [Q("d", undefined)] };
  const p = S.pinsFromContent("debrief", c);
  assert.deepEqual(p.map((x) => [x.kind, x.found]), [["decision", true], ["todo", true], ["risk", true], ["question", false]]);
  assert.equal(new Set(p.map((x) => x.id)).size, 4);
  assert.equal(p[0].item, c.decisions[0]);
});

test("pinsFromContent: an unverified quote is hollow even with a time; an item with no quote has no pin", () => {
  const c = { decisions: [Q("a", 1000, { verified: false }), { text: "no quote" }], action_items: [], risks: [], open_questions: [] };
  const p = S.pinsFromContent("debrief", c);
  assert.equal(p.length, 1);
  assert.equal(p[0].found, false);
});

test("pinsFromContent: notes, checklist, tags", () => {
  assert.deepEqual(S.pinsFromContent("notes", { sections: [{ bullets: [Q("a", 1), Q("b", 2)] }, { bullets: [Q("c", 3)] }] }).map((x) => x.kind), ["note", "note", "note"]);
  assert.deepEqual(S.pinsFromContent("checklist", { items: [Q("a", 1)] }).map((x) => x.kind), ["todo"]);
  assert.deepEqual(S.pinsFromContent("tags", { tags: [Q("a", 1)] }).map((x) => x.kind), ["note"]);
});

test("pinsFromContent: brief has decisions, disagreements, to-dos, questions and chapter pins; replaced decisions are skipped", () => {
  const c = {
    decisions: [Q("a", 1000), Q("old", 500, { status: "replaced" })],
    disagreements: [{ topic: "x", positions: [Q("p", 2000)] }],
    action_items: [Q("t", 3000)], open_questions: [Q("q", 4000)],
    chapters: [{ title: "One", at_ms: 0 }, { title: "Two" }],
  };
  const p = S.pinsFromContent("brief", c);
  assert.deepEqual(p.map((x) => x.kind), ["decision", "note", "todo", "question", "chapter", "chapter"]);
  assert.deepEqual(p.filter((x) => x.kind === "chapter").map((x) => [x.id, x.found]), [["c0", true], ["c1", false]]);
});

test("askPins: one answer pin per quote, found only with a time", () => {
  const p = S.askPins([{ quotes: [{ quote: "a", at_ms: 5000 }, { quote: "b", at_ms: null }] }, { quotes: [] }, { quotes: [{ quote: "c", at_ms: 0 }] }]);
  assert.deepEqual(p.map((x) => [x.id, x.kind, x.found]), [["q0-0", "answer", true], ["q0-1", "answer", false], ["q2-0", "answer", true]]);
});

test("nearestPin: closest found pin, earlier wins a tie, none when nothing found", () => {
  const pins = [{ id: "a", at_ms: 1000, found: true }, { id: "b", at_ms: 5000, found: true }, { id: "c", at_ms: 3100, found: false }];
  assert.equal(S.nearestPin(pins, 4000).id, "b");
  assert.equal(S.nearestPin(pins, 3000).id, "a");
  assert.equal(S.nearestPin(pins, 3100, 100), null);
  assert.equal(S.nearestPin([{ id: "x", at_ms: 1, found: false }], 1), null);
});

test("crowd: pins closer than the gap go to another row; far pins share row 0", () => {
  assert.deepEqual(S.crowd([10, 200, 400], 24, 3), [0, 0, 0]);
  assert.deepEqual(S.crowd([10, 14, 18], 24, 3), [0, 1, 2]);
  assert.deepEqual(S.crowd([18, 10, 14], 24, 3), [2, 0, 1], "result follows the input order");
  const r = S.crowd([10, 11, 12, 13, 14], 24, 2);
  assert.ok(r.every((x) => x === 0 || x === 1));
});

test("every kind has a label and its own shape; the legend lists only kinds that occur", () => {
  const paths = Object.values(S.KINDS).map((k) => k.path);
  assert.equal(new Set(paths).size, paths.length);
  for (const k of ["decision", "todo", "risk", "question", "chapter", "answer"]) assert.ok(S.KINDS[k].label.length > 2);
  assert.deepEqual(S.legendKinds([{ kind: "risk" }, { kind: "decision" }, { kind: "risk" }]), ["decision", "risk"]);
});

test("foldView: the fold button says what it does and tells screen readers the state", () => {
  assert.deepEqual(S.foldView(false), { text: "Hide timeline", expanded: true });
  assert.deepEqual(S.foldView(true), { text: "Show timeline", expanded: false });
  assert.equal(S.parseFolded("1"), true);
  assert.equal(S.parseFolded("0"), false);
  assert.equal(S.parseFolded(null), false);
  assert.equal(S.parseFolded("garbage"), false);
});
