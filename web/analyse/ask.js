/* ask-meeting: the "Ask this meeting" card. askView is pure (node tests); the rest wires the card. */
(function () {
  const A = typeof module !== "undefined" && module.exports ? require("./api.js") : window.AnalyseApi;
  const { api, el, fmtClock, seekTo } = A;

  // -> { answer, quotes: [{ quote, at_ms, label }] } for one stored question
  function askView(q) {
    const a = q.answer;
    if (q.status === "queued") return { answer: "Waiting to answer...", quotes: [] };
    if (q.status === "running") return { answer: "Looking through the transcript...", quotes: [] };
    if (q.status !== "done" || !a) return { answer: "Could not answer: " + (q.error || q.status), quotes: [] };
    if (a.unbacked) return { answer: "No answer: the model could not point to a line in the recording.", quotes: [] };
    if (!a.found) return { answer: "Not found in this recording.", quotes: [] };
    return { answer: a.answer, quotes: (a.quotes || []).map((x) => {
      const at = typeof x.at_ms === "number" ? x.at_ms : null;
      return { quote: x.quote, at_ms: at, label: at === null ? "not found in the transcript" : "▶ " + fmtClock(at) };
    }) };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = { askView }; return; }

  const $ = (id) => document.getElementById(id);
  const rec = new URLSearchParams(location.search).get("rec");
  let run = null, timer = null, sending = false, busy = false;

  function say(text, bad) { $("askMsg").textContent = text || ""; $("askMsg").style.color = bad ? "var(--bad)" : ""; }
  function sync() { $("askGo").disabled = sending || !run || !$("askModel").value || !$("askText").value.trim(); }

  function node(q, open, qi) {
    const v = askView(q);
    const box = el("details", { className: "asked", open });
    box.dataset.id = q.id;
    box.appendChild(el("summary", null, q.text));
    box.appendChild(el("p", null, v.answer));
    v.quotes.forEach((x, i) => {
      const line = el("div", { className: "asked-quote" });
      const S = window.Strip, pin = S && S.askPins([{ quotes: [x] }])[0];
      if (pin) { pin.id = `q${qi}-${i}`; line.appendChild(S.pinNode(pin)); if (pin.found) { line.dataset.pin = pin.id; line.classList.add("pinned"); } }
      if (x.at_ms === null) line.appendChild(el("span", { className: "meta" }, `“${x.quote}” (${x.label})`));
      else {
        const b = el("button", { type: "button", className: "quote-play" }, pin ? `“${x.quote}”` : `${x.label}  “${x.quote}”`);
        b.onclick = () => seekTo($("player"), x.at_ms);
        line.appendChild(b);
      }
      box.appendChild(line);
    });
    return box;
  }

  // newest question open; the others stay as the reader left them
  async function load() {
    clearTimeout(timer);
    let list;
    try { list = await api(`/api/recordings/${encodeURIComponent(rec)}/questions`); }
    catch (e) { say("Could not load the questions: " + e.message, true); if (busy) timer = setTimeout(load, 5000); return; }
    say("");
    const was = new Map(Array.from($("askList").children).map((d) => [d.dataset.id, d.open]));
    $("askList").replaceChildren(...list.map((q, i) => node(q, was.has(q.id) ? was.get(q.id) : i === 0, i)));
    if (window.Strip) window.Strip.setAsk(window.Strip.askPins(list.map(askView)));
    busy = list.some((q) => q.status === "queued" || q.status === "running");
    if (busy) timer = setTimeout(load, 2000);
  }

  async function send(ev) {
    ev.preventDefault();
    if ($("askGo").disabled) return;
    sending = true; sync(); say("");
    try {
      await api(`/api/stt-runs/${run}/questions`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: $("askText").value.trim(), model_id: $("askModel").value }) });
      $("askText").value = "";
      await load();
    } catch (e) { say("Could not ask: " + e.message, true); }
    sending = false; sync();
  }

  async function init() {
    if (!rec) return;
    $("askForm").onsubmit = send;
    $("askText").oninput = sync;
    $("askModel").onchange = sync;
    try {
      const models = await api("/api/models?kind=llm");
      for (const m of models) $("askModel").appendChild(el("option", { value: m.id, disabled: !m.installed }, m.label));
    } catch (e) { say("Could not load AI models: " + e.message, true); }
    await load();
  }

  // called when a transcript run is picked on the page
  window.Ask = { pick: (r) => { run = r && r.status === "done" ? r.id : null; $("askCard").hidden = !run; sync(); } };
  init();
})();
