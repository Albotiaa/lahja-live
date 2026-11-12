// Chapter 10: statistics for the presentation (bootstrap, clusters, paired tests, blocks, Poisson, verdicts).
(() => {
  "use strict";
  const { h, s, svgBox, slider, seg, rng, quantile, pct, poissonCI, verdict, verdictPill, intervalPlot, histogram } = LL.u;

  // Group per-utterance counts into resampling units (eval/stats.groups).
  function units(PU, sys, byCluster) {
    const e = PU["e_" + sys];
    if (!byCluster || !PU.cluster) return PU.n.map((n, i) => [e[i], n]);
    const m = new Map();
    PU.cluster.forEach((c, i) => { const u = m.get(c) || [0, 0]; u[0] += e[i]; u[1] += PU.n[i]; m.set(c, u); });
    return [...m.values()];
  }
  function bootstrap(U, B, seed) {
    const R = rng(seed), k = U.length, out = new Float64Array(B);
    for (let b = 0; b < B; b++) { let e = 0, n = 0; for (let j = 0; j < k; j++) { const u = U[(R() * k) | 0]; e += u[0]; n += u[1]; } out[b] = e / n; }
    return Array.from(out).sort((a, b) => a - b);
  }
  const pooled = U => U.reduce((a, u) => a + u[0], 0) / U.reduce((a, u) => a + u[1], 0);
  function histCounts(xs, lo, hi, bins) { const c = new Array(bins).fill(0); xs.forEach(x => { c[Math.max(0, Math.min(bins - 1, Math.floor((x - lo) / (hi - lo) * bins)))]++; }); return c; }

  LL.chapter({
    id: 10, short: "Statistics", title: "Statistics for the presentation", minutes: 22,
    summary: "Bootstrap intervals, clusters, paired tests, block bootstrap for streams, exact Poisson for rare events, and the met / not met / inconclusive rule.",
    intro: "Every verdict in the results tables comes from an interval, not a single number. These visuals rebuild each method from the project's real per-utterance counts, so you can explain how an interval was made, and why a point estimate below 15% can still be “inconclusive”.",
    sections: [
      {
        title: "The bootstrap: resample to see the wobble",
        body: `<p>The dialect checkpoint's CER on Gulf (SADA) is 22.3% over 639 utterances. With a different 639 utterances it would differ. The <strong>bootstrap</strong> estimates by how much: draw 639 utterances <em>with replacement</em> from the 639 you have, compute the pooled CER, repeat thousands of times. The middle 95% of those values is the <strong>percentile interval</strong>. The project uses 10,000 resamples with a fixed seed (4312).</p>
        <p>Each square is one real utterance, shaded by its own CER. Press resample.</p>`,
        viz(el, { D, reward }) {
          const PU = D.results.offline.per_utt.gulf_sada22;
          const U = units(PU, "dialect", false), k = U.length;
          const row = D.results.offline.rows[0];
          const grid = h("div", { style: { display: "grid", gridTemplateColumns: "repeat(40, 1fr)", gap: "2px" } });
          const cells = U.map(([e, n]) => { const v = Math.min(1, e / Math.max(1, n)); const [r, g, b] = LL.ramp(0.15 + v * 0.75); const c = h("span", { style: { aspectRatio: "1", borderRadius: "2px", background: `rgb(${r},${g},${b})`, transition: "opacity .2s, outline-color .2s", outline: "2px solid transparent", outlineOffset: "-1px" } }); grid.append(c); return c; });
          const histBox = h("div");
          const stats = h("div", { class: "stat-row", style: { marginTop: "12px" } });
          let vals = [], R = rng(4312);
          const one = (show) => {
            const cnt = new Uint16Array(k); let e = 0, n = 0;
            for (let j = 0; j < k; j++) { const i = (R() * k) | 0; cnt[i]++; e += U[i][0]; n += U[i][1]; }
            vals.push(e / n);
            if (show) cells.forEach((c, i) => { c.style.opacity = cnt[i] ? 1 : 0.15; c.style.outlineColor = cnt[i] > 1 ? "#dc2626" : "transparent"; });
            return cnt;
          };
          const paint = last => {
            const sorted = [...vals].sort((a, b) => a - b);
            const lo = sorted.length > 40 ? quantile(sorted, 0.025) : null, hi = sorted.length > 40 ? quantile(sorted, 0.975) : null;
            histBox.innerHTML = "";
            histBox.append(histogram(histCounts(vals, 0.15, 0.32, 34), { lo: 0.15, hi: 0.32, w: 900, hgt: 170, xfmt: v => (v * 100).toFixed(0) + "%",
              marks: [{ x: row.dialect.cer, label: "estimate " + pct(row.dialect.cer), color: "#0a0f1f" }, ...(lo ? [{ x: lo, label: "2.5%", color: "#dc2626" }, { x: hi, label: "97.5%", color: "#dc2626" }] : [])] }));
            stats.innerHTML = "";
            const dup = last ? last.filter(x => x > 1).length : 0, miss = last ? last.filter(x => x === 0).length : 0;
            [["Resamples", vals.length.toLocaleString()], ["Last resample", last ? pct(vals.at(-1)) : "–"], ["Picked twice or more / never", last ? `${dup} / ${miss}` : "–"], ["Your 95% interval", lo ? `${pct(lo)} – ${pct(hi)}` : "need > 40"], ["Table (10,000)", `${pct(row.dialect.ci_utt[0])} – ${pct(row.dialect.ci_utt[1])}`]].forEach(([a, b]) => stats.append(h("div", { class: "stat" }, h("span", null, a), h("b", null, b))));
          };
          let timer = null;
          const many = n => { clearInterval(timer); let left = n; timer = setInterval(() => { let last; for (let i = 0; i < Math.min(25, left); i++) last = one(i === 0); left -= 25; paint(last); if (left <= 0) { clearInterval(timer); if (vals.length >= 1000) reward.once("boot1000", 15, "1,000 resamples"); } }, 30); };
          el.append(h("div", { class: "panel white" }, grid, h("div", { class: "legend" }, h("span", null, "Faded: not drawn this time"), h("span", null, h("i", { style: { background: "#fff", outline: "2px solid #dc2626" } }), "drawn twice or more"))),
            h("div", { class: "stepper" }, h("button", { class: "btn small primary", type: "button", onclick: () => paint(one(true)) }, "Resample once"), h("button", { class: "btn small", type: "button", onclick: () => many(200) }, "+200"), h("button", { class: "btn small", type: "button", onclick: () => many(2000) }, "+2,000"), h("button", { class: "btn small ghost", type: "button", onclick: () => { clearInterval(timer); vals = []; R = rng(4312); cells.forEach(c => { c.style.opacity = 1; c.style.outlineColor = "transparent"; }); paint(null); } }, "Reset")),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, histBox), stats,
            h("div", { class: "muted small", style: { marginTop: "6px" } }, "Your random generator differs from Python's, so your interval will be close to, not identical with, the table's."));
          paint(null);
        },
        code: ["eval/stats.py bootstrap_rate()", "results/tables/offline_baselines.md"],
      },
      {
        title: "Clusters: utterances that are not independent",
        body: `<p>The bootstrap assumes the resampled units are independent. Utterances cut from the same video share a speaker, a microphone and a topic, so they succeed or fail together. Treating them as independent makes the interval <strong>too narrow</strong>. The fix is to resample whole <strong>clusters</strong>: for Casablanca, all utterances from the same source video (the <code>seg_id</code> prefix); for FLEURS, all readings of the same sentence. SADA and Mixat have no speaker or episode ids, so their intervals are labelled as understating uncertainty.</p>`,
        viz(el, { D }) {
          const sets = [["gulf_casablanca_uae", "Gulf UAE"], ["egy_casablanca", "Egyptian"], ["msa_fleurs", "MSA"]];
          let set = "msa_fleurs";
          const box = h("div");
          const run = () => {
            const PU = D.results.offline.per_utt[set], row = D.results.offline.rows.find(r => r.set === set);
            const U1 = units(PU, "dialect", false), U2 = units(PU, "dialect", true);
            const b1 = bootstrap(U1, 2000, 4312), b2 = bootstrap(U2, 2000, 4312);
            const est = pooled(U1);
            const rows = [
              { label: `utterances (n = ${U1.length})`, est, lo: quantile(b1, 0.025), hi: quantile(b1, 0.975), color: "#93b4fb" },
              { label: `clusters (n = ${U2.length})`, est, lo: quantile(b2, 0.025), hi: quantile(b2, 0.975), color: "#2563eb" },
            ];
            rows.forEach(r => { r.note = `${pct(r.lo)} – ${pct(r.hi)} (width ${((r.hi - r.lo) * 100).toFixed(2)} pts)`; });
            const lo = Math.min(...rows.map(r => r.lo)) - 0.01, hi = Math.max(...rows.map(r => r.hi)) + 0.02;
            box.innerHTML = "";
            box.append(intervalPlot(rows, { min: lo, max: hi, fmtv: v => (v * 100).toFixed(1), unit: "%" }),
              h("div", { class: "muted small" }, `Your 2,000-resample run. Table (10,000): utterances ${pct(row.dialect.ci_utt[0])}–${pct(row.dialect.ci_utt[1])}, clusters ${pct(row.dialect.ci_cluster[0])}–${pct(row.dialect.ci_cluster[1])} over ${row.dialect.clusters} clusters.`));
          };
          el.append(seg(sets, set, v => { set = v; run(); }), h("div", { class: "panel white", style: { marginTop: "12px" } }, box),
            h("div", { class: "note grey" }, h("span", { html: "<b>How to say it.</b> “Where the data has groupings we resample groups, so the interval reflects that utterances from one video are related. Here clustering widens the intervals only a little, because most clusters hold one utterance; where no grouping exists we say the interval understates the uncertainty.” LIMITATIONS adds a caveat: clustering assumes the Casablanca segment-id prefix is the source recording; if it is not, the Egyptian offline difference may be less certain than reported." })));
          run();
        },
        code: ["eval/stats.py cluster_key(), groups()"],
      },
      {
        title: "Paired comparison: same utterances, two systems",
        body: `<p>To ask whether the dialect checkpoint beats stock Whisper, compare them <strong>on the same utterances</strong>: the difference in pooled CER, with a <strong>paired bootstrap</strong> (resample clusters, recompute both systems' CER on the same draw), and a <strong>sign-flip randomisation test</strong>. If the two systems were equally good, each cluster's difference in edits would be as likely positive as negative. Flip the signs at random 10,000 times; the p-value is the share of flipped totals at least as extreme as the real one.</p>`,
        viz(el, { D }) {
          let set = "msa_fleurs";
          const box = h("div");
          const run = () => {
            const PU = D.results.offline.per_utt[set], row = D.results.offline.rows.find(r => r.set === set);
            const A = units(PU, "stock", true), B = units(PU, "dialect", true);
            const diffs = A.map((a, i) => B[i][0] - a[0]);
            const N = A.reduce((s2, a) => s2 + a[1], 0);
            const obs = diffs.reduce((a, b) => a + b, 0);
            const R = rng(4312), flips = [];
            let ext = 0;
            for (let b = 0; b < 4000; b++) { let t = 0; for (const d of diffs) t += R() < 0.5 ? d : -d; flips.push(t / N); if (Math.abs(t) >= Math.abs(obs) - 1e-9) ext++; }
            const p = (ext + 1) / 4001;
            const span = Math.max(Math.abs(obs / N) * 1.3, ...flips.map(Math.abs)) * 1.05;
            box.innerHTML = "";
            box.append(histogram(histCounts(flips, -span, span, 40), { lo: -span, hi: span, w: 900, hgt: 180, color: "#c7d4f5", xfmt: v => (v * 100).toFixed(1) + " pts", marks: [{ x: obs / N, label: `real Δ ${(obs / N * 100).toFixed(2)} pts`, color: "#dc2626", dash: "" }] }),
              h("div", { class: "stat-row" },
                h("div", { class: "stat" }, h("span", null, "Δ CER (dialect − stock)"), h("b", null, `${row.delta.cer > 0 ? "+" : ""}${(row.delta.cer * 100).toFixed(1)} pts`)),
                h("div", { class: "stat" }, h("span", null, "Paired 95% CI (table)"), h("b", null, `${(row.delta.ci[0] * 100).toFixed(1)} to ${(row.delta.ci[1] * 100).toFixed(1)}`)),
                h("div", { class: "stat" }, h("span", null, "Your sign-flip p (4,000 flips)"), h("b", null, p < 0.001 ? p.toExponential(1) : p.toFixed(4))),
                h("div", { class: "stat" }, h("span", null, "Table p (10,000)"), h("b", null, row.delta.p < 0.0001 ? "< 0.0001" : row.delta.p.toFixed(4)))));
          };
          el.append(seg(D.results.offline.rows.map(r => [r.set, r.label.replace(/ \(.*\)/, "") + (r.set === "gulf_casablanca_uae" ? " UAE" : r.set === "gulf_sada22" ? " SADA" : "")]), set, v => { set = v; run(); }),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, box, h("div", { class: "muted small", style: { marginTop: "6px" } }, "Grey: totals after random sign flips, i.e. what “no difference” looks like. Red: the real difference.")),
            h("div", { class: "note" }, h("span", { html: "<b>Paired beats unpaired.</b> Both systems see the same hard and easy utterances, so most of the utterance-to-utterance variation cancels in the difference. That is how a 0.6-point change on MSA can be clearly significant while the two separate CER intervals overlap." })));
          run();
        },
        code: ["eval/stats.py paired_delta()"],
      },
      {
        title: "Streams: block bootstrap within sessions",
        body: `<p>In a stream, neighbouring utterances are linked: the buffer, the timing and the speaker carry over. So the streaming intervals resample <strong>blocks of about 30 s of consecutive utterances</strong>, and only <strong>within each session</strong> (stratified), keeping every session's share of the data. Per-session values are shown next to pooled ones, a session-level bootstrap is reported as a check with 10 sessions per set, and replays of the final configuration measure run-to-run noise separately.</p>`,
        viz(el, { D }) {
          const sr = D.results.streaming.stream_h0;
          const per = Object.entries(sr.sets).map(([k, v]) => v);
          const box = h("div", { class: "svgwrap" });
          const R = rng(7);
          const sessions = [5, 4, 4].flatMap((n, si) => Array.from({ length: n }, (_, j) => ({ set: si, blocks: 4 + ((j + si) % 3) })));
          const draw = shuffle => {
            const { wrap, svg } = svgBox(900, 22 + sessions.length * 22);
            const colors = ["#2563eb", "#1e3a8a", "#93b4fb"];
            sessions.forEach((S, i) => {
              const y = 8 + i * 22;
              s("text", { x: 0, y: y + 13, "font-size": 10.5, fill: "#667085", text: `${["Gulf", "Egy", "MSA"][S.set]} s0${i % 5}` }, svg);
              for (let b = 0; b < S.blocks; b++) {
                const src = shuffle ? (R() * S.blocks) | 0 : b;
                s("rect", { x: 70 + b * 118, y, width: 112, height: 16, rx: 4, fill: colors[S.set], opacity: 0.35 + 0.65 * (src + 1) / S.blocks }, svg);
                s("text", { x: 70 + b * 118 + 56, y: y + 12, "text-anchor": "middle", "font-size": 9.5, fill: "#fff", text: `block ${src + 1}` }, svg);
              }
            });
            box.innerHTML = ""; box.append(wrap);
          };
          el.append(h("div", { class: "stepper" }, h("button", { class: "btn small primary", type: "button", onclick: () => draw(true) }, "Draw one block resample"), h("button", { class: "btn small ghost", type: "button", onclick: () => draw(false) }, "Original order")),
            h("div", { class: "panel white", style: { marginTop: "10px" } }, box, h("div", { class: "muted small" }, "Schematic of 13 sessions. Each row keeps its own number of blocks; blocks are drawn with replacement from the same row only.")),
            h("div", { class: "stat-row", style: { marginTop: "12px" } },
              h("div", { class: "stat" }, h("span", null, "Dev rewrite share (hold-back 0)"), h("b", null, pct(sr.all.rewrite)), h("span", null, `95% CI ${pct(sr.all.rewrite_ci[0])}–${pct(sr.all.rewrite_ci[1])}, ${sr.all.blocks} blocks`)),
              h("div", { class: "stat" }, h("span", null, "Dev streaming CER (3 sets)"), h("b", null, pct(sr.all.cer)), h("span", null, `${sr.all.sessions} sessions, ${sr.all.audio_min} min`)),
              ...per.map(p => h("div", { class: "stat" }, h("span", null, p.label), h("b", null, pct(p.rewrite)), h("span", null, "rewrites")))));
          draw(false);
        },
        code: ["eval/stats.py make_blocks(), block_bootstrap()", "docs/EVAL_PROTOCOL.md (Statistics)"],
      },
      {
        title: "Rare events: an exact Poisson interval",
        body: `<p>Phantom captions are counts of rare events in a fixed time, so PR-05 uses an <strong>exact (Garwood) Poisson interval</strong> for the rate per hour, and its one-sided 95% bounds for the verdict: <strong>met</strong> if the upper bound is ≤ 1/h, <strong>not met</strong> if the lower bound is &gt; 1/h, otherwise “consistent with the target, not demonstrated”. Move the sliders: how many hours of non-speech audio do you need to <em>demonstrate</em> ≤ 1 per hour even with zero events?</p>`,
        viz(el, { D }) {
          const P = D.results.phantom;
          const cfg = { k: P.events, hrs: +P.hours.toFixed(2) };
          const box = h("div");
          const draw = () => {
            const c = poissonCI(cfg.k, cfg.hrs);
            const v = c.up1 <= 1 ? "met" : c.lo1 > 1 ? "not met" : "inconclusive";
            box.innerHTML = "";
            box.append(intervalPlot([{ label: `${cfg.k} events in ${cfg.hrs} h`, est: c.rate, lo: c.lo, hi: c.hi, color: "#2563eb", note: `${c.rate.toFixed(2)}/h, 95% CI ${c.lo.toFixed(2)}–${c.hi.toFixed(2)}` }], { min: 0, max: Math.max(4, c.hi * 1.15), target: 1, fmtv: v2 => v2.toFixed(1), unit: "/h" }),
              h("div", { class: "explain", html: `One-sided 95% bounds: lower ${c.lo1.toFixed(2)}/h, upper <b>${c.up1.toFixed(2)}/h</b>. PR-05 verdict: ${v === "inconclusive" ? '<span class="pill inc">consistent with target, not demonstrated</span>' : verdictPill(v)}.${cfg.k === 0 ? ` With zero events the upper bound is −ln(0.05)/hours ≈ ${(2.9957 / cfg.hrs).toFixed(2)}/h.` : ""}` }));
          };
          el.append(h("div", { class: "ctl-row" },
            slider({ label: "Phantom captions counted", min: 0, max: 20, step: 1, value: cfg.k, oninput: v => { cfg.k = v; draw(); } }),
            slider({ label: "Hours of non-speech audio", min: 0.5, max: 4, step: 0.05, value: cfg.hrs, fmtv: v => `${v.toFixed(2)} h`, oninput: v => { cfg.hrs = v; draw(); } })),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, box),
            h("div", { class: "note" }, h("span", { html: `<b>Why the test half is 3 h (protocol C5).</b> Even a perfect system with 0 events in 1 h only shows the rate is below 3.0/h. With 0 events in 3 h the upper bound is 0.999/h, so PR-05 can actually be <em>met</em>. The real tuning run: ${P.events} events in ${P.hours.toFixed(3)} h → ${P.rate.toFixed(1)}/h, 95% CI ${P.ci95[0].toFixed(1)}–${P.ci95[1].toFixed(1)}, one-sided upper ${P.upper1.toFixed(1)}.` })));
          draw();
        },
        code: ["eval/stats.py poisson_ci()", "eval/nonspeech_eval.py (pr05_verdict)"],
      },
      {
        title: "Met, not met, inconclusive: reading the offline table",
        body: `<p>The decision rule was fixed before the test runs: <strong>met</strong> if the whole 95% interval is on the passing side of the target, <strong>not met</strong> if the whole interval is on the failing side, otherwise <strong>inconclusive</strong>. The point estimate is always shown. Each test set is judged on its own (Gulf is SADA and Casablanca UAE, never pooled). Drag an interval first, then read the real table.</p>`,
        viz(el, { D }) {
          const cfg = { est: 14, half: 1.2 };
          const play = h("div");
          const drawPlay = () => {
            const lo = cfg.est - cfg.half, hi = cfg.est + cfg.half, v = verdict(lo, hi, 15);
            play.innerHTML = "";
            play.append(intervalPlot([{ label: "Your result", est: cfg.est, lo, hi, color: v === "met" ? "#15803d" : v === "not met" ? "#dc2626" : "#b45309", note: `${cfg.est.toFixed(1)}% [${lo.toFixed(1)}, ${hi.toFixed(1)}]` }], { min: 5, max: 25, target: 15, fmtv: x => x.toFixed(0), unit: "%" }), h("div", { html: `Verdict for PR-03 (CER ≤ 15%): ${verdictPill(v)}` }));
          };
          const rows = D.results.offline.rows;
          const t = h("table", { class: "tbl", style: { marginTop: "16px" } });
          const why = h("div", { class: "explain" });
          t.append(h("tr", null, h("th", null, "Test set"), h("th", { class: "num" }, "Dialect CER"), h("th", { class: "num" }, "95% CI used"), h("th", null, "PR-03")));
          rows.forEach(r => {
            const tr = h("tr", { class: "hot" }, h("td", null, r.label), h("td", { class: "num" }, pct(r.dialect.cer)), h("td", { class: "num" }, `${pct(r.verdict_ci[0])}–${pct(r.verdict_ci[1])}${r.dialect.ci_cluster ? " (clusters)" : " (utterances)"}`), h("td", { html: verdictPill(r.verdict) }));
            tr.onclick = () => {
              t.querySelectorAll("tr").forEach(x => x.classList.remove("sel")); tr.classList.add("sel");
              const [lo, hi] = r.verdict_ci;
              why.innerHTML = r.verdict === "met" ? `<b>${r.label}: met.</b> Even the upper end of the interval, ${pct(hi)}, is below 15%.` : r.verdict === "not met" ? `<b>${r.label}: not met.</b> Even the lower end, ${pct(lo)}, is above 15%.` : `<b>${r.label}: inconclusive.</b> The estimate ${pct(r.dialect.cer)} is just above 15%, and the interval ${pct(lo)}–${pct(hi)} contains 15%: the data cannot decide. Report it as inconclusive, not as “almost met”.`;
              why.innerHTML += r.dialect.ci_cluster ? "" : " No speaker or episode ids exist for this set, so the interval treats utterances as independent and understates uncertainty.";
            };
            t.append(tr);
          });
          el.append(h("div", { class: "ctl-row" },
            slider({ label: "Estimate", min: 8, max: 22, step: 0.1, value: cfg.est, fmtv: v => v.toFixed(1) + "%", oninput: v => { cfg.est = v; drawPlay(); } }),
            slider({ label: "Interval half-width", min: 0.2, max: 5, step: 0.1, value: cfg.half, fmtv: v => "±" + v.toFixed(1), oninput: v => { cfg.half = v; drawPlay(); } })),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, play), t, why,
            h("div", { class: "note grey" }, h("span", { html: "<b>Two more rules to quote.</b> “Met for every variety” requires each set to pass on its own. A claim like “met in 3 of 5” uses a Holm adjustment within the family of five sets. And every verdict from public data carries the label <b>proxy (public data)</b>: TV, read and podcast speech, not live streams." })));
          drawPlay();
          t.querySelectorAll("tr.hot")[1].click();
        },
        code: ["eval/stats.py verdict()", "docs/EVAL_PROTOCOL.md (Decision rules)", "eval/tables.py"],
      },
    ],
    quiz: [
      { q: "What does one bootstrap resample of the SADA set consist of?", options: ["The 639 utterances in a new order", "639 utterances drawn with replacement from the 639, some repeated, some missing; then the pooled CER", "A random half of the utterances", "639 new utterances from SADA"], answer: 1, why: "Sampling with replacement mimics drawing a new test set from the same population. Repeating it 10,000 times gives the spread of the pooled CER." },
      { q: "Why resample whole clusters (same video, same sentence) where they exist?", options: ["It is faster", "Utterances in a cluster are not independent; resampling them separately makes intervals too narrow", "Clusters have lower CER", "The protocol forbids utterance bootstraps"], answer: 1, why: "Related utterances succeed or fail together. Resampling clusters keeps that structure. Without groupings (SADA, Mixat) the interval is labelled as understating uncertainty." },
      { q: "Gulf (Casablanca UAE): dialect CER 15.3%, cluster CI 14.3%–16.5%. What is the PR-03 verdict?", options: ["Met", "Not met", "Inconclusive", "Met after rounding"], answer: 2, why: "The interval contains the 15% target, so the data cannot decide. The point estimate is reported, but the verdict is inconclusive." },
      { q: "A system shows 0 phantom captions in 1 h of non-speech audio. What can you conclude about PR-05 (≤ 1/h)?", options: ["Met", "Not met", "Consistent with the target but not demonstrated: the one-sided upper bound is about 3.0/h", "Nothing at all"], answer: 2, why: "The exact Poisson upper bound with zero events is −ln(0.05)/hours ≈ 3.0/h for 1 h. That is why the test half was grown to 3 h: zero events there give 0.999/h." },
      { q: "MSA: stock 2.9%, dialect 3.5%; the two separate intervals overlap. How can the difference still be significant?", options: ["It cannot", "The paired comparison on the same utterances removes most utterance-to-utterance variation: Δ +0.6 pts, CI +0.3 to +0.9, sign-flip p ≈ 0.0002", "Because n is large", "Because MSA is easy"], answer: 1, why: "Overlapping marginal intervals do not mean “no difference”. The paired bootstrap and sign-flip test work on per-cluster differences." },
    ],
  });
})();
