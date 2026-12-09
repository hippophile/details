// Library rows: build one row, update it in place, render a list keyed by id (LibraryStatus.syncRows). The document
// is passed in, so `node --test` runs this same code on a fake DOM (tests/js/library.test.mjs). Text via textContent only.
(function () {
  const LS = typeof module !== "undefined" && module.exports ? require("./status.js") : window.LibraryStatus;
  const FP = typeof module !== "undefined" && module.exports ? require("./fingerprint.js") : window.LibraryFingerprint;

  // ctx: trash() -> Trash view?, pipeTitle() -> title for the one-click button or null,
  //      on: {rename(ui), del(ui, tr), restore(ui), oneClick(ui, btn), series(name)} (the page's actions).
  function create(doc, box, ctx) {
    function el(tag, props, text) {
      const e = doc.createElement(tag);
      if (props) Object.assign(e, props);
      if (text != null) e.textContent = text;
      return e;
    }

    // Status: work in progress, else the newest brief (done links to its run). Rewritten only when it changes.
    function fillStatus(ui) {
      const st = LS.statusOf(ui.r), key = st.text + "|" + st.href;
      if (ui.stKey === key) return;
      ui.stKey = key;
      ui.status.className = "st " + (st.href ? "done" : st.working ? "working" : st.text === "No brief" ? "none" : "warn");
      ui.status.textContent = "";
      if (st.href) ui.status.appendChild(el("a", { href: st.href }, st.text));
      else ui.status.textContent = st.text;
    }

    // Fingerprint bar + length + who talked as text. Only the meta block is touched, redrawn when its inputs change.
    function fillFingerprint(ui) {
      const fp = FP.build(ui.r, scale), key = JSON.stringify([fp.width, fp.length, fp.segments]);
      if (ui.fpKey === key) return;
      ui.fpKey = key;
      ui.meta.textContent = "";
      const bar = el("div", { className: "bar" + (fp.none ? " none" : "") });
      bar.setAttribute("style", `width:${fp.width}%`);
      bar.setAttribute("role", "img");
      bar.setAttribute("aria-label", `${fp.length} long. ${fp.none ? "Speakers: " : "Talk share: "}${fp.summary}`);
      for (const sg of fp.segments) {
        const seg = el("i", { className: sg.cls, title: `${sg.label} ${sg.pct}` });
        seg.setAttribute("style", `width:${sg.width}%`);
        bar.appendChild(seg);
      }
      const info = el("div", { className: "info" });
      info.appendChild(el("span", { className: "len" }, fp.length));
      if (fp.none) info.appendChild(el("span", { className: "nospk" }, fp.text));
      for (const sg of fp.segments) {
        const lg = el("span", { className: "spk " + sg.cls });
        lg.append(el("i", { className: "sw" }), el("span", null, sg.label + " "), el("em", null, sg.pct));
        info.appendChild(lg);
      }
      ui.meta.append(bar, info);
    }

    function addPlayer(ui) {
      if (ui.audio) return;
      const a = el("audio", { controls: true, preload: "none", src: `/api/recordings/${ui.r.id}/audio` });
      a.setAttribute("aria-label", "Play " + ui.r.title);
      ui.title.appendChild(a);
      ui.audio = a;
      ui.play.hidden = true;
      a.play().catch(() => {});
    }

    function fillSeries(ui) {
      const sc = ui.series, r = ui.r;
      sc.textContent = "";
      if (r.series) {
        const f = el("button", { type: "button", className: "serieslink", title: "Show only this series" }, "Series: " + r.series);
        f.onclick = () => ctx.on.series(r.series);
        sc.appendChild(f);
      }
    }
    // The search-hit line under the row: redrawn or removed only when it changes; the player and rename stay put.
    function fillHit(ui, hit) {
      const key = JSON.stringify(hit);
      if (ui.hitKey === key) return;
      ui.hitKey = key;
      if (ui.hit) { ui.hit.remove(); ui.hit = null; }
      if (!hit) return;
      ui.hit = el("div", { className: "hit" });
      ui.hit.append(el("span", null, hit.text), el("a", { href: hit.href }, "Open at " + hit.at));
      ui.title.insertBefore(ui.hit, ui.act.nextSibling);
    }
    let scale = 0;                                       // the longest recording in the shown list = full bar width
    // What a row shows apart from status, buttons and hit line: a change rebuilds the row unless a player or rename is open.
    const sigOf = (r) => JSON.stringify([ctx.trash(), r.title, r.series, r.started_at, r.duration_ms]);

    // Two lines (three with a transcript hit), from LS.rowView: title link + buttons; date, length, series, status.
    function buildRow(r) {
      const trash = ctx.trash(), v = LS.rowView(r, { trash });
      const tr = el("tr"), ui = { r, sig: sigOf(r), trash };
      tr.dataset.id = r.id;
      tr._ui = ui;
      const td = ui.title = tr.appendChild(el("td", { className: "rec" }));
      const when = new Date(r.started_at), l1 = el("div", { className: "l1" }), meta = ui.meta = el("div", { className: "meta fp" });
      const day = el("div", { className: "day", title: v.when });
      day.append(el("b", null, String(when.getDate())),
                 el("span", null, when.toLocaleString([], { month: "short" }) + " " + when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })));
      ui.name = l1.appendChild(el("a", { className: "name", href: v.href }, v.title));
      ui.series = l1.appendChild(el("span", { className: "ser" }));
      fillSeries(ui);
      ui.status = el("span", { className: "st" });
      const act = ui.act = el("span", { className: "actions" });
      td.append(day, l1, meta, ui.status, act);
      if (trash) {
        const b = el("button", { type: "button", className: "btn sm quiet" }, "Restore");
        b.onclick = () => ctx.on.restore(ui);
        act.appendChild(b);
      } else {
        const play = ui.play = el("button", { type: "button", className: "btn sm quiet" }, "Play");
        play.onclick = () => addPlayer(ui);
        const ren = el("button", { type: "button", className: "btn sm quiet" }, "Edit");
        ren.onclick = () => ctx.on.rename(ui);
        const del = el("button", { type: "button", className: "btn sm quiet dq" }, "Delete");
        del.onclick = () => ctx.on.del(ui, tr);
        const one = ui.one = el("button", { type: "button", className: "btn sm quiet one", title: ctx.pipeTitle() || "Transcribe, then write the Brief" }, "Transcribe + Brief");
        one.onclick = () => ctx.on.oneClick(ui, one);
        act.append(play, ren, del, one);
      }
      updateRow(tr, r);
      return tr;
    }

    // Status, buttons and hit line only: never touches the title, the rename field or the player.
    function updateRow(tr, r) {
      const ui = tr._ui;
      ui.r = r;
      fillStatus(ui);
      fillFingerprint(ui);
      fillHit(ui, LS.rowView(r, { trash: ui.trash }).hit);
      ui.act.hidden = ui.trash !== ctx.trash();
      if (ui.one) { ui.one.hidden = !LS.statusOf(r).canRun; ui.one.disabled = false; }
    }

    const hooks = {
      build: buildRow,
      update: updateRow,
      same: (tr, r) => tr._ui.sig === sigOf(r),
      open: (tr) => !!(tr._ui.audio || tr._ui.renaming),
      holding: (tr) => !!(tr._ui.renaming || (tr._ui.audio && !tr._ui.audio.paused)),
      gone: (tr) => {                                     // left the list (search, filter, trash, deleted elsewhere) while in use
        tr._ui.stKey = null;
        tr._ui.status.textContent = "Not in this list";
        tr._ui.act.hidden = true;
        fillHit(tr._ui, null);                            // its old line would point at the previous search
      },
    };

    return { render: (list) => { scale = FP.maxDuration(list); return LS.syncRows(box, list, hooks); }, addPlayer, fillSeries };
  }

  const out = { create };
  if (typeof module !== "undefined" && module.exports) { module.exports = out; return; }
  window.LibraryRows = out;
})();
