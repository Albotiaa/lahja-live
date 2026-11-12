// Shared helpers: DOM/SVG builders and faithful JavaScript ports of the
// project's algorithms, so every interactive demo runs the same rules as the
// Python code it explains. Each port names its source file.
(() => {
  "use strict";
  const LL = (window.LL = window.LL || {});

  // ---------------------------------------------------------------- DOM
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs) for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "html") el.innerHTML = v;
      else if (k === "text") el.textContent = v;
      else if (k === "style" && typeof v === "object") for (const [sk, sv] of Object.entries(v)) { if (sk.startsWith("--")) el.style.setProperty(sk, sv); else el.style[sk] = sv; }
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
    return el;
  }
  const NS = "http://www.w3.org/2000/svg";
  function s(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag);
    if (attrs) for (const [k, v] of Object.entries(attrs)) {
      if (v == null) continue;
      if (k === "text") el.textContent = v;
      else el.setAttribute(k, v);
    }
    if (parent) parent.append(el);
    return el;
  }
  function svgBox(w, hgt, cls) {
    const wrap = h("div", { class: "svgwrap " + (cls || "") });
    const svg = s("svg", { viewBox: `0 0 ${w} ${hgt}`, role: "img" }, wrap);
    return { wrap, svg };
  }
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const fmt = (x, d = 1) => (x == null || Number.isNaN(x) ? "–" : Number(x).toFixed(d));
  const pct = (x, d = 1) => (x == null || Number.isNaN(x) ? "–" : (100 * x).toFixed(d) + "%");
  const ar = t => `<span class="ar" dir="rtl" lang="ar">${t}</span>`;
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function slider({ label, min, max, step, value, fmtv, oninput }) {
    const b = h("b");
    const inp = h("input", { type: "range", min, max, step, value });
    const set = () => { b.textContent = fmtv ? fmtv(+inp.value) : inp.value; };
    inp.addEventListener("input", () => { set(); oninput(+inp.value); });
    set();
    const el = h("label", { class: "ctl" }, h("span", null, label + " ", b), inp);
    el.input = inp;
    el.setValue = v => { inp.value = v; set(); };
    return el;
  }
  function seg(options, value, onchange) {
    const el = h("div", { class: "seg", role: "radiogroup" });
    const btns = options.map(([v, label]) => {
      const b = h("button", { type: "button", class: v === value ? "on" : "", "aria-pressed": String(v === value) }, label);
      b.onclick = () => { btns.forEach(x => { x.classList.remove("on"); x.setAttribute("aria-pressed", "false"); }); b.classList.add("on"); b.setAttribute("aria-pressed", "true"); onchange(v); };
      el.append(b);
      return b;
    });
    return el;
  }
  // Step-through controller: prev / play / next / reset over n states.
  function stepper(n, render, { interval = 1100, label } = {}) {
    let i = 0, timer = null;
    const pos = h("span", { class: "pos" });
    const play = h("button", { class: "btn small", type: "button" }, "Play");
    const go = k => { i = clamp(k, 0, n - 1); render(i); pos.textContent = (label ? label(i) : `Step ${i + 1} of ${n}`); prev.disabled = i === 0; next.disabled = i === n - 1; };
    const stop = () => { clearInterval(timer); timer = null; play.textContent = "Play"; };
    const prev = h("button", { class: "btn small", type: "button", onclick: () => { stop(); go(i - 1); } }, "Back");
    const next = h("button", { class: "btn small primary", type: "button", onclick: () => { stop(); go(i + 1); } }, "Next step");
    const reset = h("button", { class: "btn small ghost", type: "button", onclick: () => { stop(); go(0); } }, "Reset");
    play.onclick = () => {
      if (timer) return stop();
      if (i === n - 1) go(0);
      play.textContent = "Pause";
      timer = setInterval(() => { if (i >= n - 1) stop(); else go(i + 1); }, interval);
    };
    const el = h("div", { class: "stepper" }, prev, next, play, reset, pos);
    el.go = go; el.stop = stop; el.get = () => i;
    setTimeout(() => go(0));
    return el;
  }
  function rng(seed) {      // mulberry32: small, fast, seeded
    let a = seed >>> 0;
    return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const quantile = (sorted, q) => sorted[clamp(Math.floor(q * sorted.length), 0, sorted.length - 1)];
  const median = xs => { const a = [...xs].sort((x, y) => x - y); const m = a.length >> 1; return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };

  // ------------------------------------------------- lahja/delivery/normalise.py
  const DIACRITICS = /[ؐ-ًؚ-ٰٟۖ-ۭ]/g;
  const BIDI = /[‎‏‪-‮⁦-⁩]/g;
  const ALEF = { "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا" };
  const SCORING_ONLY = { "ى": "ي", "ة": "ه" };
  const DIGITS = "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹";
  const PUNCT = /[\p{P}\p{S}]/gu;
  const mapChars = (t, m) => t.replace(/./gsu, c => m[c] ?? c);
  // Every step of for_scoring, in order, so the app can show them one by one.
  function scoringSteps(text) {
    const steps = [];
    let t = text;
    const add = (name, v) => { steps.push({ name, before: t, after: v }); t = v; };
    add("Unicode NFKC", t.normalize("NFKC"));
    add("Remove bidi control characters", t.replace(BIDI, ""));
    add("Remove diacritics (harakat, tanween, shadda, sukun, dagger alef)", t.replace(DIACRITICS, ""));
    add("Remove tatweel ـ", t.replaceAll("ـ", ""));
    add("Unify alef forms أ إ آ ٱ → ا", mapChars(t, ALEF));
    add("Scoring only: ى → ي and ة → ه", mapChars(t, SCORING_ONLY));
    add("Eastern Arabic digits → 0–9", t.replace(/[٠-٩۰-۹]/g, c => String(DIGITS.indexOf(c) % 10)));
    add("Punctuation and symbols → space, lower-case", t.replace(PUNCT, " ").toLowerCase());
    add("Collapse spaces", t.replace(/\s+/g, " ").trim());
    return steps;
  }
  const forScoring = text => scoringSteps(text).at(-1).after;
  const forDisplay = text => mapChars(text.replace(DIACRITICS, "").replaceAll("ـ", ""), ALEF).replace(/\s+/g, " ").trim();
  const isLatin = w => /[A-Za-z]/.test(w);
  function isolateLatinRuns(words) {      // FSI ... PDI around each run of Latin words
    const FSI = "⁨", PDI = "⁩";
    const out = []; let run = [];
    for (const w of words) {
      if (isLatin(w)) { run.push(w); continue; }
      if (run.length) { out.push(FSI + run.join(" ") + PDI); run = []; }
      out.push(w);
    }
    if (run.length) out.push(FSI + run.join(" ") + PDI);
    return out.join(" ");
  }

  // -------------------------------------------- Levenshtein with alignment ops
  // Same distance as rapidfuzz.distance.Levenshtein (unit costs).
  function levenshtein(a, b) {
    const n = a.length, m = b.length;
    const D = Array.from({ length: n + 1 }, (_, i) => { const r = new Int32Array(m + 1); r[0] = i; return r; });
    for (let j = 0; j <= m; j++) D[0][j] = j;
    for (let i = 1; i <= n; i++) for (let j = 1; j <= m; j++) {
      D[i][j] = Math.min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    const ops = []; let i = n, j = m;
    while (i > 0 || j > 0) {
      if (i > 0 && j > 0 && D[i][j] === D[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)) {
        ops.push({ op: a[i - 1] === b[j - 1] ? "eq" : "sub", a: a[i - 1], b: b[j - 1], i: i - 1, j: j - 1 }); i--; j--;
      } else if (i > 0 && D[i][j] === D[i - 1][j] + 1) { ops.push({ op: "del", a: a[i - 1], i: i - 1 }); i--; }
      else { ops.push({ op: "ins", b: b[j - 1], j: j - 1 }); j--; }
    }
    ops.reverse();
    return { dist: D[n][m], ops, D };
  }

  // ---------------------------------- difflib.SequenceMatcher.get_matching_blocks
  // (autojunk=False, no junk), used by eval/metrics.replay_timeline and by
  // StreamSession._stable.
  function matchingBlocks(a, b) {
    const b2j = new Map();
    b.forEach((x, j) => { if (!b2j.has(x)) b2j.set(x, []); b2j.get(x).push(j); });
    const longest = (alo, ahi, blo, bhi) => {
      let bi = alo, bj = blo, bs = 0, j2len = new Map();
      for (let i = alo; i < ahi; i++) {
        const nj = new Map();
        for (const j of b2j.get(a[i]) || []) {
          if (j < blo) continue;
          if (j >= bhi) break;
          const k = (j2len.get(j - 1) || 0) + 1;
          nj.set(j, k);
          if (k > bs) { bi = i - k + 1; bj = j - k + 1; bs = k; }
        }
        j2len = nj;
      }
      return [bi, bj, bs];
    };
    const queue = [[0, a.length, 0, b.length]], blocks = [];
    while (queue.length) {
      const [alo, ahi, blo, bhi] = queue.pop();
      const [i, j, k] = longest(alo, ahi, blo, bhi);
      if (k) {
        blocks.push([i, j, k]);
        if (alo < i && blo < j) queue.push([alo, i, blo, j]);
        if (i + k < ahi && j + k < bhi) queue.push([i + k, ahi, j + k, bhi]);
      }
    }
    blocks.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
    const merged = [];
    for (const blk of blocks) {
      const last = merged.at(-1);
      if (last && last[0] + last[2] === blk[0] && last[1] + last[2] === blk[1]) last[2] += blk[2];
      else merged.push([...blk]);
    }
    return merged;
  }

  // eval/metrics.replay_timeline: appeared / retracted per update.
  function replayTimeline(updates) {
    let tail = [], appeared = 0, retracted = 0;
    const per = [];
    for (const u of updates) {
      const neu = [...u.commit, ...u.drafts];
      const blocks = matchingBlocks(tail.map(forScoring), neu.map(forScoring));
      const matched = blocks.reduce((s, b) => s + b[2], 0);
      const keptNew = new Set(), keptOld = new Set();
      blocks.forEach(([i, j, k]) => { for (let x = 0; x < k; x++) { keptOld.add(i + x); keptNew.add(j + x); } });
      per.push({ appeared: neu.length - matched, retracted: tail.length - matched, gone: tail.filter((_, i) => !keptOld.has(i)), fresh: neu.filter((_, j) => !keptNew.has(j)) });
      appeared += neu.length - matched; retracted += tail.length - matched;
      tail = neu.slice(u.commit.length);
    }
    return { appeared, retracted, per, share: appeared ? retracted / appeared : 0 };
  }

  // --------------------------------------------- lahja/engine/policy.py (LocalAgreement)
  class LocalAgreement {
    constructor(n = 2) { this.n = n; this.committed = []; this.history = []; this.fresh = true; }
    get lastEnd() { return this.committed.length ? this.committed.at(-1).end : 0; }
    uncommitted(hyp, trace) {
      if (!this.committed.length || this.fresh) { trace && trace.push("Fresh buffer (start or just after a flush): nothing can be a re-decoding."); return [...hyp]; }
      const boundary = this.lastEnd;
      const neu = hyp.filter(w => (w.start + w.end) / 2 > boundary);
      if (trace) hyp.filter(w => !neu.includes(w)).forEach(w => trace.push(`“${w.text}” midpoint ${((w.start + w.end) / 2).toFixed(2)} s is before the committed boundary ${boundary.toFixed(2)} s, so it re-decodes committed audio.`));
      const tail = this.committed.slice(-5).map(w => forScoring(w.text));
      const near = neu.slice(0, 5).filter(w => w.start <= boundary + 0.3);
      const head = near.map(w => forScoring(w.text));
      for (let size = Math.min(tail.length, head.length); size > 0; size--) {
        if (tail.slice(-size).join("|") === head.slice(0, size).join("|")) {
          trace && trace.push(`Head ${head.slice(0, size).join(" ")} repeats the committed tail within 0.3 s of the boundary: removed as a duplicate.`);
          return neu.slice(size);
        }
      }
      return neu;
    }
    update(hyp, trace) {
      const neu = this.uncommitted(hyp, trace);
      let agreed = this.history.length < this.n - 1 ? 0 : neu.length;
      for (const prev of this.history) {
        let k = 0;
        while (k < Math.min(prev.length, agreed) && forScoring(prev[k].text) === forScoring(neu[k].text)) k++;
        agreed = k;
      }
      const newly = neu.slice(0, agreed), drafts = neu.slice(agreed);
      this.committed.push(...newly);
      if (newly.length) this.fresh = false;
      this.history = this.history.map(hh => hh.slice(agreed));
      this.history.push(drafts);
      if (this.history.length > this.n - 1) this.history.shift();
      return { newly, drafts, neu };
    }
    flush(hyp) {
      const pending = hyp ? this.uncommitted(hyp) : (this.history.length ? [...this.history.at(-1)] : []);
      this.committed.push(...pending); this.history = []; this.fresh = true;
      return pending;
    }
  }

  // ------------------------------------------------- lahja/delivery/cleaner.py
  // Block-list matching anywhere (phrase mode): keep-flags for keys[prefix:];
  // keys[:prefix] is context already on screen.
  function blocklistMask(keys, prefix, list) {
    const keep = keys.map(() => true);
    let i = 0;
    while (i < keys.length) {
      const hit = (list.find(p => p.every((x, k) => keys[i + k] === x)) || []).length;
      if (hit && i + hit > prefix) { for (let j = Math.max(i, prefix); j < i + hit; j++) keep[j] = false; i += hit; } else i++;
    }
    return keep.slice(prefix);
  }
  // Steps 1-2 of the cleaner (threshold and block-list) in both block-list
  // modes. Utterance mode (the default, and configs/final.yaml) drops a listed
  // phrase only as a whole utterance: committed words are held back while the
  // utterance so far could still be a listed phrase.
  class Cleaner {
    constructor({ minProb = 0, blocklist = [], mode = "utterance" } = {}) {
      this.minProb = minProb; this.mode = mode;
      this.list = blocklist.map(p => forScoring(p).split(" ").filter(Boolean)).filter(p => p.length).sort((a, b) => b.length - a.length);
      this.longest = Math.max(0, ...this.list.map(p => p.length));
      this.tail = []; this.utt = []; this.held = []; this.dropped = { low_prob: 0, blocklist: 0 };
    }
    filter(ws, count) { return ws.filter(w => { if (w.prob < this.minProb) { if (count) this.dropped.low_prob++; return false; } return true; }); }
    couldBePhantom(keys) { return keys.length > 0 && this.list.some(p => keys.length <= p.length && keys.every((k, i) => p[i] === k)); }
    update(commit, drafts, final = false) {
      let c = this.filter(commit, true), d = this.filter(drafts, false), held = false;
      if (this.mode === "utterance") {
        this.utt.push(...c.map(w => forScoring(w.text)));
        const hyp = [...this.utt, ...d.map(w => forScoring(w.text))];
        if (this.list.length && this.couldBePhantom(hyp)) {
          this.held.push(...c); held = true; c = []; d = [];
          if (final) { this.dropped.blocklist += this.held.length; this.held = []; }
        } else { c = [...this.held, ...c]; this.held = []; }
        if (final) { this.utt = []; this.held = []; }
      } else if (this.mode === "phrase" && this.list.length) {
        const ctx = this.longest > 1 ? this.tail.slice(-(this.longest - 1)) : [];
        const keep = blocklistMask([...ctx, ...[...c, ...d].map(w => forScoring(w.text))], ctx.length, this.list);
        const kc = keep.slice(0, c.length), kd = keep.slice(c.length);
        this.dropped.blocklist += kc.filter(k => !k).length;
        c = c.filter((_, i) => kc[i]); d = d.filter((_, i) => kd[i]);
      }
      this.tail = [...this.tail, ...commit.map(w => forScoring(w.text))].slice(-16);
      return { commit: c, drafts: d, held };
    }
  }

  // ------------------------------------------------- lahja/engine/loopguard.py
  function collapseLoops(words, maxRepeats = 3, maxN = 4) {
    const keys = words.map(forScoring), keep = words.map(() => true);
    let i = 0;
    while (i < words.length) {
      let cut = false;
      for (let n = 1; n <= maxN; n++) {
        const gram = keys.slice(i, i + n);
        if (gram.length < n || !gram.every(Boolean)) break;
        let reps = 1;
        while (keys.slice(i + reps * n, i + (reps + 1) * n).join("\u0001") === gram.join("\u0001")) reps++;
        if (reps > maxRepeats) {
          for (let j = i + maxRepeats * n; j < i + reps * n; j++) keep[j] = false;
          i += reps * n; cut = true; break;
        }
      }
      if (!cut) i++;
    }
    return keep;
  }

  // ------------------------------------------------- web/overlay/overlay.js fitLines
  function fitLines(words, maxChars = 42, maxLines = 2) {
    const out = []; let cur = [], len = 0;
    for (let i = words.length - 1; i >= 0; i--) {
      const w = words[i];
      const add = w.text.length + (cur.length ? 1 : 0);
      if (cur.length && len + add > maxChars) {
        out.unshift(cur);
        if (out.length === maxLines) return out;
        cur = []; len = 0;
      }
      len += cur.length ? w.text.length + 1 : w.text.length;
      cur.unshift(w);
    }
    if (cur.length) out.unshift(cur);
    return out.slice(-maxLines);
  }

  // ------------------------------------------------- mlx_whisper.timing.dtw
  function dtw(x) {        // x: rows (tokens) × cols (time); minimise cost
    const N = x.length, M = x[0].length;
    const cost = Array.from({ length: N + 1 }, () => new Float64Array(M + 1).fill(Infinity));
    const trace = Array.from({ length: N + 1 }, () => new Int8Array(M + 1).fill(-1));
    cost[0][0] = 0;
    for (let j = 1; j <= M; j++) for (let i = 1; i <= N; i++) {
      const c0 = cost[i - 1][j - 1], c1 = cost[i - 1][j], c2 = cost[i][j - 1];
      let c, t;
      if (c0 < c1 && c0 < c2) { c = c0; t = 0; } else if (c1 < c0 && c1 < c2) { c = c1; t = 1; } else { c = c2; t = 2; }
      cost[i][j] = x[i - 1][j - 1] + c; trace[i][j] = t;
    }
    let i = N, j = M; const path = [];
    for (let k = 0; k <= M; k++) trace[0][k] = 2;
    for (let k = 0; k <= N; k++) trace[k][0] = 1;
    while (i > 0 || j > 0) {
      path.push([i - 1, j - 1]);
      const t = trace[i][j];
      if (t === 0) { i--; j--; } else if (t === 1) i--; else j--;
    }
    path.reverse();
    return { path, cost };
  }

  // ----------------------------------- exact Poisson interval (eval/stats.poisson_ci)
  // chi2.ppf(p, 2k) / 2 equals the gamma(k, 1) quantile, found by bisection on
  // the regularised lower incomplete gamma function.
  function lgamma(z) {
    const g = 7, c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    if (z < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * z)) - lgamma(1 - z);
    z -= 1; let x = c[0];
    for (let i = 1; i < g + 2; i++) x += c[i] / (z + i);
    const t = z + g + 0.5;
    return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
  }
  function gammaP(a, x) {
    if (x <= 0) return 0;
    if (x < a + 1) { let sum = 1 / a, del = sum, ap = a; for (let n = 0; n < 500; n++) { ap++; del *= x / ap; sum += del; if (Math.abs(del) < Math.abs(sum) * 1e-14) break; } return sum * Math.exp(-x + a * Math.log(x) - lgamma(a)); }
    let b = x + 1 - a, c = 1 / 1e-300, d = 1 / b, hh = d;
    for (let i = 1; i < 500; i++) { const an = -i * (i - a); b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300; c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300; d = 1 / d; const del = d * c; hh *= del; if (Math.abs(del - 1) < 1e-14) break; }
    return 1 - Math.exp(-x + a * Math.log(x) - lgamma(a)) * hh;
  }
  function gammaQuantile(p, a) {
    let lo = 0, hi = Math.max(10, a * 4 + 20);
    for (let i = 0; i < 200; i++) { const mid = (lo + hi) / 2; if (gammaP(a, mid) < p) lo = mid; else hi = mid; }
    return (lo + hi) / 2;
  }
  function poissonCI(k, hours) {
    const lo = k === 0 ? 0 : gammaQuantile(0.025, k) / hours;
    const hi = gammaQuantile(0.975, k + 1) / hours;
    const up1 = gammaQuantile(0.95, k + 1) / hours;
    const lo1 = k === 0 ? 0 : gammaQuantile(0.05, k) / hours;
    return { rate: k / hours, lo, hi, up1, lo1 };
  }
  // eval/stats.verdict
  function verdict(lo, hi, target, lowerIsBetter = true) {
    if (lowerIsBetter) { if (hi <= target) return "met"; if (lo > target) return "not met"; }
    else { if (lo >= target) return "met"; if (hi < target) return "not met"; }
    return "inconclusive";
  }
  const verdictPill = v => `<span class="pill ${v === "met" ? "met" : v === "not met" ? "notmet" : "inc"}">${v}</span>`;

  // ---------------------------------------------------------- tiny charts
  // Vertical bar chart (SVG). bars: [{label, value, color, note}]
  function barChart(bars, { w = 640, hgt = 220, max, fmtv = v => v, unit = "", target } = {}) {
    const { wrap, svg } = svgBox(w, hgt);
    const pad = { l: 36, r: 10, t: 16, b: 38 };
    const M = max ?? Math.max(...bars.map(b => b.value)) * 1.15;
    const bw = (w - pad.l - pad.r) / bars.length;
    for (let g = 0; g <= 4; g++) {
      const y = pad.t + (hgt - pad.t - pad.b) * (1 - g / 4);
      s("line", { x1: pad.l, x2: w - pad.r, y1: y, y2: y, stroke: "#eaecf0" }, svg);
      s("text", { x: pad.l - 6, y: y + 4, "text-anchor": "end", "font-size": 10.5, fill: "#98a2b3", text: fmtv(M * g / 4) + unit }, svg);
    }
    bars.forEach((b, i) => {
      const bh = (hgt - pad.t - pad.b) * (b.value / M);
      const x = pad.l + i * bw + bw * 0.18, y = hgt - pad.b - bh;
      s("rect", { x, y, width: bw * 0.64, height: Math.max(0, bh), rx: 4, fill: b.color || "#2563eb" }, svg);
      s("text", { x: x + bw * 0.32, y: y - 5, "text-anchor": "middle", "font-size": 11, "font-weight": 600, fill: "#344054", text: b.note ?? fmtv(b.value) + unit }, svg);
      s("text", { x: x + bw * 0.32, y: hgt - pad.b + 15, "text-anchor": "middle", "font-size": 11, fill: "#667085", text: b.label }, svg);
    });
    if (target != null) {
      const y = pad.t + (hgt - pad.t - pad.b) * (1 - target / M);
      s("line", { x1: pad.l, x2: w - pad.r, y1: y, y2: y, stroke: "#dc2626", "stroke-dasharray": "4 4" }, svg);
      s("text", { x: w - pad.r, y: y - 5, "text-anchor": "end", "font-size": 10.5, fill: "#dc2626", text: "target " + fmtv(target) + unit }, svg);
    }
    return wrap;
  }
  function histogram(counts, { lo, hi, w = 640, hgt = 180, color = "#2563eb", xfmt = v => v, marks = [] } = {}) {
    const { wrap, svg } = svgBox(w, hgt);
    const pad = { l: 10, r: 10, t: 14, b: 26 };
    const M = Math.max(...counts, 1);
    const bw = (w - pad.l - pad.r) / counts.length;
    counts.forEach((c, i) => {
      const bh = (hgt - pad.t - pad.b) * c / M;
      s("rect", { x: pad.l + i * bw + 1, y: hgt - pad.b - bh, width: bw - 2, height: bh, rx: 2, fill: color }, svg);
    });
    for (let g = 0; g <= 4; g++) {
      const v = lo + (hi - lo) * g / 4, x = pad.l + (w - pad.l - pad.r) * g / 4;
      s("text", { x, y: hgt - 8, "text-anchor": g === 0 ? "start" : g === 4 ? "end" : "middle", "font-size": 10.5, fill: "#98a2b3", text: xfmt(v) }, svg);
    }
    marks.forEach(m => {
      const x = pad.l + (w - pad.l - pad.r) * (m.x - lo) / (hi - lo);
      s("line", { x1: x, x2: x, y1: pad.t - 4, y2: hgt - pad.b, stroke: m.color || "#0a0f1f", "stroke-dasharray": m.dash || "3 3" }, svg);
      s("text", { x: x + 4, y: pad.t + 6, "font-size": 10.5, fill: m.color || "#0a0f1f", text: m.label }, svg);
    });
    return wrap;
  }
  // Horizontal interval plot: rows [{label, est, lo, hi, color}]
  function intervalPlot(rows, { w = 640, rowH = 34, min = 0, max, target, fmtv = v => v, unit = "" } = {}) {
    const hgt = rows.length * rowH + 34;
    const { wrap, svg } = svgBox(w, hgt);
    const L = 170, R = w - 16;
    const X = v => L + (R - L) * (v - min) / (max - min);
    for (let g = 0; g <= 5; g++) {
      const v = min + (max - min) * g / 5;
      s("line", { x1: X(v), x2: X(v), y1: 6, y2: hgt - 24, stroke: "#eaecf0" }, svg);
      s("text", { x: X(v), y: hgt - 8, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: fmtv(v) + unit }, svg);
    }
    if (target != null) {
      s("line", { x1: X(target), x2: X(target), y1: 2, y2: hgt - 24, stroke: "#dc2626", "stroke-dasharray": "4 4" }, svg);
      s("text", { x: X(target) + 4, y: 12, "font-size": 10.5, fill: "#dc2626", text: "target " + fmtv(target) + unit }, svg);
    }
    rows.forEach((r, i) => {
      const y = 16 + i * rowH + rowH / 2;
      s("text", { x: 0, y: y + 4, "font-size": 12, fill: "#344054", text: r.label }, svg);
      s("line", { x1: X(r.lo), x2: X(r.hi), y1: y, y2: y, stroke: r.color || "#2563eb", "stroke-width": 4, "stroke-linecap": "round", opacity: .45 }, svg);
      s("circle", { cx: X(r.est), cy: y, r: 5, fill: r.color || "#2563eb" }, svg);
      if (r.note) s("text", { x: Math.min(X(r.hi) + 8, R - 4), y: y + 4, "font-size": 11, fill: "#667085", "text-anchor": X(r.hi) + 8 > R - 80 ? "end" : "start", text: r.note }, svg);
    });
    return wrap;
  }

  LL.u = { h, s, svgBox, clamp, fmt, pct, ar, esc, slider, seg, stepper, rng, quantile, median,
    scoringSteps, forScoring, forDisplay, isLatin, isolateLatinRuns, levenshtein, matchingBlocks,
    replayTimeline, LocalAgreement, Cleaner, blocklistMask, collapseLoops, fitLines, dtw, poissonCI, gammaQuantile, verdict, verdictPill,
    barChart, histogram, intervalPlot };
})();
