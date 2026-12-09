/* Timeline strip: one lane per speaker, chapter ticks, a pin per quote the write-up / an Ask answer found, a playhead.
   The pure functions at the top are also loaded by `node --test` (tests/js/strip.test.mjs). Text is set via textContent only. */
(function () {
  // pin shapes (16x16 paths): the shape says the kind, the word is in the legend and on every line; filled = quote found, hollow = not found
  const KINDS = {
    decision: { label: "Decision", path: "M8 1l7 7-7 7-7-7z" },
    todo: { label: "To do", path: "M2.5 2.5h11v11h-11z" },
    risk: { label: "Risk", path: "M8 1.5l7 12.5H1z" },
    question: { label: "Open question", path: "M8 1l7 5.5-2.8 8.5H3.8L1 6.5z" },
    chapter: { label: "Chapter", path: "M5.5 1h5v14h-5z" },
    answer: { label: "Answer", path: "M8 1.2a6.8 6.8 0 1 0 .01 0z" },
    note: { label: "Other quote", path: "M1 5h14v6H1z" },
  };
  const ORDER = Object.keys(KINDS);
  const r3 = (x) => Math.round(x * 1000) / 1000;
  const num = (x) => typeof x === "number" && Number.isFinite(x);

  function xPct(ms, audioMs) {
    if (!num(audioMs) || audioMs <= 0 || !num(ms)) return 0;
    return r3(Math.max(0, Math.min(100, ms * 100 / audioMs)));
  }
  function msAtPct(pct, audioMs) {
    if (!num(audioMs) || audioMs <= 0) return 0;
    return Math.round(Math.max(0, Math.min(100, pct)) * audioMs / 100);
  }
  const spkClass = (n) => (n == null ? "spk-c0" : "spk-c" + (((n - 1) % 6) + 1));
  // lanes in speaker order; blocks are the turns as they are (nothing merged), clamped to the audio
  function laneBlocks(turns, speakers, audioMs) {
    const lanes = new Map();
    for (const s of speakers || []) lanes.set(s.speaker, { speaker: s.speaker, name: s.display || "Speaker " + s.speaker, cls: spkClass(s.speaker), blocks: [] });
    for (const t of turns || []) {
      if (!lanes.has(t.speaker)) lanes.set(t.speaker, { speaker: t.speaker, name: "Speaker " + t.speaker, cls: spkClass(t.speaker), blocks: [] });
      if (!num(audioMs) || audioMs <= 0) continue;
      const a = Math.max(0, Math.min(t.start_ms, audioMs)), b = Math.max(0, Math.min(t.end_ms, audioMs));
      if (b <= a) continue;
      lanes.get(t.speaker).blocks.push({ left: xPct(a, audioMs), width: r3((b - a) * 100 / audioMs), start_ms: a, end_ms: b });
    }
    return Array.from(lanes.values());
  }
  function neutralLane() { return { speaker: null, name: "Who talked", cls: "spk-c0", blocks: [] }; }
  function chapterTicks(chapters, audioMs) {
    const out = [];
    (chapters || []).forEach((c, i) => { if (num(c.at_ms)) out.push({ id: "c" + i, left: xPct(c.at_ms, audioMs), at_ms: c.at_ms, title: c.title }); });
    return out;
  }
  // pins of one outputs content object. item = the object of the content (the page uses it to find the pin of a line)
  function pinsFromContent(kind, c) {
    const out = [];
    let n = 0;
    const add = (k, it) => {
      if (!it || typeof it.quote !== "string" || !it.quote) return;
      out.push({ id: "p" + n++, kind: k, text: it.text || it.name || "", quote: it.quote, at_ms: num(it.at_ms) ? it.at_ms : null,
        found: num(it.at_ms) && it.verified !== false, item: it });
    };
    c = c || {};
    if (kind === "debrief") {
      (c.decisions || []).forEach((x) => add("decision", x)); (c.action_items || []).forEach((x) => add("todo", x));
      (c.risks || []).forEach((x) => add("risk", x)); (c.open_questions || []).forEach((x) => add("question", x));
    } else if (kind === "notes") (c.sections || []).forEach((s) => (s.bullets || []).forEach((x) => add("note", x)));
    else if (kind === "checklist") (c.items || []).forEach((x) => add("todo", x));
    else if (kind === "tags") (c.tags || []).forEach((x) => add("note", x));
    else if (kind === "brief") {
      (c.decisions || []).filter((d) => d.status !== "replaced").forEach((x) => add("decision", x));
      (c.disagreements || []).forEach((d) => (d.positions || []).forEach((x) => add("note", x)));
      (c.action_items || []).forEach((x) => add("todo", x)); (c.open_questions || []).forEach((x) => add("question", x));
      (c.chapters || []).forEach((h, i) => out.push({ id: "c" + i, kind: "chapter", text: h.title || "", quote: "", at_ms: num(h.at_ms) ? h.at_ms : null, found: num(h.at_ms), item: h }));
    }
    return out;
  }
  // views = [{quotes: [{quote, at_ms}]}] one per question (see askView in ask.js)
  function askPins(views) {
    const out = [];
    (views || []).forEach((v, qi) => (v.quotes || []).forEach((x, i) => out.push({ id: `q${qi}-${i}`, kind: "answer", text: "", quote: x.quote,
      at_ms: num(x.at_ms) ? x.at_ms : null, found: num(x.at_ms), item: x })));
    return out;
  }
  function nearestPin(pins, ms, maxMs) {
    let best = null, bd = Infinity;
    for (const p of pins || []) {
      if (!p.found || !num(p.at_ms)) continue;
      const d = Math.abs(p.at_ms - ms);
      if (d < bd) { best = p; bd = d; }
    }
    return best && (maxMs == null || bd <= maxMs) ? best : null;
  }
  // xs in px -> a row per pin (same order): a pin closer than `gap` px to the last one of a row goes to the next row
  function crowd(xs, gap, maxRows) {
    const order = xs.map((x, i) => i).sort((a, b) => xs[a] - xs[b] || a - b);
    const last = [], rows = new Array(xs.length).fill(0);
    for (const i of order) {
      let r = last.findIndex((l) => xs[i] - l >= gap);
      if (r < 0) {
        if (last.length < maxRows) r = last.length;
        else r = last.indexOf(Math.min(...last));
      }
      last[r] = xs[i];
      rows[i] = r;
    }
    return rows;
  }
  function legendKinds(pins) { const have = new Set((pins || []).map((p) => p.kind)); return ORDER.filter((k) => have.has(k)); }

  // the fold button: what it says and what screen readers are told; the saved choice is "1" (folded) or anything else (open)
  function foldView(folded) { return { text: folded ? "Show timeline" : "Hide timeline", expanded: !folded }; }
  function parseFolded(raw) { return raw === "1"; }

  const pure = { foldView, parseFolded, KINDS, xPct, msAtPct, laneBlocks, neutralLane, chapterTicks, pinsFromContent, askPins, nearestPin, crowd, legendKinds, spkClass };
  if (typeof module !== "undefined" && module.exports) { module.exports = pure; return; }

  // ---- the page ----------------------------------------------------------------------------------------
  const { api, el, fmtClock, seekTo, isActivateKey } = window.AnalyseApi;
  const $ = (id) => document.getElementById(id);
  const NS = "http://www.w3.org/2000/svg";
  const rec = new URLSearchParams(location.search).get("rec");
  const MAXROWS = 3, ROW_PX = 20, PIN_GAP = 22;
  const st = { audioMs: 0, lanes: null, writePins: [], chapters: [], askPins: [], lit: null };

  function glyph(kind, found, size) {
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("width", size || 14); s.setAttribute("height", size || 14);
    s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "gl");
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", KINDS[kind].path);
    if (found) p.setAttribute("fill", "currentColor");
    else { p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "1.8"); p.setAttribute("stroke-linejoin", "round"); }
    s.appendChild(p);
    return s;
  }
  const player = () => $("player");
  const total = () => st.audioMs || (player() && Number.isFinite(player().duration) ? player().duration * 1000 : 0);
  const allPins = () => st.writePins.concat(st.askPins);

  // the shape + mm:ss at the start of a line: a real button that plays from there; hollow = not found, plain text, no time
  function pinNode(pin) {
    const k = KINDS[pin.kind].label;
    if (!pin.found) {
      const s = el("span", { className: "pin-time hollow", title: "Quote not found in the transcript: it does not play" });
      s.setAttribute("aria-label", `${k}: quote not found`);
      s.append(glyph(pin.kind, false), el("span", { className: "pt" }, "not found"));
      return s;
    }
    const b = el("button", { type: "button", className: "pin-time", title: `${k}: play the recording from here` });
    b.setAttribute("aria-label", `${k} at ${fmtClock(pin.at_ms)}: play from here`);
    b.append(glyph(pin.kind, true), el("span", { className: "pt" }, fmtClock(pin.at_ms)));
    b.onclick = () => seekTo(player(), pin.at_ms);
    return b;
  }

  // ---- lit link between a line and its pin ------------------------------------------------------------
  function setLit(id) {
    if (st.lit === id) return;
    st.lit = id;
    for (const e of document.querySelectorAll(".lit")) e.classList.remove("lit");
    if (id == null) return;
    for (const e of document.querySelectorAll("[data-pin]")) if (e.dataset.pin === id) e.classList.add("lit");
  }
  const pinOf = (t) => { const e = t && t.closest ? t.closest("[data-pin]") : null; return e ? e.dataset.pin : null; };
  document.addEventListener("mouseover", (ev) => setLit(pinOf(ev.target)));
  document.addEventListener("mouseleave", () => setLit(null));
  document.addEventListener("focusin", (ev) => setLit(pinOf(ev.target)));
  document.addEventListener("focusout", () => setLit(null));

  function lineOf(id) {
    const strip = $("strip");
    return Array.from(document.querySelectorAll("[data-pin]")).find((e) => e.dataset.pin === id && !strip.contains(e));
  }
  function playPin(p) {
    seekTo(player(), p.at_ms);
    const line = lineOf(p.id);
    if (!line) return;
    const d = line.closest("details");
    if (d) d.open = true;
    const calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    line.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
  }

  // ---- render -------------------------------------------------------------------------------------------
  function mkTrack(cls) { return el("div", { className: "r-trk " + cls }); }
  function render() {
    const root = $("strip");
    if (!root) return;
    const T = total(), lanes = st.lanes && st.lanes.length ? st.lanes : [neutralLane()];
    root.replaceChildren();
    const pinned = allPins().filter((p) => p.found && p.kind !== "chapter");
    const track = mkTrack("pins");
    const grid = [["Said", track]];
    const ticksTrack = mkTrack("chs");
    grid.push(["Chapters", ticksTrack]);
    const laneTracks = lanes.map((l) => {
      const t = mkTrack("lane " + l.cls);
      for (const b of l.blocks) { const i = el("i", { className: "turn" }); i.style.left = b.left + "%"; i.style.width = `max(2px, ${b.width}%)`; i.dataset.ms = b.start_ms; t.appendChild(i); }
      if (!l.blocks.length) t.appendChild(el("span", { className: "nolane" }, l.speaker == null ? "Not detected yet (see Who talked below)" : ""));
      return [l, t];
    });
    for (const [lab, t] of grid) { root.append(el("div", { className: "r-lab" }, lab), t); }
    for (const [l, t] of laneTracks) {
      const lab = el("div", { className: "r-lab spk-lab " + l.cls });
      lab.append(el("span", { className: "sw" }), el("span", { className: "nm" }, l.name));
      root.append(lab, t);
    }
    // overlay: guides + playhead
    const over = el("div", { className: "over" });
    over.setAttribute("aria-hidden", "true");
    root.appendChild(over);
    const ph = el("i", { className: "playhead" });
    ph.id = "playhead";
    over.appendChild(ph);
    for (const p of pinned) { const g = el("i", { className: "guide" }); g.dataset.pin = p.id; g.style.left = xPct(p.at_ms, T) + "%"; over.appendChild(g); }
    // ticks
    for (const t of chapterTicks(st.chapters, T)) {
      const b = el("button", { type: "button", className: "tick", title: `${fmtClock(t.at_ms)} ${t.title || "Chapter"}` });
      b.dataset.pin = t.id;
      b.setAttribute("aria-label", `Chapter at ${fmtClock(t.at_ms)}: ${t.title || ""}. Play from here.`);
      b.style.left = t.left + "%";
      b.onclick = () => { seekTo(player(), t.at_ms); const l = lineOf(t.id); if (l) l.scrollIntoView({ block: "nearest" }); };
      ticksTrack.appendChild(b);
    }
    // pins, stacked where they would sit on top of each other
    const w = track.clientWidth || root.clientWidth || 600;
    const xs = pinned.map((p) => xPct(p.at_ms, T) * w / 100);
    const rows = crowd(xs, PIN_GAP, MAXROWS);
    track.style.height = ((rows.length ? Math.max(...rows) + 1 : 1) * ROW_PX) + "px";
    pinned.forEach((p, i) => {
      const b = el("button", { type: "button", className: "pin k-" + p.kind });
      b.dataset.pin = p.id;
      b.style.left = xPct(p.at_ms, T) + "%"; b.style.top = rows[i] * ROW_PX + "px";
      const lab = `${KINDS[p.kind].label} at ${fmtClock(p.at_ms)}${p.text ? ": " + p.text : ""}. Play from here.`;
      b.setAttribute("aria-label", lab); b.title = lab;
      b.appendChild(glyph(p.kind, true, 14));
      b.onclick = () => playPin(p);
      track.appendChild(b);
    });
    // pointer scrub on the tracks (the keyboard has the audio controls and the pins)
    for (const t of [track, ticksTrack, ...laneTracks.map((x) => x[1])]) {
      t.onclick = (ev) => {
        if (ev.target !== t && !ev.target.classList.contains("turn")) return;
        const r = t.getBoundingClientRect();
        const ms = msAtPct((ev.clientX - r.left) * 100 / r.width, T);
        const near = t === track ? nearestPin(pinned, ms, T * 14 / r.width) : null;
        if (near) playPin(near); else seekTo(player(), ms);
      };
    }
    legend();
    moveHead();
  }
  function legend() {
    const box = $("stripLegend");
    if (!box) return;
    box.replaceChildren();
    const pins = allPins();
    const lanes = st.lanes || [];
    if (lanes.length) {
      const g = el("span", { className: "lg-group" });
      for (const l of lanes) { const s = el("span", { className: "lg spk-lab " + l.cls }); s.append(el("span", { className: "sw" }), l.name); g.appendChild(s); }
      box.appendChild(g);
    }
    const g2 = el("span", { className: "lg-group" });
    for (const k of legendKinds(pins)) { const s = el("span", { className: "lg" }); s.append(glyph(k, true, 12), KINDS[k].label); g2.appendChild(s); }
    const hollow = pins.filter((p) => !p.found && p.kind !== "chapter").length;
    if (hollow) { const first = pins.find((p) => !p.found && p.kind !== "chapter"); const s = el("span", { className: "lg" }); s.append(glyph(first.kind, false, 12), `${hollow} not found (not on the strip)`); g2.appendChild(s); }
    if (g2.children.length) box.appendChild(g2);
  }
  function moveHead() {
    const ph = $("playhead"), p = player();
    if (ph && p) ph.style.left = xPct(p.currentTime * 1000, total()) + "%";
  }

  // ---- data ---------------------------------------------------------------------------------------------
  async function loadSpeakers() {
    if (!rec) return;
    try {
      const runs = await api(`/api/recordings/${encodeURIComponent(rec)}/diarization-runs`);
      const run = runs.find((r) => r.status === "done" && (r.speakers || []).length);
      if (!run) st.lanes = null;
      else {
        const turns = await api(`/api/diarization-runs/${run.id}/turns`);
        const end = Math.max(0, ...turns.map((t) => t.end_ms || 0));
        st.lanes = laneBlocks(turns, run.speakers, st.audioMs || run.audio_ms || end);
        if (!st.audioMs) st.audioMs = run.audio_ms || end;
      }
    } catch (e) { st.lanes = null; }
    render();
  }
  let raf = 0;
  const loop = () => { moveHead(); raf = requestAnimationFrame(loop); };
  // fold the pinned timeline away (remembered), and tell the sticky side cards how tall the pinned part really is
  function bootFold() {
    const btn = $("stripFold"), head = $("recHeader");
    if (!btn || !head) return;
    const KEY = "details.stripFolded";
    let folded = false;
    try { folded = parseFolded(localStorage.getItem(KEY)); } catch (e) { /* storage blocked: open */ }
    const sync = () => document.documentElement.style.setProperty("--head-h",
      (getComputedStyle(head).position === "sticky" ? head.offsetHeight : 0) + "px");
    const apply = () => {
      const v = foldView(folded);
      head.classList.toggle("folded", folded);
      btn.textContent = v.text; btn.setAttribute("aria-expanded", String(v.expanded));
      sync();
    };
    btn.onclick = () => { folded = !folded; try { localStorage.setItem(KEY, folded ? "1" : "0"); } catch (e) { /* ignore */ } apply(); };
    if (window.ResizeObserver) new ResizeObserver(sync).observe(head);
    window.addEventListener("resize", sync);
    apply();
  }
  function boot() {
    bootFold();
    const p = player();
    if (!p || !$("strip")) return;
    p.addEventListener("play", () => { cancelAnimationFrame(raf); loop(); });
    for (const ev of ["pause", "ended"]) p.addEventListener(ev, () => { cancelAnimationFrame(raf); moveHead(); });
    for (const ev of ["seeked", "timeupdate"]) p.addEventListener(ev, moveHead);
    p.addEventListener("loadedmetadata", () => { if (!st.audioMs) { render(); } });
    if (window.ResizeObserver) { let w = 0; new ResizeObserver((es) => { const n = Math.round(es[0].contentRect.width); if (n !== w) { w = n; render(); } }).observe($("strip")); }
    document.addEventListener("speakers-changed", loadSpeakers);
    render();
    loadSpeakers();
  }
  window.Strip = Object.assign({}, pure, {
    glyph, pinNode,
    setDuration: (ms) => { if (num(ms) && ms > 0) { st.audioMs = ms; render(); } },
    setWriteup: (pins, chapters) => { st.writePins = pins || []; st.chapters = chapters || []; render(); },
    setAsk: (pins) => { st.askPins = pins || []; render(); },
  });
  boot();
})();
