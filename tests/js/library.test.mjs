import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const S = require("../../web/library/status.js");

const R = (o) => ({ id: "r1", title: "t", brief: null, activity: null, ...o });

test("work in progress names the step and offers no Transcribe + Brief", () => {
  for (const [step, state, text] of [["stt", "running", "Transcribing..."], ["stt", "queued", "Waiting to transcribe"],
                                     ["diarize", "running", "Finding speakers..."], ["diarize", "queued", "Waiting to find speakers"],
                                     ["analyse", "running", "Writing the brief..."], ["analyse", "queued", "Waiting to write the brief"]]) {
    const st = S.statusOf(R({ activity: { step, state } }));
    assert.equal(st.text, text, step + state);
    assert.equal(st.canRun, false, step + state);
    assert.equal(st.working, true, step + state);
  }
});

test("activity wins over an older brief", () => {
  const st = S.statusOf(R({ brief: { status: "done", stt_run_id: "s1" }, activity: { step: "stt", state: "running" } }));
  assert.equal(st.text, "Transcribing...");
  assert.equal(st.href, null);
});

test("without activity: no brief, brief ready (links to its run), failed", () => {
  assert.deepEqual(S.statusOf(R({})), { text: "No brief", href: null, working: false, canRun: true });
  const done = S.statusOf(R({ id: "a b", brief: { status: "done", stt_run_id: "s&1" } }));
  assert.equal(done.text, "Brief ready");
  assert.equal(done.href, "/analyse?rec=a%20b&run=s%261");
  assert.equal(S.statusOf(R({ brief: { status: "failed", stt_run_id: "s" } })).text, "Brief failed");
  assert.equal(S.statusOf(R({ brief: { status: "failed", stt_run_id: "s" } })).canRun, true);
  const run = S.statusOf(R({ brief: { status: "running", stt_run_id: "s" } }));
  assert.equal(run.canRun, false);
  assert.equal(run.working, true);
});

test("polling is needed while any item is working", () => {
  assert.equal(S.needsPoll([R({}), R({ activity: { step: "stt", state: "queued" } })]), true);
  assert.equal(S.needsPoll([R({}), R({ brief: { status: "done", stt_run_id: "s" } })]), false);
  assert.equal(S.needsPoll([]), false);
});

// ---- keyed update on a minimal DOM (no jsdom in the project): every insert, move and removal is recorded ----------
class Node {
  constructor(tag, log) { this.tag = tag; this.children = []; this.parent = null; this.dataset = {}; this.log = log; }
  get firstChild() { return this.children[0] || null; }
  get nextSibling() { const s = this.parent.children; return s[s.indexOf(this) + 1] || null; }
  insertBefore(n, ref) {
    if (n.parent) n.parent.removeChild(n, true);
    const i = ref ? this.children.indexOf(ref) : this.children.length;
    this.children.splice(i, 0, n); n.parent = this; this.log.push(["insert", n.dataset.id]); return n;
  }
  appendChild(n) { return this.insertBefore(n, null); }
  removeChild(n, moving) { this.children.splice(this.children.indexOf(n), 1); n.parent = null; if (!moving) this.log.push(["remove", n.dataset.id]); return n; }
}

function harness() {
  const log = [], box = new Node("tbody", log), built = [], updated = [];
  const h = {
    build(r) { const tr = new Node("tr", log); tr.dataset.id = r.id; tr.r = r; built.push(r.id); return tr; },
    update(tr, r) { tr.r = r; updated.push(r.id); },
    same(tr, r) { return tr.r.title === r.title; },
    open(tr) { return !!(tr.audio || tr.input); },
    holding(tr) { return !!((tr.audio && !tr.audio.paused) || tr.input); },
    gone(tr) { tr.gone = true; },
  };
  return { log, box, built, updated, h, ids: () => box.children.map((n) => n.dataset.id) };
}
const list = (...ids) => ids.map((id) => R({ id, title: "t" + id }));

test("first render builds every row in order", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b", "c"), t.h);
  assert.deepEqual(t.ids(), ["a", "b", "c"]);
});

test("a row with a playing audio element is never moved, removed or rebuilt; only its status is updated", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b", "c"), t.h);
  const b = t.box.children[1], audio = { paused: false };
  b.audio = audio;
  t.log.length = 0; t.built.length = 0;
  const next = list("new", "a", "b", "c");
  next[2] = { ...next[2], title: "renamed elsewhere", activity: { step: "stt", state: "running" } };
  S.syncRows(t.box, next, t.h);
  assert.deepEqual(t.ids(), ["new", "a", "b", "c"]);
  assert.equal(t.box.children[2], b);
  assert.equal(b.audio, audio);
  assert.ok(!t.log.some(([, id]) => id === "b"), JSON.stringify(t.log));
  assert.ok(!t.built.includes("b"));
  assert.equal(b.r.activity.step, "stt");          // status and buttons follow the new data
});

test("an open rename field keeps its node through a refresh", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b"), t.h);
  const a = t.box.children[0], input = { value: "half-typ" };
  a.input = input;
  t.log.length = 0;
  S.syncRows(t.box, list("a", "b"), t.h);
  S.syncRows(t.box, list("b", "a"), t.h);                     // even a new order never moves it
  assert.ok(t.box.children.includes(a));
  assert.equal(a.input.value, "half-typ");
  assert.ok(!t.log.some(([, id]) => id === "a"), JSON.stringify(t.log));
});

test("unchanged rows are kept as they are; changed idle rows are rebuilt", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b"), t.h);
  const [a, b] = t.box.children;
  t.built.length = 0;
  const next = list("a", "b");
  next[1] = { ...next[1], title: "other" };
  S.syncRows(t.box, next, t.h);
  assert.equal(t.box.children[0], a);
  assert.notEqual(t.box.children[1], b);
  assert.deepEqual(t.built, ["b"]);
  assert.deepEqual(t.ids(), ["a", "b"]);
});

test("a playing row outside the new list stays, marked; once paused the next refresh drops it", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b"), t.h);
  const a = t.box.children[0];
  a.audio = { paused: false };
  S.syncRows(t.box, list("b"), t.h);
  assert.deepEqual(t.ids(), ["a", "b"]);
  assert.equal(a.gone, true);
  a.audio.paused = true;
  S.syncRows(t.box, list("b"), t.h);
  assert.deepEqual(t.ids(), ["b"]);
});

test("idle rows outside the new list are removed", () => {
  const t = harness();
  S.syncRows(t.box, list("a", "b", "c"), t.h);
  S.syncRows(t.box, list("c"), t.h);
  assert.deepEqual(t.ids(), ["c"]);
});

// ---- library-search-rows: two-line rows -------------------------------------------------------------------------
const ROW = { id: "id 1", title: "Standup 3 Nov", started_at: "2026-11-03T10:00:00+00:00", duration_ms: 92000, size_bytes: 5e6,
              runs_count: 2, series: null, brief: null, activity: null, hit: null };

test("row: title links to Analyse, date, length, Transcribe + Brief; no size or runs", () => {
  const v = S.rowView(ROW, {});
  assert.equal(v.title, "Standup 3 Nov");
  assert.equal(v.href, "/analyse?rec=id%201");
  assert.equal(v.when, new Date(ROW.started_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }));
  assert.equal(v.length, "01:32");
  assert.deepEqual(v.buttons, ["Play", "Edit", "Delete", "Transcribe + Brief"]);
  assert.equal(v.status.text, "No brief");
  assert.equal(v.hit, null);
  const all = JSON.stringify(v);
  assert.ok(!all.includes("5.0 MB") && !/runs/i.test(all) && !all.includes("Analyse\""), all);
});

test("row: a finished brief says so and offers no Transcribe + Brief; nor does work in progress", () => {
  const done = S.rowView({ ...ROW, brief: { status: "done", stt_run_id: "s1" } }, {});
  assert.equal(done.status.text, "Brief ready");
  assert.deepEqual(done.buttons, ["Play", "Edit", "Delete"]);
  assert.equal(S.statusOf({ ...ROW, brief: { status: "done", stt_run_id: "s1" } }).canRun, false);
  assert.deepEqual(S.rowView({ ...ROW, activity: { step: "diarize", state: "running" } }, {}).buttons, ["Play", "Edit", "Delete"]);
  assert.deepEqual(S.rowView({ ...ROW, brief: { status: "failed", stt_run_id: "s1" } }, {}).buttons, ["Play", "Edit", "Delete", "Transcribe + Brief"]);
});

test("row: series chip, trash view offers Restore only", () => {
  assert.equal(S.rowView({ ...ROW, series: "Weekly" }, {}).series, "Weekly");
  assert.equal(S.rowView(ROW, {}).series, null);
  assert.deepEqual(S.rowView(ROW, { trash: true }).buttons, ["Restore"]);
});

test("row: a transcript hit adds its line and a link at its time", () => {
  const v = S.rowView({ ...ROW, hit: { text: "Κλείνουμε το backlog", start_ms: 754000, stt_run_id: "s&1" } }, {});
  assert.deepEqual(v.hit, { text: "Κλείνουμε το backlog", at: "12:34", href: "/analyse?rec=id%201&run=s%261&t=754000" });
});

test("fmtDur pads minutes and seconds, adds hours when needed", () => {
  assert.equal(S.fmtDur(92000), "01:32");
  assert.equal(S.fmtDur(3723000), "1:02:03");
});

// ---- the page's real row code (web/library/rows.js) on a fake DOM: refresh with a player / rename open ------------
const Rows = require("../../web/library/rows.js");

class El {
  constructor(tag, log) { Object.assign(this, { tag, log, kids: [], parent: null, dataset: {}, hidden: false, className: "", _text: "", attrs: {} }); }
  get children() { return this.kids; }
  get firstChild() { return this.kids[0] || null; }
  get nextSibling() { if (!this.parent) return null; const s = this.parent.kids; return s[s.indexOf(this) + 1] || null; }
  get textContent() { return this._text + this.kids.map((k) => k.textContent).join(""); }
  set textContent(t) { for (const k of this.kids) k.parent = null; this.kids = []; this._text = String(t); }
  setAttribute(k, v) { this.attrs[k] = v; }
  insertBefore(n, ref) {
    if (n.parent) { n.log.push(["move", n.tag, n.dataset.id]); n.parent.kids.splice(n.parent.kids.indexOf(n), 1); }
    const i = ref ? this.kids.indexOf(ref) : this.kids.length;
    if (i < 0) throw new Error("ref is not a child");
    this.kids.splice(i, 0, n); n.parent = this; return n;
  }
  appendChild(n) { return this.insertBefore(n, null); }
  append(...ns) { ns.forEach((n) => this.appendChild(n)); }
  removeChild(n) { this.log.push(["remove", n.tag, n.dataset.id]); this.kids.splice(this.kids.indexOf(n), 1); n.parent = null; return n; }
  remove() { if (this.parent) this.parent.removeChild(this); }
  play() { this.paused = false; return Promise.resolve(); }
  find(pred) { for (const k of this.kids) { if (pred(k)) return k; const f = k.find(pred); if (f) return f; } return null; }
}
function page() {
  const log = [], doc = { createElement: (t) => new El(t, log) }, box = new El("tbody", log);
  const on = { rename() {}, del() {}, restore() {}, oneClick() {}, series() {} };
  return { log, box, R: Rows.create(doc, box, { trash: () => false, pipeTitle: () => null, on }) };
}
const HIT = (text, ms) => ({ text, start_ms: ms, stt_run_id: "s1" });
const hitOf = (tr) => tr.find((n) => n.className === "hit");

test("refresh with a player open: same row and audio element, the hit line follows the new search", () => {
  const { log, box, R } = page();
  R.render([{ ...ROW, hit: HIT("first line", 754000) }]);
  const tr = box.children[0], ui = tr._ui;
  R.addPlayer(ui);
  const audio = ui.audio, td = audio.parent;
  log.length = 0;
  R.render([{ ...ROW, hit: HIT("second line", 900000) }]);
  assert.equal(box.children[0], tr);
  assert.equal(audio.parent, td);
  assert.equal(audio.paused, false);
  assert.match(hitOf(tr).textContent, /second line/);
  assert.equal(hitOf(tr).find((n) => n.tag === "a").href, "/analyse?rec=id%201&run=s1&t=900000");
  R.render([{ ...ROW, hit: null }]);                                // a title-only match: no line
  assert.equal(hitOf(tr), null);
  assert.equal(box.children[0], tr);
  assert.ok(!log.some(([, tag]) => tag === "tr" || tag === "audio"), JSON.stringify(log));
});

test("refresh with a rename open keeps the field and its text, and updates the hit line", () => {
  const { log, box, R } = page();
  R.render([{ ...ROW, hit: HIT("first line", 754000) }]);
  const tr = box.children[0], ui = tr._ui, input = new El("input", log);
  input.value = "half-typ";
  ui.renaming = true;
  ui.title.insertBefore(input, ui.meta);                            // where the page's startRename puts its box
  log.length = 0;
  R.render([{ ...ROW, hit: HIT("other line", 1000) }]);
  assert.equal(box.children[0], tr);
  assert.equal(input.parent, ui.title);
  assert.equal(input.value, "half-typ");
  assert.match(hitOf(tr).textContent, /other line/);
  assert.ok(!log.some(([, tag]) => tag === "tr" || tag === "input"), JSON.stringify(log));
});

test("a playing row that left the list keeps its player but loses its stale hit link", () => {
  const { box, R } = page();
  R.render([{ ...ROW, hit: HIT("first line", 754000) }]);
  const tr = box.children[0];
  R.addPlayer(tr._ui);
  const audio = tr._ui.audio;
  R.render([]);
  assert.equal(box.children[0], tr);
  assert.equal(audio.parent, tr._ui.title);
  assert.equal(tr._ui.status.textContent, "Not in this list");
  assert.equal(hitOf(tr), null);
  R.render([{ ...ROW, hit: HIT("back again", 5000) }]);             // back in the list: status and line return
  assert.match(hitOf(tr).textContent, /back again/);
  assert.equal(tr._ui.status.textContent, "No brief");
});

test("a job being cancelled is still work in progress", () => {
  const st = S.statusOf(R({ activity: { step: "stt", state: "cancelling" } }));
  assert.deepEqual([st.text, st.working, st.canRun], ["Stopping...", true, false]);
  assert.equal(S.needsPoll([R({ activity: { step: "analyse", state: "cancelling" } })]), true);
});

test("poll timer: a late older response never cancels the newer one's timer; a failed load keeps polling while busy", () => {
  const live = new Set(); let n = 0;
  const p = S.poller((fn, ms) => { assert.equal(ms, 5000); live.add(++n); return n; }, (t) => live.delete(t), 5000);
  const busy = [R({ activity: { step: "stt", state: "running" } })], idle = [R({})], run = () => {};
  assert.equal(p.after(2, 2, busy, run), true);                     // the newer load answered first: timer 1
  assert.deepEqual([...live], [1]);
  assert.equal(p.after(1, 2, idle, run), false);                    // the older one, late: ignored, timer 1 stays
  assert.deepEqual([...live], [1]);
  assert.equal(p.after(3, 3, busy, run), true);                     // a failed load passes the last good list
  assert.deepEqual([...live], [2]);
  assert.equal(p.after(4, 4, idle, run), true);                     // nothing in progress: no timer
  assert.deepEqual([...live], []);
});
