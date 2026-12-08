// Library: the status and content of one row, and the keyed row update. Pure (no DOM globals); also loaded by `node --test`
// (tests/js/library.test.mjs). library.js sets every text via textContent.
(function () {
  const RUNNING = { stt: "Transcribing...", diarize: "Finding speakers...", analyse: "Writing the brief..." };
  const QUEUED = { stt: "Waiting to transcribe", diarize: "Waiting to find speakers", analyse: "Waiting to write the brief" };
  const BRIEF = { done: "Brief ready", failed: "Brief failed", cancelled: "Brief cancelled", queued: "Waiting to write the brief",
                  running: "Writing the brief..." };

  // -> {text, href, working, canRun}. activity (the newest queued/running/cancelling job) wins over the newest brief.
  function statusOf(r) {
    const a = r.activity, b = r.brief;
    if (a) return { text: a.state === "cancelling" ? "Stopping..." : (a.state === "queued" ? QUEUED : RUNNING)[a.step] || "Working...",
                    href: null, working: true, canRun: false };
    if (!b) return { text: "No brief", href: null, working: false, canRun: true };
    const working = b.status === "queued" || b.status === "running";
    const href = b.status === "done" ? `/analyse?rec=${encodeURIComponent(r.id)}&run=${encodeURIComponent(b.stt_run_id)}` : null;
    return { text: BRIEF[b.status] || b.status, href, working, canRun: !working && b.status !== "done" };
  }

  function needsPoll(list) { return list.some((r) => statusOf(r).working); }

  // Update the rows of `box` to `list`, keyed by tr.dataset.id. h: build(r) -> tr, update(tr, r) (status and buttons only),
  // same(tr, r) (nothing else changed), open(tr) (has a player or a rename field: never moved, removed or rebuilt),
  // holding(tr) (playing or renaming: kept even when outside the list), gone(tr) (mark a kept row that left the list).
  function syncRows(box, list, h) {
    const want = new Set(list.map((r) => r.id)), old = new Map();
    for (const tr of [...box.children]) {
      const id = tr.dataset.id;
      if (want.has(id)) old.set(id, tr);
      else if (h.holding(tr)) h.gone(tr);
      else box.removeChild(tr);
    }
    let at = box.firstChild;
    const skip = () => { while (at && !want.has(at.dataset.id)) at = at.nextSibling; };   // kept rows that left stay put
    skip();
    for (const r of list) {
      let tr = old.get(r.id);
      if (tr && h.open(tr)) { h.update(tr, r); if (tr === at) { at = tr.nextSibling; skip(); } continue; }
      if (tr && h.same(tr, r)) h.update(tr, r);
      else {
        if (tr) { if (at === tr) { at = tr.nextSibling; skip(); } box.removeChild(tr); }
        tr = h.build(r);
      }
      if (tr !== at) box.insertBefore(tr, at);            // a new row, or an idle row moved into place
      else { at = tr.nextSibling; skip(); }
    }
  }

  function fmtDur(ms) {
    const s = Math.round(ms / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
    const p = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${p(m)}:${p(x)}` : `${p(m)}:${p(x)}`;
  }

  // What one row shows (library-search-rows). Line 1: title link + buttons; line 2: date, length, series, status;
  // line 3 only for a transcript hit. opts.trash: the Trash view (Restore only).
  function rowView(r, opts) {
    const status = statusOf(r), rec = encodeURIComponent(r.id), h = r.hit;
    const buttons = opts && opts.trash ? ["Restore"] : ["Play", "Edit", "Delete", ...(status.canRun ? ["Transcribe + Brief"] : [])];
    return {
      title: r.title, href: `/analyse?rec=${rec}`,
      when: new Date(r.started_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }),
      length: fmtDur(r.duration_ms), series: r.series || null, status, buttons,
      hit: h ? { text: h.text, at: fmtDur(h.start_ms), href: `/analyse?rec=${rec}&run=${encodeURIComponent(h.stt_run_id)}&t=${h.start_ms}` } : null,
    };
  }

  // The page's one poll timer. after(my, seq, list, run): only the newest load (my === seq) may touch the timer, so a late
  // older response cannot cancel it; it polls again while `list` has work in progress (a failed load passes the last list).
  function poller(setT, clearT, ms) {
    let t = null;
    return {
      after(my, seq, list, run) {
        if (my !== seq) return false;
        clearT(t);
        t = needsPoll(list) ? setT(run, ms) : null;
        return true;
      },
    };
  }
  const out = { statusOf, needsPoll, syncRows, rowView, fmtDur, poller };
  if (typeof module !== "undefined" && module.exports) { module.exports = out; return; }
  window.LibraryStatus = out;
})();
