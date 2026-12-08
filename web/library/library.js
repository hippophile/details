// Library page: list/search, play, edit title and series, trash/restore, import. All text is set via textContent.
(function () {
  const $ = (id) => document.getElementById(id);
  const poll = window.LibraryStatus.poller((fn, ms) => setTimeout(fn, ms), clearTimeout, 5000);
  const rows = $("rows"), statusEl = $("status"), q = $("q"), dlg = $("confirmDlg");
  let trashView = false, timer = null, seq = 0, seriesFilter = "", lastList = [], pipe = null;

  function say(msg, bad) { statusEl.textContent = msg || ""; statusEl.className = bad ? "err" : ""; }
  async function api(path, opts) {
    const r = await fetch(path, opts);
    let j = null;
    try { j = await r.json(); } catch (e) { /* non-JSON error body */ }
    if (!r.ok) throw new Error((j && j.error) || `${r.status} ${r.statusText}`);
    return j;
  }
  function el(tag, props, text) {
    const e = document.createElement(tag);
    if (props) Object.assign(e, props);
    if (text != null) e.textContent = text;
    return e;
  }

  async function oneClick(r, btn) {
    btn.disabled = true;
    try { await api(`/api/recordings/${r.id}/pipeline`, { method: "POST" }); say(`Started: "${r.title}" is being transcribed, then the Brief is written.`); }
    catch (e) { say("Could not start: " + e.message, true); }
    load();
  }

  function confirmTrash(title) {
    return new Promise((resolve) => {
      $("confirmMsg").textContent = `Move "${title}" to the trash? You can restore it for 30 days.`;
      const done = (v) => { dlg.close(); resolve(v); };
      $("confirmYes").onclick = () => done(true);
      $("confirmNo").onclick = () => done(false);
      dlg.oncancel = () => resolve(false);
      dlg.showModal();
    });
  }

  // Rename opens under the title line; the row (and any player in it) stays in place.
  function startRename(ui, names) {
    if (ui.renaming) return;
    const r = ui.r;
    const inp = el("input", { type: "text", className: "rename", value: r.title, maxLength: 200 });
    inp.setAttribute("aria-label", "Recording title");
    const ser = el("input", { type: "text", className: "rename", value: r.series || "", maxLength: 80, placeholder: "Series (optional)" });
    ser.setAttribute("aria-label", "Series");
    ser.setAttribute("list", "seriesNames");
    const dl = el("datalist", { id: "seriesNames" });
    for (const n of names) dl.appendChild(el("option", { value: n }));
    const box = el("div");
    box.append(inp, ser, dl);
    let finished = false;
    const finish = async (save) => {
      if (finished) return;
      finished = true;
      const body = {};
      if (save && inp.value.trim() && inp.value.trim() !== r.title) body.title = inp.value;
      if (save && ser.value.trim() !== (r.series || "")) body.series = ser.value;
      if (Object.keys(body).length) {
        try {
          const j = await api(`/api/recordings/${r.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" },
                                                           body: JSON.stringify(body) });
          ui.r = { ...ui.r, title: j.title, series: j.series };
          ui.name.textContent = j.title;
          R.fillSeries(ui);
          say("Saved.");
        } catch (e) { say("Save failed: " + e.message, true); }
      }
      box.remove();
      ui.name.hidden = false;
      ui.renaming = false;
      load();
    };
    box.addEventListener("keydown", (e) => { if (e.key === "Enter") finish(true); else if (e.key === "Escape") finish(false); });
    box.addEventListener("focusout", (e) => { if (!box.contains(e.relatedTarget)) finish(true); });
    ui.renaming = true;
    ui.name.hidden = true;
    ui.title.insertBefore(box, ui.meta);
    inp.focus();
    inp.select();
  }

  const R = window.LibraryRows.create(document, rows, {
    trash: () => trashView,
    pipeTitle: () => (pipe ? pipe.title : null),
    on: {
      series: (name) => { seriesFilter = name; load(); },
      rename: (ui) => startRename(ui, [...new Set(lastList.map((x) => x.series).filter(Boolean))].sort()),
      oneClick: (ui, btn) => oneClick(ui.r, btn),
      restore: async (ui) => {
        try { await api(`/api/recordings/${ui.r.id}/restore`, { method: "POST" }); say("Restored."); load(); }
        catch (e) { say("Restore failed: " + e.message, true); }
      },
      del: async (ui, tr) => {
        if (!await confirmTrash(ui.r.title)) return;
        try {
          await api(`/api/recordings/${ui.r.id}`, { method: "DELETE" });
          if (ui.audio) ui.audio.pause();
          tr.remove();                                   // the user asked for it: this row goes even with a player open
          say("Moved to trash.");
          load();
        } catch (e) { say("Delete failed: " + e.message, true); }
      },
    },
  });

  function render(list) {
    lastList = list;
    const chip = $("seriesChip");
    chip.hidden = !seriesFilter;
    $("seriesChipName").textContent = seriesFilter;
    R.render(list);
    $("empty").hidden = list.length > 0;
    $("tbl").hidden = rows.children.length === 0;
    if (!list.length) {
      $("empty").textContent = "";
      if (trashView) $("empty").textContent = "The trash is empty.";
      else if (q.value.trim()) $("empty").textContent = "No recordings match your search.";
      else {
        $("empty").appendChild(document.createTextNode("No recordings yet. "));
        $("empty").appendChild(el("a", { href: "/record" }, "Record one"));
        $("empty").appendChild(document.createTextNode(" or import a file."));
      }
    }
  }

  async function load() {
    const my = ++seq;
    const p = new URLSearchParams();
    if (q.value.trim()) p.set("q", q.value.trim());
    if (trashView) p.set("trash", "1");
    if (seriesFilter) p.set("series", seriesFilter);
    try {
      if (!pipe) pipe = await api("/api/pipeline").catch(() => null);      // only its title (which models) is needed
      const list = await api("/api/recordings?" + p);
      if (poll.after(my, seq, list, load)) render(list);
    } catch (e) {
      if (poll.after(my, seq, lastList, load)) say("Could not load the library: " + e.message, true);   // retried while rows are busy
    }
  }

  $("seriesClear").onclick = () => { seriesFilter = ""; load(); };
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 200); });
  $("trashToggle").onclick = () => {
    trashView = !trashView;
    $("trashToggle").setAttribute("aria-pressed", String(trashView));
    $("trashToggle").textContent = trashView ? "Back to library" : "Trash";
    $("listTitle").textContent = trashView ? "Trash" : "Recordings";
    load();
  };

  function importFile(f) {
    if (!f) return;
    const fd = new FormData();
    fd.append("file", f, f.name);
    const x = new XMLHttpRequest();
    $("importBtn").disabled = true;
    say("Importing... uploading 0%");
    x.upload.onprogress = (e) => {
      if (e.lengthComputable) say(e.loaded >= e.total ? "Importing... converting (long files take a while)"
                                                      : `Importing... uploading ${Math.round(100 * e.loaded / e.total)}%`);
    };
    x.onload = () => {
      $("importBtn").disabled = false;
      let j = null;
      try { j = JSON.parse(x.responseText); } catch (e) { /* not JSON */ }
      if (x.status === 201) {
        say(`Imported "${j.title}".`);
        if (trashView) $("trashToggle").click(); else load();
      } else say("Import failed: " + ((j && j.error) || `${x.status} ${x.statusText}`), true);
    };
    x.onerror = () => { $("importBtn").disabled = false; say("Import failed: connection lost.", true); };
    x.open("POST", "/api/recordings/import");
    x.send(fd);
  }
  $("importBtn").onclick = () => $("file").click();
  $("file").onchange = () => { importFile($("file").files[0]); $("file").value = ""; };
  const drop = $("drop");
  for (const ev of ["dragenter", "dragover"]) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); });
  for (const ev of ["dragleave", "drop"]) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); });
  drop.addEventListener("drop", (e) => importFile(e.dataTransfer.files[0]));

  load();
})();
