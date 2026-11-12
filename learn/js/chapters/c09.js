// Chapter 9: measuring it (normalisation, CER/WER alignment, latency, rewrite share, phantom rate, integrity).
(() => {
  "use strict";
  const { h, s, svgBox, ar, seg, scoringSteps, forScoring, levenshtein, matchingBlocks, replayTimeline, pct, histogram } = LL.u;

  const opColor = { eq: "", sub: "#fde7c8", del: "#fecaca", ins: "#dbe6fe" };

  // First-shown and commit time of every committed word (eval/metrics.replay_timeline).
  function timings(passes) {
    let tail = [];
    const out = [];
    passes.forEach(p => {
      const neu = [...p.commit, ...p.drafts];
      const shown = neu.map(() => p.t);
      matchingBlocks(tail.map(x => forScoring(x.w.text)), neu.map(w => forScoring(w.text))).forEach(([i, j, k]) => { for (let x = 0; x < k; x++) shown[j + x] = tail[i + x].t; });
      p.commit.forEach((w, i) => out.push({ w, first: shown[i], at: p.t }));
      tail = neu.slice(p.commit.length).map((w, i) => ({ w, t: shown[p.commit.length + i] }));
    });
    return out;
  }

  LL.chapter({
    id: 9, short: "Measuring it", title: "Measuring it", minutes: 18,
    summary: "Scoring normalisation, CER and WER by edit distance, draft vs commit latency, rewrite share and phantom captions per hour.",
    intro: "Every claim in the report rests on a handful of metrics defined in eval/metrics.py. Being able to compute them by hand, and to say exactly what each one counts, is the best defence in a viva.",
    sections: [
      {
        title: "Normalise before you score",
        body: `<p>Arabic spelling varies between writers: diacritics, alef forms, final ${ar("ى")}/${ar("ي")} and ${ar("ة")}/${ar("ه")}, punctuation, Eastern or Western digits. None of that is a recognition error, so <em>both</em> reference and hypothesis go through <code>for_scoring</code> before any distance is computed, for every system alike. Edit the text to see each step.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.msa;
          const inp = h("input", { class: "field ar", dir: "rtl", value: ex.ref });
          const list = h("div", { style: { display: "flex", flexDirection: "column", gap: "4px", marginTop: "12px" } });
          const cmp = h("div", { class: "explain" });
          const run = () => {
            list.innerHTML = "";
            scoringSteps(inp.value).forEach((st, i) => {
              const changed = st.before !== st.after;
              list.append(h("div", { style: { display: "grid", gridTemplateColumns: "28px 1fr 1.4fr", gap: "10px", alignItems: "center", padding: "6px 10px", borderRadius: "8px", background: changed ? "#eff4ff" : "transparent", opacity: changed ? 1 : 0.55 } },
                h("span", { class: "muted small" }, String(i + 1)), h("span", { class: "small" }, st.name), h("span", { class: "ar", dir: "rtl", style: { fontSize: "17px" } }, st.after || "∅")));
            });
            const raw = levenshtein([...ex.ref], [...ex.hyp]).dist / [...ex.ref].length;
            const r = forScoring(ex.ref), hh = forScoring(ex.hyp);
            const norm = levenshtein([...r], [...hh]).dist / [...r].length;
            cmp.innerHTML = `<b>Why it matters.</b> The engine committed ${ar(ex.hyp)} for the reference ${ar(ex.ref)}. Raw character error rate: <b>${pct(raw)}</b>. After normalising both: <b>${pct(norm)}</b>, a single real error (${ar("يبد")} → ${ar("يبدو")}).`;
          };
          inp.oninput = run;
          el.append(inp, list, cmp);
          run();
        },
        code: ["lahja/delivery/normalise.py for_scoring()", "Report Section 4.5"],
      },
      {
        title: "CER and WER: count the edits",
        body: `<p>The <strong>edit distance</strong> between reference and hypothesis is the smallest number of substitutions (S), deletions (D) and insertions (I) that turns one into the other. <strong>CER</strong> = (S + D + I) / characters in the reference, counting spaces (the jiwer convention); <strong>WER</strong> does the same over words. CER is the primary metric because Arabic attaches clitics to words and spelling varies, which inflates WER (the report cites a 0.80 correlation with human judgement for normalised CER against 0.55–0.59 for WER on Arabic-English code-switched speech).</p>
        <p>Pick a real example from the dev run, switch between characters and words, or edit the hypothesis.</p>`,
        viz(el, { D }) {
          const EX = D.streams.examples;
          const keys = [["msa", "MSA 1"], ["msa2", "MSA 2"], ["gulf", "Gulf"], ["egy", "Egyptian"], ["gulf_unclear", "Gulf with غيرواضح"]];
          let key = "msa2", unit = "char";
          const ref = h("div", { class: "muted small", style: { marginTop: "10px" } });
          const hyp = h("input", { class: "field ar", dir: "rtl" });
          const align = h("div", { style: { marginTop: "12px", overflowX: "auto" } });
          const stats = h("div", { class: "stat-row", style: { marginTop: "12px" } });
          const run = () => {
            const r = forScoring(EX[key].ref), hh = forScoring(hyp.value);
            const A = unit === "char" ? [...r] : r.split(" "), B = unit === "char" ? [...hh] : hh.split(" ").filter(Boolean);
            const L = levenshtein(A, B);
            const c = { sub: 0, del: 0, ins: 0, eq: 0 };
            L.ops.forEach(o => c[o.op]++);
            align.innerHTML = "";
            const rowR = h("div", { class: "chips", style: { flexWrap: unit === "char" ? "nowrap" : "wrap", gap: unit === "char" ? "1px" : "4px" } }, h("span", { class: "lbl" }, "reference"));
            const rowH = h("div", { class: "chips", style: { flexWrap: unit === "char" ? "nowrap" : "wrap", gap: unit === "char" ? "1px" : "4px" } }, h("span", { class: "lbl" }, "hypothesis"));
            const cell = (t, op) => h("span", { class: "ar", style: { display: "inline-block", minWidth: unit === "char" ? "14px" : "auto", padding: unit === "char" ? "3px 1px" : "4px 8px", textAlign: "center", background: opColor[op] || "#f7f8fa", borderRadius: "5px", fontSize: unit === "char" ? "15px" : "16px" } }, t === " " ? "␣" : t || "·");
            L.ops.forEach(o => { rowR.append(cell(o.op === "ins" ? "" : o.a, o.op)); rowH.append(cell(o.op === "del" ? "" : o.b, o.op)); });
            align.append(rowR, rowH);
            stats.innerHTML = "";
            [["Substitutions", c.sub], ["Deletions", c.del], ["Insertions", c.ins], [unit === "char" ? "Reference characters" : "Reference words", A.length], [unit === "char" ? "CER" : "WER", pct(L.dist / A.length)]].forEach(([k, v]) => stats.append(h("div", { class: "stat" }, h("span", null, k), h("b", null, v))));
            ref.innerHTML = `Reference (normalised): ${ar(r)}${key === "gulf_unclear" ? ` · contains the annotation token ${ar("غيرواضح")} (“unclear”), left in SADA references (I-07)` : ""}`;
          };
          const pick = k => { key = k; hyp.value = EX[k].hyp; run(); };
          hyp.oninput = run;
          el.append(h("div", { class: "ctl-row" }, seg(keys, key, pick), seg([["char", "Characters (CER)"], ["word", "Words (WER)"]], unit, v => { unit = v; run(); })), ref, h("div", { style: { marginTop: "6px" } }, hyp), align,
            h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#fde7c8" } }), "substitution"), h("span", null, h("i", { style: { background: "#fecaca" } }), "deletion"), h("span", null, h("i", { style: { background: "#dbe6fe" } }), "insertion")), stats);
          pick(key);
        },
        after: `<p><strong>Pooled, not averaged.</strong> A set's CER is total edits over total reference characters, not the mean of per-utterance CERs. Short utterances with a few errors would dominate a mean: on Gulf (SADA) the dialect checkpoint's pooled CER is 22.3%, but the mean of its per-utterance CERs is 36.4%. In streaming, committed words are attributed to utterances by audio time and scored per utterance; the joined-session CER is reported next to it, with the gap.</p>`,
        code: ["eval/metrics.py ErrorCounts", "results/runs/*/metrics.json (cer, cer_mean_per_utterance)"],
      },
      {
        title: "Draft latency and commit latency",
        body: `<p>For every reference word that the captions match: <strong>draft latency</strong> = the time its caption word first appeared and stayed until committed, minus the time the word ended in the audio (PR-01: median ≤ 1.5 s, 95th percentile ≤ 2.5 s). <strong>Commit latency</strong> = the time it was committed, minus the same end time (PR-02: median ≤ 3.0 s). All times are on one capture clock: frame <em>i</em> is sent at T0 + 0.1 (<em>i</em> + 1) s, the moment a live microphone would have finished capturing it.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.msa;
          const T = timings(ex.passes);
          const t0 = 33.2, t1 = 39.2;
          const { wrap, svg } = svgBox(900, 40 + T.length * 30);
          const X = t => 120 + (t - t0) / (t1 - t0) * 760;
          for (let t = 34; t <= 39; t++) { s("line", { x1: X(t), x2: X(t), y1: 10, y2: 20 + T.length * 30, stroke: "#f2f4f7" }, svg); s("text", { x: X(t), y: 34 + T.length * 30, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: `${t} s` }, svg); }
          T.forEach((x, i) => {
            const y = 24 + i * 30;
            s("text", { x: 110, y: y + 4, "text-anchor": "end", "font-size": 14, fill: "#0a0f1f", "font-family": "IBM Plex Sans Arabic, sans-serif", text: x.w.text }, svg);
            s("rect", { x: X(x.w.start), y: y - 6, width: X(x.w.end) - X(x.w.start), height: 12, rx: 3, fill: "#f2f4f7" }, svg);
            s("line", { x1: X(x.w.end), x2: X(x.at), y1: y, y2: y, stroke: "#c7d4f5", "stroke-width": 2 }, svg);
            s("circle", { cx: X(x.first), cy: y, r: 5, fill: "#fff", stroke: "#2563eb", "stroke-width": 2 }, svg);
            s("circle", { cx: X(x.at), cy: y, r: 5, fill: "#2563eb" }, svg);
            s("text", { x: X(x.at) + 9, y: y + 4, "font-size": 10.5, fill: "#667085", text: `draft +${(x.first - x.w.end).toFixed(2)} s · commit +${(x.at - x.w.end).toFixed(2)} s` }, svg);
          });
          const P = D.streams.latency_proxy;
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#f2f4f7" } }), "word in the audio (engine times)"), h("span", null, h("i", { style: { background: "#fff", border: "2px solid #2563eb" } }), "first shown (draft)"), h("span", null, h("i", { style: { background: "#2563eb" } }), "committed"))),
            h("div", { class: "note amber" }, h("span", { html: "<b>Stand-in times.</b> The protocol measures latency against <b>forced-aligned reference word times</b> (MMS-300m via ctc-forced-aligner; words with alignment score below −4 or longer than 2 s excluded from latency only). The dev sets had not been aligned when these runs were made, so their latency is empty. Here the engine's own word end times stand in for the reference, which is only good for intuition." })),
            h("div", { class: "viz-row", style: { marginTop: "12px" } },
              h("div", { class: "panel white" }, h("div", { class: "muted small" }, `Engine-timed proxy, all committed words of the dev run (n = ${P.n.toLocaleString()}): draft`), histogram(P.draft_hist.counts, { lo: 0, hi: 3, w: 420, hgt: 170, xfmt: v => v.toFixed(1) + " s", marks: [{ x: 1.5, label: "1.5 s", color: "#dc2626" }] })),
              h("div", { class: "panel white" }, h("div", { class: "muted small" }, "… and commit"), histogram(P.commit_hist.counts, { lo: 0, hi: 3, w: 420, hgt: 170, color: "#1e3a8a", xfmt: v => v.toFixed(1) + " s", marks: [{ x: 3, label: "3 s", color: "#dc2626" }] }))),
            h("div", { class: "muted small", style: { marginTop: "6px" } }, `Proxy medians: draft ${P.draft_median.toFixed(2)} s, commit ${P.commit_median.toFixed(2)} s. Not PR-01/PR-02 results: do not quote them as such.`));
        },
        after: `<p>The report's latency budget for one word (a design allocation, to be verified): capture and upload 0.15 s, waiting for the next pass 0.25 s on average, one decoding pass 0.40 s, a margin for a word decoded one pass late 0.50 s, cleaner/hub/render 0.10 s, giving <strong>1.40 s</strong> for drafts; the commit path adds a second agreeing pass (0.90 s) for <strong>2.30 s</strong>.</p>`,
        code: ["eval/metrics.py word_latency(), replay_timeline()", "eval/replay.py", "eval/align.py"],
      },
      {
        title: "Rewrite share: counting changed drafts",
        body: `<p>PR-04 counts <strong>displayed words that were later removed or replaced</strong>, divided by all words that appeared. <code>replay_timeline()</code> walks the updates in order; each time the tail of committed-plus-draft words changes, it aligns the old tail with the new one (difflib's matching blocks over normalised words). Words that survive keep their first-appearance time; words that vanish are <em>retracted</em>; new words <em>appear</em>.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.gulf;
          const ups = ex.passes.map(p => ({ commit: p.commit.map(w => w.text), drafts: p.drafts.map(w => w.text) }));
          const R = replayTimeline(ups);
          const box = h("div", { style: { display: "flex", flexDirection: "column", gap: "6px" } });
          const exp = h("div", { class: "explain" });
          const draw = k => {
            box.innerHTML = "";
            let app = 0, ret = 0;
            for (let i = 0; i <= k; i++) {
              const u = ups[i], r = R.per[i];
              app += r.appeared; ret += r.retracted;
              box.append(h("div", { class: "chips", style: { opacity: i === k ? 1 : 0.5 } }, h("span", { class: "lbl" }, `update ${i + 1}`),
                ...u.commit.map(t => h("span", { class: "wchip c" }, t)), ...u.drafts.map(t => h("span", { class: "wchip d" }, t)),
                ...r.gone.map(t => h("span", { class: "wchip x" }, t, h("small", null, "retracted")))));
            }
            const r = R.per[k];
            exp.innerHTML = `<b>Update ${k + 1}:</b> ${r.appeared} new word${r.appeared === 1 ? "" : "s"} appeared, ${r.retracted} retracted. Running total: <b>${ret} retracted of ${app} appeared = ${pct(app ? ret / app : 0, 0)}</b>.`;
          };
          el.append(h("div", { class: "panel white" }, box), LL.u.stepper(ups.length, draw, { interval: 1000 }), exp);
        },
        code: ["eval/metrics.py replay_timeline()", "learn/tools/build_streams.py (re-check against metrics.json)"],
      },
      {
        title: "Phantom captions per hour, and run integrity",
        body: `<p><strong>Phantom captions</strong> = closed VAD utterances during which any word was shown, plus a trailing open one, per hour of non-speech <em>content</em> (inserted pauses excluded). The run also reports phantom words per hour and the share of time with text on screen.</p>
        <p>A run only counts if it is <strong>valid</strong>: zero decoding errors, decode failures, dropped or undecoded utterances and hub drops, and a harness send lag below 0.5 s. Silent failures were a critic finding (I-14): before the fix, a missing count was read as zero.</p>`,
        viz(el, { D }) {
          const P = D.results.phantom;
          const bars = P.sessions.map(x => ({ label: x.session.replace("nonspeech_tune-", ""), value: x.captions, note: `${x.captions}` }));
          const S = D.results.streaming.stream_h0;
          const t = h("table", { class: "tbl" });
          t.append(h("tr", null, h("th", null, "Dev run stream-dev-h0"), h("th", { class: "num" }, "Value")));
          [["Sessions", S.all.sessions], ["Audio", `${S.all.audio_min} min`], ["Decoding passes", S.all.passes.toLocaleString()], ["errors, decode_failures, dropped, undecoded, hub_dropped", "all 0"], ["valid", String(S.all.valid)]].forEach(([k, v]) => t.append(h("tr", null, h("td", null, k), h("td", { class: "num" }, v))));
          el.append(h("div", { class: "viz-row" },
            h("div", { class: "panel white" }, h("div", { class: "muted small" }, "Phantom captions per tuning session (about 10 min of content each; s06 is 1 min)"), LL.u.barChart(bars, { w: 420, hgt: 200, max: 9, fmtv: v => v.toFixed(0) })),
            h("div", { class: "panel white" }, t)));
        },
        code: ["eval/nonspeech_eval.py", "eval/stream_eval.py integrity()", "docs/ISSUES.md I-14"],
      },
    ],
    quiz: [
      { q: "The reference has 40 characters (spaces included) after normalisation. The hypothesis needs 3 substitutions, 1 deletion and 2 insertions. What is the CER?", options: ["10%", "15%", "6%", "7.5%"], answer: 1, why: "(S + D + I) / N = (3 + 1 + 2) / 40 = 15%. Insertions count too, which is why CER can exceed 100% when a model loops." },
      { q: "Why is a set's CER pooled (total edits / total reference characters) rather than the mean of per-utterance CERs?", options: ["It is always lower", "Short utterances with a few errors would dominate a mean; pooling weights every character equally", "jiwer cannot compute means", "Means need a bootstrap"], answer: 1, why: "On Gulf (SADA) the dialect model's pooled CER is 22.3% while the mean per utterance is 36.4%." },
      { q: "A word ends at 10.0 s. Its draft appears at 10.8 s and stays; it is committed at 11.3 s. What are its draft and commit latencies?", options: ["0.8 s and 1.3 s", "0.5 s and 1.3 s", "10.8 s and 11.3 s", "1.3 s and 0.8 s"], answer: 0, why: "Both are measured from the end of the spoken word: 10.8 − 10.0 = 0.8 s (PR-01), 11.3 − 10.0 = 1.3 s (PR-02)." },
      { q: "Which reference times are used for latency in the protocol?", options: ["The engine's own word times", "Forced-aligned reference word times (MMS-300m), excluding badly aligned words from latency only", "Utterance start times", "Hand-typed times"], answer: 1, why: "Forced alignment of the reference transcript gives independent word end times; words with score below −4 or longer than 2 s are excluded from latency but still scored for accuracy." },
      { q: "What makes a streaming run invalid?", options: ["A CER above 15%", "Any decoding error, decode failure, dropped or undecoded utterance, hub drop, or a send lag of 0.5 s or more", "More than 5% rewrites", "Running on the Mac"], answer: 1, why: "Integrity counters must be zero and harness lag small; otherwise the numbers could be biased without trace (I-14). Every run, valid or not, is listed in the inventory (rule R4)." },
    ],
  });
})();
