// AI write-up on the Analyse page: model card, output chips, result tabs, tickable checklist, Markdown copy/download.
// Text is only ever set via textContent. Pure helpers are exported for `node --test` (tests/js/outputs.test.mjs).
(function () {
  const A = typeof module !== "undefined" && module.exports ? require("./api.js") : window.AnalyseApi;
  const { api, el, fmtWall, fmtClock, seekTo, isActivateKey } = A;

  // ---- pure helpers -------------------------------------------------------------------------------------
  function canStart(s) { return !!(s.model && s.kinds.length && s.run && !s.busy); }
  function modelLabel(m) {
    const base = `${m.label} · ${m.role} · ~${m.needs_gb} GB`;
    return m.installed ? base : `${base} (not available: ${m.unavailable_reason || "unknown reason"})`;
  }
  function itemMeta(it) {
    const parts = [];
    if (it.owner) parts.push("owner: " + it.owner);
    if (it.due) parts.push("due: " + it.due);
    if (it.severity) parts.push("severity: " + it.severity);
    if (it.verified === false) parts.push("quote not found");
    return parts.join(" · ");
  }
  // A quote with at_ms plays the recording from there; without it, plain text.
  function quoteLabel(it) { return (typeof it.at_ms === "number" ? `▶ ${fmtClock(it.at_ms)} ` : "") + "“" + it.quote + "”"; }
  function countsLine(kd) {
    const v = kd.verified || 0, u = kd.unverified || 0;
    if (!v && !u) return "";
    return `${v} ${v === 1 ? "quote" : "quotes"} found in the transcript, ${u} not found${u ? " (greyed out)" : ""}. ` +
      "Found means the words were said, not that the point is right.";
  }
  // ---- quote-support-check: verdicts are hints from a model; nothing is removed because of one ----------
  // only warnings are shown: on real meetings the model passed quotes that contradict their point
  const SUPPORT = { partly: ["≈", "partly supports", "Quote partly supports the point"],
    no: ["✕", "does not support", "Quote does not support the point"], unchecked: ["?", "not checked", "Quote not checked"] };
  // -> null without a warning; else { cls, glyph, words, title, sr } (sr = the reason, for screen readers)
  function supportBadge(it) {
    const s = it && it.support, v = s && SUPPORT[s.verdict];
    if (!v) return null;
    const why = s.reason ? ": " + s.reason : "";
    return { cls: "sup " + s.verdict, glyph: v[0], words: v[1], title: v[2] + why, sr: why };
  }
  // greyed like an unfound quote: the quote was not found, or the check says it does not support the item
  function greyed(it) { return !!it && (it.verified === false || !!(it.support && it.support.verdict === "no")); }
  function supportLine(content) {
    const n = { supports: 0, partly: 0, no: 0, unchecked: 0 };
    const walk = (x) => {
      if (Array.isArray(x)) x.forEach(walk);
      else if (x && typeof x === "object") {
        if (x.support && x.support.verdict in n) n[x.support.verdict]++;
        Object.values(x).forEach(walk);
      }
    };
    walk(content);
    const checked = n.supports + n.partly + n.no;
    if (!checked && !n.unchecked) return "";
    const warned = [n.no ? `${n.no} ${n.no === 1 ? "does not support its point" : "do not support their point"} (greyed out)` : "",
      n.partly ? `${n.partly} only partly` : ""].filter(Boolean).join(", ");
    return `Checked ${checked}: ${warned || "no warnings"}.` + (n.unchecked ? ` ${n.unchecked} could not be checked.` : "") +
      " No warning does not mean the quote is right: the check is done by a model. Nothing was removed.";
  }
  // job to retry for a kind: only a failed one (the job runner refuses the rest)
  function retryJob(kd, g) { return kd && kd.status === "failed" && g && g.job_id ? g.job_id : null; }
  function groupLabel(g) { return `Analysis #${g.n} · ${g.model_label} · ${g.wall_ms ? "took " + fmtWall(g.wall_ms) : g.status}`; }
  function footer(g) {
    const tps = g.tok_per_s ? ` · ${g.tok_per_s} tok/s` : "";
    return `${groupLabel(g)} · ${g.tokens_in} in / ${g.tokens_out} out tokens${tps}`;
  }
  // Prompt versions (prompt-ab). `versions` = {kind: [1, 2, ...]} from /api/prompts.
  function pickerKinds(versions, ticked) { return ticked.filter((k) => (versions[k] || []).length > 1); }
  function promptVersionsBody(versions, picks, ticked) {
    const out = {};
    for (const k of pickerKinds(versions, ticked)) if (picks[k] != null && picks[k] !== "") out[k] = Number(picks[k]);
    return out;
  }
  function promptsText(prompts, versions) {
    return Object.keys(prompts || {}).filter((k) => (versions[k] || []).length > 1).map((k) => `${k} v${prompts[k]}`).join(", ");
  }
  // Feedback button press: the active one clears the mark, any other sets it.
  function nextFeedback(current, pressed) { return current === pressed ? null : pressed; }
  // The follow-up email exists for a brief that has an output.
  function emailUrl(kd) { return kd && kd.kind === "brief" && kd.output ? `/api/outputs/${kd.output.id}/email` : null; }
  // ---- Brief: the view as plain data (the page turns it into DOM with textContent) -----------------------
  const KINDS = ["brief", "debrief", "notes", "checklist", "tags"];
  function tabKinds(have) { return KINDS.filter((k) => have.includes(k)); }
  // item = { text, meta, quote (an object with quote/at_ms/verified, or null), jump (ms or null), unverified, sub: [] }
  function briefView(c) {
    const decisions = c.decisions || [], byId = Object.fromEntries(decisions.filter((d) => d.id).map((d) => [d.id, d]));
    const mk = (text, o) => Object.assign({ text, meta: "", quote: null, jump: null, after: false, unverified: false, sub: [],
      tick: null, done: false, mark: null, feedback: null, wrong: false, support: null }, o);
    const changed = (d) => mk("changed from: " + d.text, { jump: typeof d.at_ms === "number" ? d.at_ms : null, after: true,
      sub: (d.replaces || []).filter((r) => byId[r]).map((r) => changed(byId[r])) });
    const decided = decisions.map((d, i) => [d, i]).filter(([d]) => d.status !== "replaced").map(([d, i]) => mk("✓ " + d.text, { quote: d, unverified: greyed(d), support: d.support || null,
      mark: i, feedback: d.feedback || null, wrong: d.feedback === "wrong",
      sub: (d.replaces || []).filter((r) => byId[r]).map((r) => changed(byId[r])) }));
    const disagreed = (c.disagreements || []).map((x) => {
      const by = byId[x.settled_by];
      return mk(`⚡ ${x.topic} — ${by ? "settled by: " + by.text : "still open"}`,
        { sub: x.positions.map((p) => mk(`${p.who || "Unknown speaker"}: ${p.stance}`, { quote: p, unverified: greyed(p), support: p.support || null })) });
    });
    const todo = (c.action_items || []).map((a, i) => mk(a.text, { meta: itemMeta(a), quote: a, unverified: greyed(a), support: a.support || null, tick: i, done: !!a.done }));
    const questions = (c.open_questions || []).map((q) => mk("? " + q.text, { quote: q, unverified: greyed(q), support: q.support || null }));
    const chapters = (c.chapters || []).map((h) => {
      const o = { support: h.support || null, unverified: !!(h.support && h.support.verdict === "no") };
      return typeof h.at_ms === "number" ? mk(`${fmtClock(h.at_ms)} ${h.title}`, Object.assign(o, { jump: h.at_ms })) : mk(h.title, o);
    });
    const sections = [{ key: "decided", heading: "Decided", empty: "Nothing was decided.", items: decided },
      { key: "disagreed", heading: "Disagreed", empty: "No disagreements.", items: disagreed },
      { key: "todo", heading: "To do", empty: "Nothing to do.", items: todo },
      { key: "questions", heading: "Open questions", empty: "No open questions.", items: questions }];
    if (chapters.length) sections.push({ key: "chapters", heading: "Chapters", empty: null, items: chapters });
    const notes = [];
    const dn = c.dropped_not_meeting, nd = dn ? dn.decisions + dn.disagreements + dn.action_items : 0;
    if (nd) notes.push(`Not a meeting: ${nd} ${nd === 1 ? "item the model proposed was" : "items the model proposed were"} left out.`);
    if (c.links === "failed") notes.push("Could not work out which decisions replaced earlier ones.");
    if ((c.script_warnings || []).length) notes.push("Some text is in an unexpected alphabet.");
    return { title: "BRIEF · " + c.kind_of_recording, notes, summary: c.summary, sections };
  }
  // ---- Carry-over: open items of the previous meeting in the series (GET /api/recordings/{id}/carry-over) ---
  function carryHref(recId, it) {
    return typeof it.at_ms === "number" ? `/analyse?rec=${encodeURIComponent(recId)}&run=${encodeURIComponent(it.stt_run_id)}&t=${it.at_ms}` : null;
  }
  function localDate(iso) {
    const d = new Date(iso), p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }
  // -> null without a previous meeting; else { heading, empty, todos: [{text, meta, outputId, idx, href}], questions: [{text, href}] }
  function carryView(prev) {
    if (!prev) return null;
    const todos = (prev.todos || []).map((t) => ({ text: t.text, meta: itemMeta(t), outputId: t.output_id, idx: t.idx, href: carryHref(prev.recording_id, t) }));
    const questions = (prev.questions || []).map((q) => ({ text: "? " + q.text, href: carryHref(prev.recording_id, q) }));
    return { heading: `From last meeting — ${prev.title}, ${localDate(prev.started_at)}`, empty: !todos.length && !questions.length, todos, questions };
  }
  // Fills `host` from a carryView; tick(outputId, idx, saved) makes the checkbox. -> false (nothing added) when there is nothing open.
  function renderCarry(host, v, tick) {
    if (!v || v.empty) return false;
    host.appendChild(el("h2", null, v.heading));
    const jump = (x, ul) => {
      if (!x.href) return;
      const a = el("a", { href: x.href, className: "quote quote-play", title: "Open the previous recording at this moment" }, "▶");
      ul.lastChild.appendChild(a);
    };
    if (v.todos.length) {
      const ul = el("ul");
      for (const x of v.todos) {
        const li = el("li", { className: "item ck" }), box = tick(x.outputId, x.idx, () => li.remove());
        const lab = el("label", null, x.text);
        lab.htmlFor = box.id;
        li.append(box, lab);
        if (x.meta) li.appendChild(el("span", { className: "meta" }, "  " + x.meta));
        ul.appendChild(li);
        jump(x, ul);
      }
      host.appendChild(ul);
    }
    if (v.questions.length) {
      const ul = el("ul");
      for (const x of v.questions) { ul.appendChild(el("li", { className: "item" }, x.text)); jump(x, ul); }
      host.appendChild(ul);
    }
    return true;
  }
  const exported = { supportBadge, greyed, supportLine, renderCarry, carryView, carryHref, canStart, modelLabel, itemMeta, footer, groupLabel, pickerKinds, promptVersionsBody, promptsText, quoteLabel, countsLine, retryJob, briefView, tabKinds, nextFeedback, emailUrl };
  if (typeof module !== "undefined" && module.exports) { module.exports = exported; return; }

  // ---- page ---------------------------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);
  const rec = new URLSearchParams(location.search).get("rec");
  const TITLES = { brief: "Brief", debrief: "Debrief", notes: "Notes", checklist: "Checklist", tags: "Tags" };
  let models = [], doneRuns = [], source = "", watching = null, shown = null, tab = null;
  let versions = {};            // {kind: [version numbers]}; a version select shows only for kinds with more than one
  let checking = null;          // job id of the running quote check (quote-support-check)
  let pinMap = new Map();       // item of the shown content -> its pin (strip.js): a line with a pin shows shape + time and lights its pin
  const pinFor = (it) => pinMap.get(it) || null;
  function pinLine(li, pin) {
    if (!pin || !window.Strip) return;
    li.classList.add("pinned");
    if (pin.found) li.dataset.pin = pin.id; else li.classList.add("hollow");
    li.prepend(window.Strip.pinNode(pin));
  }

  async function loadVersions() {
    try {
      const j = await api("/api/prompts");
      versions = Object.fromEntries(j.kinds.map((k) => [k.kind, k.versions.map((v) => v.version)]));
    } catch (e) { versions = {}; }
    syncPickers();
  }
  function syncPickers() {
    const ticked = kindsOn(), want = pickerKinds(versions, ticked);
    for (const chip of document.querySelectorAll("#aiSlot .chip")) {
      const kind = chip.querySelector("input[data-kind]").dataset.kind;
      let sel = chip.parentElement.querySelector(`select[data-pv="${kind}"]`);
      if (!want.includes(kind)) { if (sel) sel.remove(); continue; }
      if (sel) continue;
      sel = el("select", { className: "pv-select" });
      sel.dataset.pv = kind;
      sel.setAttribute("aria-label", `Prompt version for ${TITLES[kind]}`);
      const latest = Math.max(...versions[kind]);
      for (const v of versions[kind]) sel.appendChild(el("option", { value: String(v) }, `v${v}` + (v === latest ? " (latest)" : "")));
      sel.value = String(latest);
      chip.after(sel);
    }
  }
  function picks() {
    const out = {};
    for (const s of document.querySelectorAll("#aiSlot select[data-pv]")) out[s.dataset.pv] = s.value;
    return out;
  }

  function msg(text, bad) { $("aiMsg").textContent = text || ""; $("aiMsg").style.color = bad ? "var(--bad)" : ""; }
  function kindsOn() { return Array.from(document.querySelectorAll("#aiSlot input[data-kind]")).filter((i) => i.checked).map((i) => i.dataset.kind); }

  function syncStart() {
    syncPickers();
    const m = models.find((x) => x.id === $("aiModel").value);
    $("aiStart").disabled = !canStart({ model: m && m.installed ? m.id : "", kinds: kindsOn(), run: source, busy: !!watching });
    $("aiReason").textContent = !doneRuns.length ? "Run a speech model first: the AI works on a finished transcript." :
      !$("aiModel").value ? "Choose an AI model to start." : !kindsOn().length ? "Pick at least one output." : "";
  }

  async function loadModels() {
    const sel = $("aiModel");
    try { models = await api("/api/models?kind=llm"); } catch (e) { models = []; $("aiReason").textContent = "Could not load AI models: " + e.message; }
    sel.replaceChildren(el("option", { value: "" }, "Choose AI model"));
    for (const m of models) sel.appendChild(el("option", { value: m.id, disabled: !m.installed }, modelLabel(m)));
    sel.value = "";
    syncStart();
  }

  // ---- runs / sources -----------------------------------------------------------------------------------
  function setRuns(runs, selected) {
    doneRuns = runs.filter((r) => r.status === "done");
    const sel = $("aiSource");
    const keep = selected && selected.status === "done" ? selected.id : (doneRuns.some((r) => r.id === source) ? source : (doneRuns[0] || {}).id || "");
    sel.replaceChildren(...doneRuns.map((r) => el("option", { value: r.id }, r.label)));
    sel.value = keep;
    source = keep;
    syncStart();
    if (source) refreshGroups();
  }
  function pick(run) { if (run && run.status === "done" && run.id !== source) { source = run.id; $("aiSource").value = source; syncStart(); refreshGroups(); } }

  async function refreshGroups() {
    if (!source) return;
    let groups = [];
    try { groups = await api(`/api/stt-runs/${source}/analyses`); } catch (e) { return; }
    const live = groups.find((g) => g.status === "queued" || g.status === "running");
    if (live && live.job_id) watch(live.job_id, live.group_id, live.model_label);
    else if (!shown && groups.length) show(groups[0].group_id);
  }

  function decorate(li, run) {
    if (run.status !== "done") return;
    api(`/api/stt-runs/${run.id}/analyses`).then((groups) => {
      if (!groups.length) return;
      const ul = el("ul", { className: "analyses", "aria-label": "Analyses of this transcript" });
      for (const g of groups) {
        const row = el("li", { className: "analysis" + (shown === g.group_id ? " sel" : ""), tabIndex: 0 });
        row.setAttribute("role", "button");
        row.appendChild(el("span", { className: "label" }, g.label));
        row.appendChild(el("span", { className: "st " + g.status }, g.status));
        const used = promptsText(g.prompts, versions);
        if (used) row.appendChild(el("span", { className: "pv-used meta" }, used));
        const open = (ev) => { ev.stopPropagation(); pick(run); show(g.group_id); };
        row.onclick = open;
        row.onkeydown = (ev) => { if (ev.target === row && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); open(ev); } };
        ul.appendChild(row);
      }
      li.appendChild(ul);
    }).catch(() => {});
  }

  // ---- start + watch ------------------------------------------------------------------------------------
  async function start() {
    const model = $("aiModel").value;
    $("aiStart").disabled = true;
    try {
      const r = await api(`/api/stt-runs/${source}/analyses`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model_id: model, kinds: kindsOn(), output_language: $("aiLang").value,
          prompt_versions: promptVersionsBody(versions, picks(), kindsOn()),
          diarization_run_id: window.Speakers ? window.Speakers.labelRunId() : undefined }) });
      msg("");
      watch(r.job_id, r.group_id, (models.find((m) => m.id === model) || {}).label);
    } catch (e) { msg("Could not start: " + e.message, true); syncStart(); }
  }
  function watch(jobId, groupId, label) {
    if (watching && watching.id === jobId) return;
    stopWatch();
    const poll = async () => {
      let j;
      try { j = await api(`/api/jobs/${jobId}`); } catch (e) { return; }
      const pct = j.step_progress != null ? Math.round(j.step_progress * 100) + "%" : "";
      $("aiStatus").textContent = j.status === "queued" ? "Waiting in the queue" : (j.message || j.step || j.status) + (j.step === "analyse" ? " " + pct : "");
      if (["done", "failed", "cancelled"].includes(j.status)) {
        stopWatch();
        if (j.status !== "done") msg(`Analysis ${j.status}${j.error ? ": " + j.error : ""}`, true);
        await show(groupId);
        document.dispatchEvent(new CustomEvent("analyses-changed"));
      }
    };
    watching = { id: jobId, timer: setInterval(poll, 1500) };
    if (window.Insights) window.Insights.attach($("aiInsightsHost"), jobId);
    if (window.LiveStream) window.LiveStream.attach(jobId, label);
    $("aiCancel").hidden = false;
    syncStart();
    poll();
  }
  function stopWatch() {
    if (watching) clearInterval(watching.timer);
    watching = null;
    if (window.LiveStream) window.LiveStream.detach();
    $("aiCancel").hidden = true;
    $("aiStatus").textContent = "";
    syncStart();
  }

  // ---- result rendering ---------------------------------------------------------------------------------
  async function show(groupId) {
    let g;
    try { g = await api(`/api/analyses/${groupId}`); } catch (e) { msg("Could not load the analysis: " + e.message, true); return; }
    shown = g.group_id;
    $("aiResults").hidden = false;
    $("aiFooter").textContent = footer(g);
    const kinds = tabKinds(g.kinds.map((x) => x.kind));
    if (!tab || !kinds.includes(tab)) tab = kinds[0];
    const tabs = $("aiTabs");
    tabs.replaceChildren();
    for (const k of kinds) {
      const t = el("button", { type: "button", className: "tab" + (k === tab ? " active" : "") }, TITLES[k]);
      t.setAttribute("role", "tab");
      t.setAttribute("aria-selected", k === tab ? "true" : "false");
      t.onclick = () => { tab = k; show(groupId); };
      tabs.appendChild(t);
    }
    const kd = g.kinds.find((x) => x.kind === tab);
    const pins = kd && kd.output && window.Strip ? window.Strip.pinsFromContent(kd.kind, kd.output.content) : [];
    pinMap = new Map(pins.map((p) => [p.item, p]));
    const bk = g.kinds.find((x) => x.kind === "brief");
    if (window.Strip) window.Strip.setWriteup(pins, bk && bk.output ? bk.output.content.chapters || [] : []);
    renderKind($("aiPanel"), kd, g);
    const out = kd && kd.output;
    $("aiCopy").disabled = $("aiDownload").disabled = !out;
    $("aiCopy").onclick = () => copyMd(`/api/outputs/${out.id}/markdown`);
    const mail = emailUrl(kd);
    $("aiEmail").hidden = !mail;
    $("aiEmail").onclick = () => copyMd(mail, "Copied the email.");
    $("aiDownload").onclick = () => download(`/api/outputs/${out.id}/markdown?download=1`);
    const any = g.kinds.some((x) => x.output);
    $("aiCopyAll").disabled = $("aiDownloadAll").disabled = !any;
    $("aiCopyAll").onclick = () => copyMd(`/api/analyses/${g.group_id}/markdown`);
    $("aiDownloadAll").onclick = () => download(`/api/analyses/${g.group_id}/markdown?download=1`);
    for (const row of document.querySelectorAll(".analysis")) row.classList.remove("sel");
    $("aiInspect").disabled = !kd || !kd.run_id;
    $("aiInspect").onclick = () => window.Insights && window.Insights.inspect(kd.run_id);
    $("aiSupport").disabled = !!checking || ["queued", "running"].includes(g.status) || !g.kinds.some((x) => x.output && hasFound(x.output.content));
    $("aiSupport").onclick = () => checkQuotes(g.group_id);
    $("aiLog").disabled = !g.job_id;
    $("aiLog").onclick = () => window.Insights && window.Insights.attach($("aiInsightsHost"), g.job_id, { finished: !["queued", "running"].includes(g.status) });
  }

  function hasFound(x) {
    if (Array.isArray(x)) return x.some(hasFound);
    return !!x && typeof x === "object" && ((x.verified === true && !!x.quote) || Object.values(x).some(hasFound));
  }
  // "Check quotes": one support job for the shown analysis, polled until it ends, then the write-up is shown again
  async function checkQuotes(groupId) {
    $("aiSupport").disabled = true;
    let r;
    try { r = await api(`/api/analyses/${groupId}/support`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); }
    catch (e) { msg("Could not check the quotes: " + e.message, true); $("aiSupport").disabled = false; return; }
    checking = r.job_id;
    msg("Checking quotes: waiting in the queue");
    const timer = setInterval(async () => {
      let j;
      try { j = await api(`/api/jobs/${r.job_id}`); } catch (e) { return; }
      if (!["done", "failed", "cancelled"].includes(j.status)) {
        msg(j.status === "queued" ? "Checking quotes: waiting in the queue" : "Checking quotes: " + (j.message || j.step || j.status));
        return;
      }
      clearInterval(timer);
      checking = null;
      if (j.status === "done") msg("Quotes checked. The check is done by a model and can be wrong: play a quote to be sure.");
      else msg(`Quote check ${j.status}${j.error ? ": " + j.error : ""}`, true);
      if (shown) await show(shown);
    }, 1500);
  }

  function renderKind(panel, kd, g) {
    panel.replaceChildren();
    if (!kd) return;
    if (kd.status === "failed" || kd.status === "cancelled") {
      panel.appendChild(el("div", { className: "bad-note" }, `${kd.status}: ${kd.error || ""}`));
      const job = retryJob(kd, g);
      if (job) {
        const b = el("button", { type: "button", className: "btn sm" }, "Retry");
        b.onclick = async () => {
          b.disabled = true;
          try { await api(`/api/jobs/${job}/retry`, { method: "POST" }); msg(""); watch(job, g.group_id, g.model_label); }
          catch (e) { b.disabled = false; msg("Retry failed: " + e.message, true); }
        };
        panel.appendChild(b);
      }
      return;
    }
    if (kd.status !== "done") { panel.appendChild(el("div", { className: "meta" }, "Working on it...")); return; }
    if (kd.schema_valid === false || !kd.output) {
      panel.appendChild(el("div", { className: "bad-note" }, "model returned invalid JSON"));
      if (kd.validation_errors) panel.appendChild(el("div", { className: "meta" }, kd.validation_errors.join("; ")));
      panel.appendChild(el("pre", { className: "rawtext" }, kd.raw_text || ""));
      return;
    }
    const c = kd.output.content;
    if (countsLine(kd)) panel.appendChild(el("div", { className: "meta" }, countsLine(kd)));
    if (supportLine(c)) panel.appendChild(el("div", { className: "meta" }, supportLine(c)));
    if (kd.kind === "brief") briefPanel(panel, c, kd.output.id);
    else if (kd.kind === "checklist") { panel.appendChild(el("h3", null, c.title)); panel.appendChild(checklist(kd.output.id, c.items)); }
    else if (kd.kind === "tags") panel.appendChild(tagPills(c.tags));
    else if (kd.kind === "notes") {
      panel.appendChild(el("h3", null, c.title));
      for (const s of c.sections) { panel.appendChild(el("h3", null, s.heading)); panel.appendChild(bullets(s.bullets)); }
    } else {
      panel.appendChild(el("p", { className: "summary" }, c.summary));
      const lists = [["Decisions", c.decisions], ["Action items", c.action_items], ["Risks", c.risks], ["Open questions", c.open_questions]];
      for (const [title, items] of lists) if (items.length) { panel.appendChild(el("h3", null, title)); panel.appendChild(bullets(items)); }
    }
  }

  function briefPanel(panel, c, outputId) {
    const v = briefView(c);
    panel.appendChild(el("h3", null, v.title));
    for (const n of v.notes) panel.appendChild(el("div", { className: "bad-note" }, n));
    panel.appendChild(el("p", { className: "summary" }, v.summary));
    const empties = [];
    for (const s of v.sections) {
      if (!s.items.length) { empties.push(s.empty); continue; }       // empty sections fold into one muted line
      panel.appendChild(el("h3", null, s.heading));
      panel.appendChild(briefList(s.items, s.key === "chapters" ? "chapters" : null, outputId));
    }
    if (empties.length) panel.appendChild(el("div", { className: "meta empties" }, empties.join(" ")));
  }
  // The previous meeting's open to-dos and questions, in their own card. A failed load just leaves the card hidden.
  async function showCarry() {
    let v;
    try { v = carryView((await api(`/api/recordings/${encodeURIComponent(rec)}/carry-over`)).previous); } catch (e) { return; }
    $("carryCard").hidden = !renderCarry($("carryBody"), v, (id, i, saved) => tickBox(id, i, false, saved, carryMsg));
  }
  function carryMsg(text, bad) { $("carryMsg").textContent = text || ""; $("carryMsg").style.color = bad ? "var(--bad)" : ""; }
  function briefList(items, cls, outputId) {
    const ul = el("ul", cls ? { className: cls } : null);
    items.forEach((x, idx) => {
      const li = el("li", { className: "item" + (x.unverified ? " unverified" : "") });
      if (x.tick !== null) {
        const box = tickBox(outputId, x.tick, x.done), lab = el("label", null, x.text);
        lab.htmlFor = box.id;
        li.classList.add("ck");
        li.append(box, lab);
      } else if (x.jump !== null) {
        const b = el("button", { type: "button", className: "quote quote-play", title: "Play the recording from here" },
          x.after ? `${x.text} ▶ ${fmtClock(x.jump)}` : "▶ " + x.text);
        b.onclick = () => seekTo($("player"), x.jump);
        li.appendChild(b);
      } else li.appendChild(el("span", null, x.text));
      if (x.wrong) li.classList.add("wrong");
      if (x.meta) li.appendChild(el("span", { className: "meta" }, "  " + x.meta));
      if (x.mark !== null) li.appendChild(feedbackButtons(li, outputId, x));
      const pin = cls === "chapters" ? (x.jump !== null ? { id: "c" + idx, kind: "chapter", found: true, at_ms: x.jump } : null) : (x.quote ? pinFor(x.quote) : null);
      if (x.quote && x.quote.quote) li.appendChild(quoteNode(x.quote, pin));
      if (supportBadge(x)) li.appendChild(supportNode(x));
      if (x.sub.length) li.appendChild(briefList(x.sub, null, outputId));
      if (cls === "chapters") { if (pin) li.dataset.pin = pin.id; }
      else pinLine(li, pin);
      ul.appendChild(li);
    });
    return ul;
  }
  // ✓ / ✗ on a decision: PATCH the mark, then show it (wrong = struck through and "marked wrong"); a failed save changes nothing.
  function feedbackButtons(li, outputId, x) {
    const wrap = el("span", { className: "fb" }), note = el("span", { className: "meta fb-note" }, x.wrong ? " marked wrong" : "");
    const btns = {};
    const show = () => {
      for (const [v, b] of Object.entries(btns)) b.setAttribute("aria-pressed", String(x.feedback === v));
      li.classList.toggle("wrong", x.feedback === "wrong");
      note.textContent = x.feedback === "wrong" ? " marked wrong" : "";
    };
    for (const [v, glyph, label] of [["right", "✓", "Mark this decision right"], ["wrong", "✗", "Mark this decision wrong"]]) {
      const b = el("button", { type: "button", className: "fb-btn", title: label }, glyph);
      b.setAttribute("aria-label", label);
      b.onclick = async () => {
        const want = nextFeedback(x.feedback, v);
        try {
          await api(`/api/outputs/${outputId}/decisions/${x.mark}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ feedback: want }) });
          x.feedback = want;
          show();
          msg("");
        } catch (e) { msg("Could not save the mark: " + e.message, true); }
      };
      btns[v] = b;
      wrap.appendChild(b);
    }
    wrap.appendChild(note);
    show();
    return wrap;
  }
  function tickBox(outputId, i, done, saved, say = msg) {
    const box = el("input", { type: "checkbox", id: `ck-${outputId}-${i}`, checked: !!done });
    box.onchange = async () => {
      const want = box.checked;
      try {
        await api(`/api/outputs/${outputId}/items/${i}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done: want }) });
        say("");
        if (saved) saved();
      } catch (e) { box.checked = !want; say("Could not save the tick: " + e.message, true); }
    };
    return box;
  }
  function itemNode(it, tag) {
    const li = el(tag || "li", { className: "item" + (greyed(it) ? " unverified" : "") });
    li.appendChild(el("span", null, it.text));
    const meta = itemMeta(it);
    if (meta) li.appendChild(el("span", { className: "meta" }, "  " + meta));
    const pin = pinFor(it);
    if (it.quote) li.appendChild(quoteNode(it, pin));
    if (supportBadge(it)) li.appendChild(supportNode(it));
    pinLine(li, pin);
    return li;
  }
  function quoteNode(it, pin) {
    if (pin && !pin.found) return el("div", { className: "quote" }, "“" + it.quote + "”");     // the time is on the pin button of the line
    if (typeof it.at_ms !== "number") return el("div", { className: "quote" }, quoteLabel(it));
    const b = el("button", { type: "button", className: "quote quote-play", title: "Play the recording from here" }, pin ? "“" + it.quote + "”" : quoteLabel(it));
    b.onclick = () => seekTo($("player"), it.at_ms);
    return b;
  }
  // small verdict badge next to a quote: glyph + words visible, the reason in the title and for screen readers
  function supportNode(it) {
    const b = supportBadge(it);
    if (!b) return document.createTextNode("");
    const s = el("span", { className: b.cls, title: b.title }, `${b.glyph} ${b.words}`);
    if (b.sr) s.appendChild(el("span", { className: "sr" }, b.sr));
    return s;
  }
  function bullets(items) { const ul = el("ul"); for (const it of items) ul.appendChild(itemNode(it)); return ul; }
  function tagPills(tags) {
    const ul = el("ul", { className: "tagpills" });
    for (const t of tags) {
      const li = el("li", { className: "tagpill" + (greyed(t) ? " unverified" : ""), title: t.quote || "" }, t.name);
      if (typeof t.at_ms === "number") {
        li.classList.add("seek");
        li.tabIndex = 0;
        li.setAttribute("role", "button");
        li.title = `${t.quote || ""} (play from ${fmtClock(t.at_ms)})`;
        li.onclick = () => seekTo($("player"), t.at_ms);
        li.onkeydown = (ev) => { if (isActivateKey(ev)) { ev.preventDefault(); seekTo($("player"), t.at_ms); } };
      }
      const pin = pinFor(t);
      if (pin && window.Strip) {
        li.dataset.pin = pin.found ? pin.id : "";
        if (!pin.found) li.removeAttribute("data-pin");
        li.prepend(window.Strip.glyph(pin.kind, pin.found, 12), " ");
        if (pin.found) li.appendChild(el("span", { className: "pt" }, " " + fmtClock(pin.at_ms)));
      }
      if (supportBadge(t)) li.appendChild(supportNode(t));
      ul.appendChild(li);
    }
    return ul;
  }
  function checklist(outputId, items) {
    const ul = el("ul", { className: "ckl" });
    items.forEach((it, i) => {
      const li = el("li", { className: "ck" + (greyed(it) ? " unverified" : "") });
      const box = tickBox(outputId, i, it.done);
      const lab = el("label", null, it.text);
      lab.htmlFor = box.id;
      li.append(box, lab);
      const meta = itemMeta(it);
      if (meta) li.appendChild(el("span", { className: "meta" }, meta));
      const pin = pinFor(it);
      if (it.quote) li.appendChild(quoteNode(it, pin));
      if (supportBadge(it)) li.appendChild(supportNode(it));
      pinLine(li, pin);
      ul.appendChild(li);
    });
    return ul;
  }

  // ---- Markdown copy / download -------------------------------------------------------------------------
  async function copyMd(url, done) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
      await navigator.clipboard.writeText(await r.text());
      msg(done || "Copied Markdown to the clipboard.");
    } catch (e) { msg("Copy failed: " + e.message, true); }
  }
  function download(url) {
    const a = el("a", { href: url });
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  // ---- boot ---------------------------------------------------------------------------------------------
  window.Outputs = { setRuns, pick, decorate };
  if (!rec) return;
  $("aiStart").onclick = start;
  $("aiModel").onchange = syncStart;
  $("aiSource").onchange = () => { source = $("aiSource").value; shown = null; tab = null; $("aiResults").hidden = true; syncStart(); refreshGroups(); };
  for (const i of document.querySelectorAll("#aiSlot input[data-kind]")) i.onchange = syncStart;
  $("aiCancel").onclick = async () => {
    if (!watching) return;
    try { await api(`/api/jobs/${watching.id}/cancel`, { method: "POST" }); msg("Cancelling..."); } catch (e) { msg("Cancel failed: " + e.message, true); }
  };
  loadModels();
  loadVersions();
  showCarry();
})();
