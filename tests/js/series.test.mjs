import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { startParams, runForStart, seekWhenReady, pickRun } = require("../../web/analyse/api.js");
const { carryView, carryHref } = require("../../web/analyse/outputs.js");

test("startParams reads rec, run and a non-negative whole t in ms", () => {
  assert.deepEqual(startParams("?rec=a&run=b&t=4000"), { rec: "a", run: "b", t: 4000 });
  assert.deepEqual(startParams("?rec=a"), { rec: "a", run: null, t: null });
  for (const bad of ["x", "-5", "", "1e3", "NaN"]) assert.equal(startParams("?rec=a&t=" + bad).t, null, bad);
  assert.equal(startParams("?rec=a&t=0").t, 0);
});

test("runForStart picks the named done run, else the usual pick", () => {
  const a = { id: "a", status: "done" }, b = { id: "b", status: "done" }, c = { id: "c", status: "failed" };
  assert.equal(runForStart([a, b, c], "b").id, "b");
  assert.equal(runForStart([a, b, c], "c").id, a.id);
  assert.equal(runForStart([a, b, c], "gone").id, a.id);
  assert.equal(runForStart([a, b, c], null).id, pickRun([a, b, c]).id);
});

test("seekWhenReady seeks now when metadata is loaded, else once on loadedmetadata, without playing", () => {
  const mk = (readyState) => { const l = {}; return { readyState, currentTime: 0, played: false, play() { this.played = true; },
    addEventListener(n, f, o) { l[n] = [f, o]; }, fire() { l.loadedmetadata[0](); }, l }; };
  const ready = mk(1);
  seekWhenReady(ready, 4000);
  assert.equal(ready.currentTime, 4);
  const late = mk(0);
  seekWhenReady(late, 4500);
  assert.equal(late.currentTime, 0);
  assert.deepEqual(late.l.loadedmetadata[1], { once: true });
  late.fire();
  assert.equal(late.currentTime, 4.5);
  assert.equal(late.played || ready.played, false);
});

const PREV = { recording_id: "r1", title: "Weekly 3 Nov", started_at: "2026-11-03T12:00:00+00:00",
  todos: [{ idx: 1, text: "b", owner: "Νίκος", due: "2026-11-20", at_ms: 3000, output_id: "o1", stt_run_id: "s1" }],
  questions: [{ idx: 0, text: "q1", at_ms: 6000, output_id: "o1", stt_run_id: "s1" }, { idx: 1, text: "q2", at_ms: null, output_id: "o1", stt_run_id: "s1" }] };

test("carryView is null without a previous meeting", () => {
  assert.equal(carryView(null), null);
  assert.equal(carryView(undefined), null);
});

test("carryView: heading, tickable to-dos aimed at the previous output, questions with links when located", () => {
  const v = carryView(PREV);
  assert.equal(v.heading, "From last meeting — Weekly 3 Nov, 2026-11-03");
  assert.deepEqual(v.todos.map((t) => [t.text, t.meta, t.outputId, t.idx]), [["b", "owner: Νίκος · due: 2026-11-20", "o1", 1]]);
  assert.equal(v.todos[0].href, "/analyse?rec=r1&run=s1&t=3000");
  assert.deepEqual(v.questions.map((q) => [q.text, q.href]), [["? q1", "/analyse?rec=r1&run=s1&t=6000"], ["? q2", null]]);
  assert.equal(carryView({ ...PREV, todos: [], questions: [] }).empty, true);
});

test("carryHref encodes ids and needs at_ms", () => {
  assert.equal(carryHref("a b", { stt_run_id: "s&1", at_ms: 0 }), "/analyse?rec=a%20b&run=s%261&t=0");
  assert.equal(carryHref("a", { stt_run_id: "s", at_ms: null }), null);
});
