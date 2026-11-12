// Lahja Live overlay: subscribes to one stream's captions and draws at most
// two right-to-left lines (roll-up). Committed words are solid, drafts are
// lighter. Runs of Latin words are isolated as one left-to-right unit so
// "Call of Duty" keeps its order inside an Arabic line (UAX #9).
(() => {
  "use strict";
  const MAX_LINES = 2;
  const MAX_CHARS = 42;          // per line (Netflix Arabic guideline)
  const KEEP_WORDS = 80;

  const token = location.pathname.split("/").filter(Boolean).pop();
  const band = document.getElementById("band");
  const box = document.getElementById("box");
  const lines = [document.getElementById("l1"), document.getElementById("l2")];

  let committed = [];   // [{text, latin}]
  let drafts = [];

  function fitLines(words) {
    // Fill lines from the newest word backwards; older words roll off the top.
    const out = [];
    let cur = [], len = 0;
    for (let i = words.length - 1; i >= 0; i--) {
      const w = words[i];
      const add = w.text.length + (cur.length ? 1 : 0);
      if (cur.length && len + add > MAX_CHARS) {
        out.unshift(cur);
        if (out.length === MAX_LINES) return out;
        cur = []; len = 0;
      }
      len += cur.length ? w.text.length + 1 : w.text.length;
      cur.unshift(w);
    }
    if (cur.length) out.unshift(cur);
    return out.slice(-MAX_LINES);
  }

  function renderLine(el, words, newest) {
    el.textContent = "";
    let run = null;
    words.forEach((w, i) => {
      const span = document.createElement("span");
      span.className = "w" + (w.draft ? " draft" : "") + (w === newest ? " current" : "");
      span.textContent = w.text;
      if (w.latin) {
        if (!run) {
          run = document.createElement("span");
          run.className = "ltr";
          run.dir = "ltr";
          if (el.childNodes.length) el.append(" ");
          el.append(run);
        } else {
          run.append(" ");
        }
        run.append(span);
      } else {
        run = null;
        if (el.childNodes.length) el.append(" ");
        el.append(span);
      }
    });
  }

  function render() {
    const words = committed.concat(drafts.map(d => ({ ...d, draft: true })));
    const fitted = fitLines(words);
    const newest = words[words.length - 1];
    lines.forEach((el, i) => renderLine(el, fitted[i] || [], newest));
    box.classList.toggle("empty", words.length === 0);
  }

  function applyStyle(s) {
    band.className = `preset-${s.preset || "boxed"} pos-${s.position || "middle"}`;
    document.documentElement.style.setProperty("--size", String(s.size || 1));
    if (s.sent_ms) {
      // PR-07: time from the dashboard change to the overlay showing it.
      requestAnimationFrame(() => requestAnimationFrame(() => {
        const applied = Date.now();
        navigator.sendBeacon?.("/api/metrics/style", new Blob([JSON.stringify({
          token, sent_ms: s.sent_ms, applied_ms: applied,
        })], { type: "application/json" }));
      }));
    }
  }

  function onMessage(msg) {
    switch (msg.type) {
      case "update":
        committed = committed.concat(msg.commit).slice(-KEEP_WORDS);
        drafts = msg.drafts;
        render();
        break;
      case "snapshot":
        committed = msg.commit.slice(-KEEP_WORDS);
        drafts = msg.drafts;
        render();
        break;
      case "clear":
        committed = []; drafts = [];
        render();
        break;
      case "style":
        applyStyle(msg);
        break;
    }
  }

  let retry = 500;
  function connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/captions/${token}`);
    ws.onopen = () => { retry = 500; };
    ws.onmessage = ev => {
      try { onMessage(JSON.parse(ev.data)); }
      catch (e) { console.error("[lahja] bad message", e); }
    };
    ws.onclose = () => {
      setTimeout(connect, retry);
      retry = Math.min(retry * 2, 8000);
    };
  }

  // Demo text when opened with ?demo=1 (for checking placement in LIVE Studio).
  if (new URLSearchParams(location.search).has("demo")) {
    committed = "والله اليوم بنختم القيم مع الشباب، لا تروحون".split(" ").map(t => ({ text: t, latin: false }));
    drafts = [{ text: "Call", latin: true }, { text: "of", latin: true }, { text: "Duty", latin: true }];
  }
  render();
  connect();
})();
