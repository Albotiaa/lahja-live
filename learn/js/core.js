// App shell: progress state (localStorage), XP, levels, badges, streak, the
// progress map, chapter pages with progressive steps, quizzes and the router.
(() => {
  "use strict";
  const LL = (window.LL = window.LL || {});
  const { h } = LL.u;
  const D = (LL.D = window.LAHJA_DATA || null);
  LL.chapters = [];
  LL.chapter = def => { LL.chapters.push(def); LL.chapters.sort((a, b) => a.id - b.id); };

  // ------------------------------------------------------------ icons (stroke, 24px)
  const P = {
    check: "M5 12.5l4.2 4.2L19 7",
    bolt: "M13 2L4.5 13.5H11L10 22l8.5-11.5H12L13 2z",
    flame: "M12 22c4 0 7-2.8 7-6.8 0-3.6-2.4-5.6-3.6-8.2-.5 2-1.6 3-2.8 3.4C12.8 7 11.6 4.3 9 2c.3 3.3-1.6 5.3-3.1 7.3C4.7 10.9 5 12.6 5 15.2 5 19.2 8 22 12 22z",
    star: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z",
    wave: "M2 12h2l2-6 3 12 3-15 3 15 3-9 2 3h2",
    spectro: "M4 20V9M8 20V4M12 20v-8M16 20V7M20 20v-5",
    gate: "M4 21V8l8-5 8 5v13M9 21v-6h6v6",
    layers: "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5",
    path: "M4 19c4 0 4-6 8-6s4-6 8-6M4 19h.01M20 7h.01",
    agree: "M4 7h10M4 12h10M4 17h6M17 10l2 2 3-4",
    bug: "M9 7V5a3 3 0 016 0v2M6 11H3m18 0h-3M6 16H3m18 0h-3M8 7h8a2 2 0 012 2v5a6 6 0 01-12 0V9a2 2 0 012-2zM12 11v9",
    ghost: "M6 20V10a6 6 0 0112 0v10l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5L6 20zM10 11h.01M14 11h.01",
    rtl: "M20 6H8M20 12H4M20 18H11M7 3l-3 3 3 3",
    ruler: "M3 17L17 3l4 4L7 21l-4-4zM7 13l2 2M10 10l2 2M13 7l2 2",
    dice: "M5 4h14a1 1 0 011 1v14a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1zM8.5 8.5h.01M15.5 15.5h.01M15.5 8.5h.01M8.5 15.5h.01M12 12h.01",
    shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4",
    mic: "M12 15a3 3 0 003-3V6a3 3 0 10-6 0v6a3 3 0 003 3zm5-3a5 5 0 01-10 0M12 17v4m-3 0h6",
    cards: "M7 4h11a2 2 0 012 2v11M4 8h11a1 1 0 011 1v10a1 1 0 01-1 1H4a1 1 0 01-1-1V9a1 1 0 011-1z",
    trophy: "M8 4h8v5a4 4 0 01-8 0V4zM8 6H5a3 3 0 003 4M16 6h3a3 3 0 01-3 4M12 13v4M8 21h8M9 17h6v4H9z",
    arrow: "M5 12h14M13 6l6 6-6 6",
    back: "M19 12H5M11 6l-6 6 6 6",
    map: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
    print: "M7 9V3h10v6M7 17H4v-7h16v7h-3M7 14h10v7H7z",
    target: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 16a4 4 0 100-8 4 4 0 000 8zM12 12h.01",
  };
  const icon = (name, cls) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    el.setAttribute("viewBox", "0 0 24 24"); el.setAttribute("fill", "none"); el.setAttribute("stroke", "currentColor");
    el.setAttribute("stroke-width", "1.8"); el.setAttribute("stroke-linecap", "round"); el.setAttribute("stroke-linejoin", "round");
    el.setAttribute("aria-hidden", "true"); if (cls) el.setAttribute("class", cls);
    el.innerHTML = `<path d="${P[name] || P.star}"/>`;
    return el;
  };
  LL.icon = icon;

  // ------------------------------------------------------------ state
  const KEY = "lahja.learn.v1";
  const blank = () => ({ v: 1, xp: 0, steps: {}, quiz: {}, once: {}, badges: {}, days: [], cards: {}, done: {} });
  let S = blank();
  try { const raw = localStorage.getItem(KEY); if (raw) S = { ...blank(), ...JSON.parse(raw) }; } catch { /* private mode: progress lives for this tab only */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch { /* storage unavailable */ } };
  LL.state = () => S;
  LL.save = save;
  LL.resetProgress = () => { S = blank(); save(); route(); };

  const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
  function touchDay() {
    const t = today();
    if (!S.days.includes(t)) { S.days.push(t); S.days = S.days.slice(-60); save(); if (streak() >= 3) award("streak3"); }
  }
  function streak() {
    const set = new Set(S.days); let n = 0; const d = new Date();
    if (!set.has(today())) d.setDate(d.getDate() - 1);
    for (;;) {
      const k = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      if (!set.has(k)) break;
      n++; d.setDate(d.getDate() - 1);
    }
    return n;
  }

  const LEVELS = [
    [0, "Listener"], [150, "Annotator"], [400, "Decoder"], [750, "Streamer"],
    [1200, "Evaluator"], [1800, "Defender"], [2600, "Examiner-ready"],
  ];
  function level(xp = S.xp) {
    let i = 0;
    while (i + 1 < LEVELS.length && xp >= LEVELS[i + 1][0]) i++;
    const [base, name] = LEVELS[i];
    const next = LEVELS[i + 1];
    return { n: i + 1, name, base, next: next ? next[0] : null, nextName: next ? next[1] : null,
      frac: next ? (xp - base) / (next[0] - base) : 1 };
  }
  LL.level = level;

  const BADGES = {
    c1: ["On air", "Finish chapter 1", "mic"],
    c2: ["Spectrogram reader", "Finish chapter 2", "spectro"],
    c3: ["Gatekeeper", "Finish chapter 3", "gate"],
    c4: ["Inside Whisper", "Finish chapter 4", "layers"],
    c5: ["Path finder", "Finish chapter 5", "path"],
    c6: ["Agreement", "Finish chapter 6", "agree"],
    bughunter: ["Bug hunter", "Find all three I-10 bugs", "bug"],
    c7: ["Ghost buster", "Finish chapter 7", "ghost"],
    c8: ["Bidi fixer", "Finish chapter 8", "rtl"],
    c9: ["Edit distance", "Finish chapter 9", "ruler"],
    c10: ["Resampler", "Finish chapter 10", "dice"],
    c11: ["Critic", "Finish chapter 11", "shield"],
    c12: ["Viva ready", "Finish chapter 12", "trophy"],
    cards: ["Flashcard pro", "Know 20 viva cards", "cards"],
    perfect: ["Flawless", "A perfect quiz", "star"],
    streak3: ["Three-day streak", "Study on 3 days in a row", "flame"],
    complete: ["Full pipeline", "Finish every chapter", "target"],
  };
  LL.BADGES = BADGES;

  // ------------------------------------------------------------ rewards
  const toasts = h("div", { class: "toasts", "aria-live": "polite" });
  document.body.append(toasts);
  function toast(html) {
    const t = h("div", { class: "toast", html });
    toasts.append(t);
    setTimeout(() => t.remove(), 2700);
  }
  function gain(n, why) {
    const before = level().n;
    S.xp += n; save(); touchDay();
    toast(`<b>+${n} XP</b> ${why || ""}`);
    const after = level();
    if (after.n > before) setTimeout(() => modal({ icon: "bolt", title: `Level ${after.n}: ${after.name}`, text: `You reached ${after.base} XP. ${after.next ? `${after.next - S.xp} XP to ${after.nextName}.` : "That is the top level."}` }), 400);
    renderTop();
  }
  // Award XP once per key (a step, a quiz question, a mini-game).
  function once(key, n, why) {
    if (S.once[key]) return false;
    S.once[key] = 1; gain(n, why);
    return true;
  }
  function award(id, { silent = false } = {}) {
    if (S.badges[id] || !BADGES[id]) return;
    S.badges[id] = today(); save();
    const [name, desc, ic] = BADGES[id];
    if (silent) toast(`<b>Badge</b> ${name}`);
    else setTimeout(() => modal({ icon: ic, title: `Badge: ${name}`, text: desc + "." }), 250);
    renderTop();
  }
  LL.reward = { gain, once, award, toast };

  // One dialog at a time: later ones wait in a queue.
  const modalQueue = [];
  let modalOpen = false;
  function modal(opts) {
    if (modalOpen) { modalQueue.push(opts); return; }
    modalOpen = true;
    showModal(opts);
  }
  function showModal({ icon: ic = "star", title, text, actions }) {
    const close = () => { back.remove(); modalOpen = false; if (modalQueue.length) setTimeout(() => modal(modalQueue.shift()), 150); };
    const acts = h("div", { class: "actions" });
    (actions || [{ label: "Continue", primary: true }]).forEach(a => {
      acts.append(h("button", { class: "btn" + (a.primary ? " primary" : ""), type: "button", onclick: () => { close(); a.onclick && a.onclick(); } }, a.label));
    });
    const back = h("div", { class: "modal-back", onclick: e => { if (e.target === back) close(); } },
      h("div", { class: "modal", role: "dialog", "aria-modal": "true" },
        h("div", { class: "medal-big" }, icon(ic)), h("h2", null, title), h("p", { html: text }), acts));
    document.body.append(back);
    acts.querySelector("button")?.focus();
  }
  LL.modal = modal;

  // ------------------------------------------------------------ progress helpers
  const stepKey = (c, i) => `c${c.id}:s${i}`;
  const stepsDone = c => c.sections.filter((_, i) => S.steps[stepKey(c, i)]).length;
  const quizState = c => (S.quiz[c.id] ||= { first: {}, best: 0 });
  const quizAnswered = c => Object.keys(quizState(c).first).length;
  const chapterFrac = c => (stepsDone(c) + quizAnswered(c)) / (c.sections.length + c.quiz.length);
  const isDone = c => !!S.done[c.id];
  LL.progress = { chapterFrac, isDone };

  function maybeComplete(c) {
    if (isDone(c) || stepsDone(c) < c.sections.length || quizAnswered(c) < c.quiz.length) return;
    S.done[c.id] = today(); save();
    gain(50, `chapter ${c.id} complete`);
    award("c" + c.id, { silent: true });   // the completion dialog names the badge
    if (LL.chapters.every(isDone)) award("complete");
    const nxt = LL.chapters.find(x => x.id === c.id + 1);
    setTimeout(() => modal({
      icon: BADGES["c" + c.id]?.[2] || "trophy", title: `Chapter ${c.id} complete`,
      text: `${c.title}. You earned the <b>${BADGES["c" + c.id]?.[0] || "chapter"}</b> badge and 50 bonus XP.`,
      actions: nxt ? [{ label: "Back to map", onclick: () => go("#/") }, { label: `Chapter ${nxt.id}: ${nxt.short}`, primary: true, onclick: () => go(`#/c/${nxt.id}`) }]
        : [{ label: "Open viva mode", primary: true, onclick: () => go("#/viva") }],
    }), 900);
  }

  // ------------------------------------------------------------ top bar
  const top = document.querySelector(".top-in .stats");
  function renderTop() {
    if (!top) return;
    const L = level();
    top.innerHTML = "";
    top.append(
      h("span", { class: "chip", title: "Days in a row with study activity" }, icon("flame"), `${streak()} day${streak() === 1 ? "" : "s"}`),
      h("span", { class: "chip blue", title: `Level ${L.n}` }, icon("bolt"), `Lv ${L.n}`, h("span", { class: "lvl-name" }, ` · ${L.name}`)),
      h("span", { class: "xpbar", title: `${S.xp} XP${L.next ? ` · ${L.next - S.xp} to level ${L.n + 1}` : ""}` }, h("span", { style: { width: `${Math.round(L.frac * 100)}%` } })),
      h("span", { class: "chip" }, `${S.xp} XP`),
    );
    document.querySelectorAll(".nav a").forEach(a => a.classList.toggle("on", location.hash.startsWith(a.getAttribute("href")) && (a.getAttribute("href") !== "#/" || location.hash === "#/" || location.hash === "")));
  }
  LL.renderTop = renderTop;

  // ------------------------------------------------------------ home
  function ring(frac, size = 76) {
    const r = size / 2 - 6, c = 2 * Math.PI * r;
    const el = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    el.setAttribute("viewBox", `0 0 ${size} ${size}`); el.setAttribute("class", "ring");
    el.innerHTML = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#eff4ff" stroke-width="8"/>
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#2563eb" stroke-width="8" stroke-linecap="round"
        stroke-dasharray="${c * frac} ${c}" transform="rotate(-90 ${size / 2} ${size / 2})"/>
      <text x="50%" y="54%" text-anchor="middle" font-size="18" font-weight="650" fill="#0a0f1f">${level().n}</text>`;
    return el;
  }
  function nextChapter() {
    return LL.chapters.find(c => !isDone(c) && chapterFrac(c) > 0) || LL.chapters.find(c => !isDone(c)) || LL.chapters[0];
  }
  function home(root) {
    const L = level(), nx = nextChapter();
    const doneN = LL.chapters.filter(isDone).length;
    const totalSteps = LL.chapters.reduce((a, c) => a + c.sections.length, 0);
    const doneSteps = LL.chapters.reduce((a, c) => a + stepsDone(c), 0);
    const firstTries = Object.values(S.quiz).flatMap(q => Object.values(q.first));
    const acc = firstTries.length ? Math.round(100 * firstTries.filter(Boolean).length / firstTries.length) + "%" : "–";
    root.append(h("div", { class: "home-head" },
      h("div", { class: "hero" },
        h("span", { class: "eyebrow" }, "AIN4312 · Lahja Live · لهجة لايف"),
        h("h1", null, "Learn how your captioning system really works"),
        h("p", null, "Twelve short levels take you from a muted phone to the statistics behind every verdict. Each one is built from the project's own code, documents and runs: real spectrograms, real caption passes, real error counts. Play with the visuals, then check yourself with a quiz."),
        h("div", { class: "actions" },
          h("a", { class: "btn primary", href: `#/c/${nx.id}` }, chapterFrac(nx) > 0 ? `Continue chapter ${nx.id}` : `Start chapter ${nx.id}`, icon("arrow")),
          h("a", { class: "btn", href: "#/viva" }, icon("cards"), "Viva mode"),
          h("a", { class: "btn", href: "#/cheat" }, icon("print"), "Cheat sheet"))),
      h("div", { class: "card level-card" },
        h("div", { class: "level-row" }, ring(L.frac),
          h("div", null, h("div", { class: "muted small" }, `Level ${L.n}`), h("div", { class: "level-name" }, L.name),
            h("div", { class: "muted small" }, L.next ? `${L.next - S.xp} XP to ${L.nextName}` : "Top level reached"))),
        h("div", { class: "kv" },
          h("div", null, h("b", null, S.xp), h("span", null, "XP")),
          h("div", null, h("b", null, `${doneN}/${LL.chapters.length}`), h("span", null, "chapters")),
          h("div", null, h("b", null, acc), h("span", null, "first-try quiz"))),
        h("div", { class: "progress", title: `${doneSteps} of ${totalSteps} steps` }, h("span", { style: { width: `${(100 * doneSteps / totalSteps).toFixed(1)}%` } })),
        h("div", { class: "muted small" }, `${doneSteps} of ${totalSteps} lesson steps done`))));

    // map: a winding path of chapter nodes, joined by a line that is blue up to the last finished chapter
    const map = h("div", { class: "map" });
    const nodes = h("div", { class: "map-nodes" });
    const OFFSETS = [0, 64, 120, 148, 120, 64];
    LL.chapters.forEach((c, idx) => {
      const f = chapterFrac(c), done = isDone(c);
      const dot = h("span", { class: "dot" }, done ? icon("check") : String(c.id));
      if (done) dot.firstChild.setAttribute("style", "position:static;width:22px;height:22px");
      if (!done && f > 0) {
        const r = 29, C = 2 * Math.PI * r;
        const arc = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        arc.setAttribute("viewBox", "0 0 64 64");
        arc.innerHTML = `<circle cx="32" cy="32" r="${r}" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round" stroke-dasharray="${C * f} ${C}" transform="rotate(-90 32 32)"/>`;
        dot.append(arc);
      }
      nodes.append(h("a", { class: `node ${done ? "done" : ""} ${c === nx ? "next" : ""} ${!done && f > 0 ? "active" : ""}`, href: `#/c/${c.id}`, style: { "--off": `${OFFSETS[idx % OFFSETS.length]}px` } },
        dot, h("div", null, h("h3", null, c.title), h("p", null, c.summary),
          h("span", { class: "tag" }, done ? "Complete" : f > 0 ? `${Math.round(f * 100)}% done` : c === nx ? "Up next" : `${c.minutes} min`))));
    });
    map.append(nodes);
    const drawPath = () => {
      if (!map.isConnected) return;
      map.querySelector("svg.path")?.remove();
      const box = map.getBoundingClientRect();
      const pts = [...nodes.querySelectorAll(".dot")].map(d => { const r = d.getBoundingClientRect(); return [r.left + r.width / 2 - box.left, r.top + r.height / 2 - box.top]; });
      if (pts.length < 2) return;
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("class", "path");
      svg.setAttribute("viewBox", `0 0 ${box.width} ${box.height}`);
      const lastDone = LL.chapters.reduce((k, c, i) => (isDone(c) ? i : k), -1);
      for (let i = 0; i + 1 < pts.length; i++) {
        const [x1, y1] = pts[i], [x2, y2] = pts[i + 1], my = (y1 + y2) / 2;
        const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
        p.setAttribute("d", `M${x1} ${y1} C${x1} ${my}, ${x2} ${my}, ${x2} ${y2}`);
        p.setAttribute("fill", "none");
        p.setAttribute("stroke", i < lastDone ? "#2563eb" : "#d0d5dd");
        p.setAttribute("stroke-width", "3");
        if (i >= lastDone) p.setAttribute("stroke-dasharray", "2 7");
        p.setAttribute("stroke-linecap", "round");
        svg.append(p);
      }
      map.prepend(svg);
    };
    requestAnimationFrame(drawPath);
    window.addEventListener("resize", drawPath);
    const rail = h("div", { class: "rail" });
    const badges = h("div", { class: "badges" });
    Object.entries(BADGES).forEach(([id, [name, desc, ic]]) => {
      badges.append(h("div", { class: "badge" + (S.badges[id] ? " got" : ""), title: desc }, h("span", { class: "medal" }, icon(ic)), name));
    });
    const days = h("div", { class: "streak-days" });
    for (let k = 6; k >= 0; k--) {
      const d = new Date(); d.setDate(d.getDate() - k);
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
      days.append(h("span", { class: S.days.includes(key) ? "on" : "" }, "SMTWTFS"[d.getDay()]));
    }
    rail.append(
      h("div", { class: "card" }, h("div", { class: "section-title" }, "Streak", h("span", null, `${streak()} day${streak() === 1 ? "" : "s"}`)), h("div", { class: "muted small" }, "Any lesson step, quiz answer or flashcard counts for the day."), days),
      h("div", { class: "card" }, h("div", { class: "section-title" }, "Badges", h("span", null, `${Object.keys(S.badges).length} of ${Object.keys(BADGES).length}`)), badges),
      h("div", { class: "card wash" }, h("div", { class: "section-title" }, "How the app is built"),
        h("p", { class: "small muted" }, `Every number comes from the project's files (results/runs, results/tables, docs). Data snapshot: ${D ? D.built : "missing"}. Rebuild it with the scripts in learn/tools/.`),
        h("button", { class: "btn small ghost", type: "button", onclick: () => { if (confirm("Reset all XP, badges and progress?")) LL.resetProgress(); } }, "Reset progress")));
    root.append(h("div", { class: "home-grid" }, h("div", null, h("div", { class: "section-title" }, "Your path", h("span", null, "Recommended order, open in any order")), map), rail));
  }

  // ------------------------------------------------------------ chapter
  function chapterPage(root, c, focus) {
    const steps = c.sections;
    let open = Math.max(1, stepsDone(c) + 1);
    if (S.done[c.id]) open = steps.length;
    const outlineList = h("ol");
    const prog = h("span");
    const main = h("div");
    const outline = h("aside", { class: "outline" },
      h("a", { class: "back", href: "#/" }, "← All chapters"),
      h("div", null, h("div", { class: "muted small", style: { marginBottom: "6px" } }, "Chapter progress"), h("div", { class: "progress" }, prog)),
      outlineList,
      h("button", { class: "btn small ghost", type: "button", onclick: () => { open = steps.length; draw(); } }, "Show all steps"));

    function refreshOutline() {
      outlineList.innerHTML = "";
      steps.forEach((sec, i) => {
        const li = h("li", { class: (S.steps[stepKey(c, i)] ? "done " : "") + (i === Math.min(open - 1, steps.length - 1) ? "cur " : "") + (i >= open ? "locked" : "") },
          h("a", { href: `#/c/${c.id}/${i}`, onclick: e => { e.preventDefault(); if (i >= open) { open = i + 1; draw(); } document.getElementById(`step-${i}`)?.scrollIntoView({ behavior: "smooth" }); } },
            h("span", { class: "n" }, S.steps[stepKey(c, i)] ? "✓" : String(i + 1)), sec.title));
        outlineList.append(li);
      });
      const qa = quizAnswered(c);
      outlineList.append(h("li", { class: qa === c.quiz.length ? "done" : "" },
        h("a", { href: "#", onclick: e => { e.preventDefault(); open = steps.length; draw(); document.getElementById("quiz")?.scrollIntoView({ behavior: "smooth" }); } },
          h("span", { class: "n" }, "?"), `Quiz (${qa}/${c.quiz.length})`)));
      prog.style.width = `${Math.round(chapterFrac(c) * 100)}%`;
    }

    function draw() {
      main.innerHTML = "";
      main.append(h("header", { class: "ch-head" },
        h("span", { class: "eyebrow" }, `Chapter ${c.id} of ${LL.chapters.length}`),
        h("h1", null, c.title), h("p", null, c.intro || c.summary),
        h("div", { class: "ch-meta" }, h("span", { class: "chip" }, `${c.minutes} min`), h("span", { class: "chip" }, `${steps.length} steps · ${c.quiz.length} questions`),
          isDone(c) ? h("span", { class: "chip blue" }, icon("check"), "Complete") : null)));
      steps.slice(0, open).forEach((sec, i) => main.append(stepCard(c, sec, i)));
      if (open >= steps.length) main.append(quizCard(c));
      refreshOutline();
    }

    function stepCard(c, sec, i) {
      const k = stepKey(c, i);
      const card = h("section", { class: "step", id: `step-${i}` });
      card.append(h("div", { class: "step-head" }, h("span", { class: "k" }, `Step ${i + 1}`), h("h2", null, sec.title)));
      if (sec.body) card.append(h("div", { class: "prose", html: sec.body }));
      if (sec.viz) {
        const v = h("div", { class: "viz" });
        card.append(v);
        try { sec.viz(v, { D, u: LL.u, reward: LL.reward, chapter: c }); }
        catch (e) { console.error(e); v.append(h("div", { class: "note amber" }, `This visual failed to load (${e.message}).`)); }
      }
      if (sec.after) card.append(h("div", { class: "prose", style: { marginTop: "14px" }, html: sec.after }));
      const refs = h("div", { class: "refs" }, sec.code && sec.code.length ? "See " : "", ...(sec.code || []).map(p => h("code", null, p)));
      const foot = h("div", { class: "step-foot" }, refs);
      if (S.steps[k]) {
        foot.append(h("span", { class: "done-mark" }, icon("check"), "Done"));
        if (i === open - 1 && open < steps.length) foot.append(h("button", { class: "btn primary", type: "button", onclick: () => { open++; draw(); setTimeout(() => document.getElementById(`step-${i + 1}`)?.scrollIntoView({ behavior: "smooth" }), 30); } }, "Next step", icon("arrow")));
      } else {
        foot.append(h("button", { class: "btn primary", type: "button", onclick: () => {
          S.steps[k] = 1; save(); once(k, 10, "step done");
          open = Math.max(open, i + 2); draw();
          maybeComplete(c);
          setTimeout(() => document.getElementById(i + 1 < steps.length ? `step-${i + 1}` : "quiz")?.scrollIntoView({ behavior: "smooth" }), 30);
        } }, i + 1 < steps.length ? "Got it, continue" : "Got it, take the quiz", icon("arrow")));
      }
      card.append(foot);
      return card;
    }

    function quizCard(c) {
      const qs = quizState(c);
      let qi = Math.min(Object.keys(qs.first).length, c.quiz.length - 1);
      if (Object.keys(qs.first).length >= c.quiz.length) qi = -1;
      const card = h("section", { class: "quiz", id: "quiz" });
      const body = h("div");
      const dots = h("div", { class: "qdots" });
      card.append(h("div", { class: "quiz-head" }, h("h2", null, "Check yourself"), dots), body);
      const paintDots = cur => { dots.innerHTML = ""; c.quiz.forEach((_, i) => dots.append(h("i", { class: i in qs.first ? (qs.first[i] ? "ok" : "no") : i === cur ? "cur" : "" }))); };
      function show(i) {
        body.innerHTML = "";
        paintDots(i);
        if (i < 0) return results();
        const q = c.quiz[i];
        let tried = false;
        const why = h("div", { class: "why hidden" });
        const next = h("button", { class: "btn primary hidden", type: "button" }, i + 1 < c.quiz.length ? "Next question" : "See result", icon("arrow"));
        next.onclick = () => show(i + 1 < c.quiz.length ? i + 1 : -1);
        const opts = h("div", { class: "opts" });
        q.options.forEach((o, j) => {
          const b = h("button", { class: "opt", type: "button" }, h("span", { class: "key" }, "ABCDEF"[j]), h("span", { html: o }));
          b.onclick = () => {
            const right = j === q.answer;
            if (!tried) {
              tried = true;
              if (!(i in qs.first)) { qs.first[i] = right; save(); if (right) once(`q:${c.id}:${i}`, 20, "correct first try"); else touchDay(); refreshOutline(); }
            }
            b.classList.add(right ? "right" : "wrong");
            if (right) {
              opts.querySelectorAll("button").forEach(x => { x.disabled = true; });
              why.innerHTML = `<b>${tried && qs.first[i] ? "Correct." : "Right."}</b> ${q.why}`;
              why.classList.remove("hidden"); next.classList.remove("hidden");
              paintDots(i);
              maybeComplete(c);
            } else {
              b.disabled = true;
              why.innerHTML = `<b>Not quite.</b> ${q.hint || "Try another option."}`;
              why.classList.remove("hidden");
            }
          };
          opts.append(b);
        });
        body.append(h("div", { class: "muted small", style: { marginBottom: "6px" } }, `Question ${i + 1} of ${c.quiz.length}`), h("div", { class: "q", html: q.q }), opts, why,
          h("div", { class: "quiz-foot" }, h("span", { class: "muted small" }, "First-try correct answers earn 20 XP."), next));
      }
      function results() {
        const n = Object.values(qs.first).filter(Boolean).length;
        qs.best = Math.max(qs.best || 0, n); save();
        if (n === c.quiz.length) award("perfect");
        const nxt = LL.chapters.find(x => x.id === c.id + 1);
        body.append(h("div", { class: "result" },
          h("div", { class: "big-num" }, `${n} / ${c.quiz.length}`),
          h("p", { class: "muted" }, n === c.quiz.length ? "Every answer right on the first try." : "First-try score. Re-read the steps behind the misses, then try again for practice (XP is only awarded once)."),
          h("div", { class: "actions", style: { display: "flex", gap: "10px", justifyContent: "center", marginTop: "14px", flexWrap: "wrap" } },
            h("button", { class: "btn", type: "button", onclick: () => show(0) }, "Practise again"),
            nxt ? h("a", { class: "btn primary", href: `#/c/${nxt.id}` }, `Chapter ${nxt.id}: ${nxt.short}`, icon("arrow")) : h("a", { class: "btn primary", href: "#/viva" }, "Viva mode", icon("arrow")))));
      }
      show(qi);
      return card;
    }

    root.append(h("div", { class: "chapter" }, outline, main));
    draw();
    if (focus != null) setTimeout(() => document.getElementById(`step-${focus}`)?.scrollIntoView(), 60);
  }

  // ------------------------------------------------------------ router
  const view = document.getElementById("view");
  function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }
  LL.go = go;
  function route() {
    const hash = location.hash || "#/";
    view.innerHTML = "";
    window.scrollTo(0, 0);
    if (!D) {
      view.append(h("div", { class: "note amber" }, "learn/data/bundle.js is missing. Run the scripts in learn/tools/ (see the PR description)."));
    }
    const m = hash.match(/^#\/c\/(\d+)(?:\/(\d+))?/);
    if (m) {
      const c = LL.chapters.find(x => x.id === +m[1]);
      if (c) { chapterPage(view, c, m[2] != null ? +m[2] : null); document.title = `${c.title} · Lahja Live Learn`; }
    } else if (hash.startsWith("#/viva")) { LL.viva(view); document.title = "Viva mode · Lahja Live Learn"; }
    else if (hash.startsWith("#/cheat")) { LL.cheat(view); document.title = "Cheat sheet · Lahja Live Learn"; }
    else { home(view); document.title = "Lahja Live Learn"; }
    renderTop();
  }
  window.addEventListener("hashchange", route);
  LL.start = () => { touchDay(); route(); };
})();
