// Library fingerprint bar: pure maths for one row (also loaded by `node --test`, tests/js/fingerprint.test.mjs).
// Bar length = recording length against the longest one shown; segments = each speaker's talk share. No DOM here.
(function () {
  const LS = typeof module !== "undefined" && module.exports ? require("./status.js") : window.LibraryStatus;
  const MIN_WIDTH = 4;                         // percent: the shortest recordings stay visible and clickable
  const NONE_TEXT = "no speakers yet";

  const num = (x) => (Number.isFinite(+x) && x !== null ? +x : 0);
  function barWidth(durationMs, maxMs) {
    const d = num(durationMs), m = num(maxMs);
    if (d <= 0 || m <= 0) return MIN_WIDTH;
    return Math.min(100, Math.max(MIN_WIDTH, Math.round(d * 1000 / m) / 10));
  }
  function maxDuration(list) { return (list || []).reduce((a, r) => Math.max(a, num(r && r.duration_ms)), 0); }
  // Same six speaker tokens as the Who-talked card (--spk-1..6); speaker 7 starts again.
  function colorClass(n) { return "c" + ((((n | 0) - 1) % 6 + 6) % 6 + 1); }

  // Whole-number widths that sum to exactly 100 (largest remainder); ties go to the lower speaker number.
  function widths(shares) {
    const total = shares.reduce((a, b) => a + b, 0);
    if (total <= 0) return shares.map(() => 0);
    const raw = shares.map((s) => s * 100 / total), w = raw.map(Math.floor);
    let left = 100 - w.reduce((a, b) => a + b, 0);
    raw.map((r, i) => [r - w[i], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]).forEach(([, i]) => { if (left > 0) { w[i]++; left--; } });
    return w;
  }

  // -> {width, length, none, text, segments:[{speaker,label,pct,width,cls}], summary}
  function build(rec, maxMs) {
    const sp = (Array.isArray(rec.speakers) ? rec.speakers : []).filter((s) => num(s.share_pct) > 0)
      .sort((a, b) => a.speaker - b.speaker);
    const base = { width: barWidth(rec.duration_ms, maxMs), length: LS.fmtDur(num(rec.duration_ms)) };
    if (!sp.length) return { ...base, none: true, text: NONE_TEXT, segments: [], summary: NONE_TEXT };
    const w = widths(sp.map((s) => num(s.share_pct)));
    const segments = sp.map((s, i) => ({ speaker: s.speaker, label: s.name || `Speaker ${s.speaker}`,
      pct: Math.round(num(s.share_pct)) + "%", width: w[i], cls: colorClass(s.speaker) }));
    return { ...base, none: false, text: "", segments, summary: segments.map((s) => `${s.label} ${s.pct}`).join(", ") };
  }

  const out = { MIN_WIDTH, NONE_TEXT, barWidth, maxDuration, colorClass, widths, build };
  if (typeof module !== "undefined" && module.exports) { module.exports = out; return; }
  window.LibraryFingerprint = out;
})();
