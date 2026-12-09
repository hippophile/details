// Record page: pure helpers (also loaded by `node --test`, tests/js/record-look.test.mjs).
// State is always shown as words plus a glyph, never by colour alone.
(function () {
  const STATES = {
    idle:      { key: "idle",      word: "Not recording", glyph: "○" },
    recording: { key: "recording", word: "Recording",     glyph: "●" },
    paused:    { key: "paused",    word: "Paused",        glyph: "❚❚" },
    finishing: { key: "finishing", word: "Finishing",     glyph: "…" },
    saved:     { key: "saved",     word: "Saved",         glyph: "✓" },
  };

  // o = { recording, paused, stopping, saved } -> { key, word, glyph }
  function stateInfo(o) {
    o = o || {};
    if (o.stopping) return STATES.finishing;
    if (o.recording) return o.paused ? STATES.paused : STATES.recording;
    return o.saved ? STATES.saved : STATES.idle;
  }

  // seconds -> "mm:ss", or "h:mm:ss" from one hour on
  function fmtTimer(sec) {
    const s = Number.isFinite(sec) && sec > 0 ? Math.floor(sec) : 0;
    const p = (n) => String(n).padStart(2, "0");
    const h = Math.floor(s / 3600);
    return (h ? h + ":" + p(Math.floor(s / 60) % 60) : p(Math.floor(s / 60))) + ":" + p(s % 60);
  }

  const out = { STATES, stateInfo, fmtTimer };
  if (typeof module !== "undefined" && module.exports) module.exports = out;
  else window.RecordState = out;
})();
