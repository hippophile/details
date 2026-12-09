import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const F = createRequire(import.meta.url)("../../web/library/fingerprint.js");

test("bar width follows length against the longest, with a visible minimum and no NaN", () => {
  assert.equal(F.barWidth(5000, 10000), 50);
  assert.equal(F.barWidth(10000, 10000), 100);
  assert.equal(F.barWidth(1, 1000000), F.MIN_WIDTH);
  for (const [d, m] of [[0, 0], [0, 100], [100, 0], [null, null], [undefined, 5], [NaN, 5], [-3, 5]]) {
    const w = F.barWidth(d, m);
    assert.ok(Number.isFinite(w) && w >= F.MIN_WIDTH && w <= 100, `${d}/${m} -> ${w}`);
  }
  assert.equal(F.barWidth(20000, 10000), 100);   // never past the full width
});

test("segment widths always sum to 100, ordered by speaker number, zero shares dropped", () => {
  const sp = [{ speaker: 3, name: null, share_pct: 33.4 }, { speaker: 1, name: "Ana", share_pct: 33.3 },
              { speaker: 2, name: null, share_pct: 33.3 }, { speaker: 4, name: null, share_pct: 0 }];
  const b = F.build({ duration_ms: 60000, speakers: sp }, 60000);
  assert.deepEqual(b.segments.map((s) => s.speaker), [1, 2, 3]);
  assert.equal(b.segments.reduce((a, s) => a + s.width, 0), 100);
  assert.ok(b.segments.every((s) => Number.isInteger(s.width) && s.width > 0));
  for (const shares of [[70, 30], [50, 50], [61.5, 38.5], [99.6, 0.4], [14.2, 14.2, 14.2, 14.2, 14.2, 14.2, 14.8]]) {
    const r = F.build({ duration_ms: 1, speakers: shares.map((p, i) => ({ speaker: i + 1, name: null, share_pct: p })) }, 1);
    assert.equal(r.segments.reduce((a, s) => a + s.width, 0), 100, shares.join());
  }
});

test("names or Speaker N as text, percentages as text, colour classes c1.. repeating", () => {
  const b = F.build({ duration_ms: 1000, speakers: [{ speaker: 1, name: "Ana", share_pct: 70 }, { speaker: 2, name: null, share_pct: 30 }] }, 1000);
  assert.deepEqual(b.segments.map((s) => [s.label, s.pct, s.cls]), [["Ana", "70%", "c1"], ["Speaker 2", "30%", "c2"]]);
  assert.equal(b.summary, "Ana 70%, Speaker 2 30%");
  assert.equal(b.none, false);
  assert.equal(F.colorClass(1), "c1");
  assert.equal(F.colorClass(6), "c6");
  assert.equal(F.colorClass(7), "c1");
});

test("no speakers (null, empty, all zero): one grey segment with words", () => {
  for (const speakers of [null, undefined, [], [{ speaker: 1, name: null, share_pct: 0 }]]) {
    const b = F.build({ duration_ms: 5000, speakers }, 10000);
    assert.equal(b.none, true);
    assert.equal(b.text, "no speakers yet");
    assert.deepEqual(b.segments, []);
    assert.equal(b.width, 50);
  }
});

test("length text", () => {
  assert.equal(F.build({ duration_ms: 92000, speakers: [] }, 92000).length, "01:32");
  assert.equal(F.maxDuration([{ duration_ms: 5 }, { duration_ms: 90 }, {}]), 90);
  assert.equal(F.maxDuration([]), 0);
});
