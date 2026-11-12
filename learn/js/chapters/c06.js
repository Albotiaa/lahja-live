// Chapter 6: from batch to streaming (rolling buffer, LocalAgreement-2, trimming, flush, I-10, draft display).
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, seg, forScoring, LocalAgreement, replayTimeline, matchingBlocks, pct, barChart } = LL.u;

  const chip = (w, cls, extra) => h("span", { class: "wchip " + (cls || "") }, w.text ?? w, extra != null ? h("small", null, extra) : null);

  // Display filters of StreamSession.apply / _stable, replayed on real passes.
  function display(passes, mode) {
    const holdback = mode === "h03" ? 0.3 : mode === "h06" ? 0.6 : mode === "stable03" ? 0.3 : 0;
    const stable = mode === "stable" || mode === "stable03";
    let prev = [];
    return passes.map(p => {
      if (p.kind === "final") { prev = []; return { ...p, shown: [] }; }
      let d = p.drafts;
      if (holdback > 0) d = d.filter(w => w.end <= p.audio_end - holdback);
      const keys = d.map(w => forScoring(w.text));
      const before = prev; prev = keys;
      if (mode === "off") return { ...p, shown: [] };
      if (!stable) return { ...p, shown: d };
      const seen = new Set();
      matchingBlocks(before, keys).forEach(([, j, k]) => { for (let x = 0; x < k; x++) seen.add(j + x); });
      const out = [];
      for (let i = 0; i < d.length; i++) { if (!seen.has(i)) break; out.push(d[i]); }
      return { ...p, shown: out };
    });
  }

  // The three cases the correctness critic reproduced (tests/test_policy.py).
  const BUGS = [
    {
      name: "A word repeated in the next utterance",
      test: "test_word_repeated_in_the_next_utterance_is_kept",
      story: `The streamer says ${ar("تمام شكرا")}, pauses (the VAD closes the utterance and the policy flushes), then starts again with ${ar("شكرا يا شباب")}.`,
      committed: [["تمام", 0.0, 0.4], ["شكرا", 0.4, 0.9]], flushed: true,
      hyp: [["شكرا", 5.0, 5.4], ["يا", 5.4, 5.6], ["شباب", 5.6, 6.0]], victim: 0,
      old: "Old rule: if the head of the new hypothesis repeats the committed tail, drop it. It compared text only, with no time limit, even across utterances, so the second شكرا was deleted.",
      fix: "After a flush the next buffer starts at a new VAD onset and holds only new audio, so the duplicate check is skipped entirely (the policy is “fresh”).",
    },
    {
      name: "A word really repeated later in the utterance",
      test: "test_word_repeated_later_in_the_same_utterance_is_kept",
      story: `The streamer says ${ar("لا")}, then a moment later ${ar("لا تروح")}. The first ${ar("لا")} (0.0–0.3 s) is already committed.`,
      committed: [["لا", 0.0, 0.3]],
      hyp: [["لا", 0.0, 0.3], ["لا", 0.9, 1.2], ["تروح", 1.2, 1.6]], victim: 1,
      old: "Old rule: the second لا matched the committed tail by text, so it was treated as a re-decoding and deleted, although it starts 0.6 s after the committed word ended.",
      fix: "Only a word that starts within 0.3 s of the committed boundary can be a re-decoding; the second لا starts at 0.9 s (boundary 0.3 s + 0.3 s = 0.6 s), so it is real speech and stays.",
    },
    {
      name: "A word after a boundary that shifted",
      test: "test_word_after_a_realigned_boundary_is_not_lost",
      story: `${ar("أ")} is committed with times 0.5–1.0 s. In the next pass Whisper re-times it as 0.5–0.88 s, and ${ar("ب")} now starts at 0.88 s instead of 1.0 s.`,
      committed: [["أ", 0.5, 1.0]],
      hyp: [["أ", 0.5, 0.88], ["ب", 0.88, 1.3], ["ج", 1.3, 1.6]], victim: 1,
      old: "Old rule: words that start before the committed boundary (1.0 s) belong to committed audio. ب starts at 0.88 s, so it was cut, and since it could never be committed again, it was lost for good.",
      fix: "A word belongs to committed audio only if its midpoint is before the boundary: ب's midpoint is 1.09 s > 1.0 s, so it is kept and committed on the next agreeing pass.",
    },
  ];
  const W = ([text, start, end]) => ({ text, start, end, prob: 0.9 });

  LL.chapter({
    id: 6, short: "Streaming", title: "From batch to streaming", minutes: 22,
    summary: "Re-decode a rolling buffer every 0.5 s, commit what two passes agree on, trim, flush at pauses, and keep drafts honest.",
    intro: "Whisper was trained on finished 30 s clips. Captions must appear while the streamer is still talking. Lahja Live wraps the batch model in a streaming layer instead of changing it: decode the same growing buffer again and again, and only trust words that stop changing.",
    sections: [
      {
        title: "Decode the same buffer again and again",
        body: `<p>While the VAD says “speech”, frames go into the utterance buffer. Every <strong>0.5 s</strong> (<code>interval_s</code>) the worker decodes the <em>whole</em> buffer from the start of the utterance. Each pass sees more audio, so later passes can correct earlier ones. Words that are new in a pass are shown lighter as <strong>drafts</strong>; words that are settled become <strong>committed</strong> and are never rewritten.</p>
        <p>This is the real pass-by-pass output for ${ar("لم يبدُ لي ذلك منطقياً؛ بالتأكيد لم يكن عادلاً.")} from the dev streaming run.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.msa;
          const rows = h("div", { style: { display: "flex", flexDirection: "column", gap: "6px" } });
          const exp = h("div", { class: "explain" });
          const draw = k => {
            rows.innerHTML = "";
            let committed = [];
            ex.passes.forEach((p, i) => {
              if (i > k) return;
              const r = h("div", { class: "chips", style: { minHeight: "40px", opacity: i === k ? 1 : 0.55 } },
                h("span", { class: "lbl" }, `${p.kind === "final" ? "final" : "pass " + (i + 1)} · ${p.audio_end.toFixed(1)} s`),
                ...committed.map(w => chip(w, "dim")), ...p.commit.map(w => chip(w, "c")), ...p.drafts.map(w => chip(w, "d")));
              rows.append(r);
              committed = committed.concat(p.commit);
            });
            const p = ex.passes[k];
            exp.innerHTML = `<b>${p.kind === "final" ? "Final pass" : `Pass ${k + 1}`}</b>: buffer audio up to ${p.audio_end.toFixed(2)} s, decoded in ${p.decode_s.toFixed(2)} s, sent to overlays at t = ${p.t.toFixed(2)} s. ${p.commit.length ? `Committed now: ${ar(p.commit.map(w => w.text).join(" "))}.` : "Nothing committed in this pass."} ${p.drafts.length ? `Drafts: ${ar(p.drafts.map(w => w.text).join(" "))}.` : ""}`;
          };
          el.append(h("div", { class: "panel white" }, rows, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), "committed in this pass"), h("span", null, h("i", { style: { background: "#fff", border: "1px dashed #98a2b3" } }), "draft"), h("span", null, h("i", { style: { background: "#c7d4f5" } }), "committed earlier"))),
            LL.u.stepper(ex.passes.length, draw, { interval: 900 }), exp);
        },
        code: ["lahja/engine/stream_manager.py next_job(), apply()", "lahja/engine/worker.py"],
      },
      {
        title: "LocalAgreement-2: trust what two passes agree on",
        body: `<p>A word is committed once <strong>two consecutive passes agree on it</strong> (Macháček et al. 2023). Formally, with <em>C</em> the committed words and <em>H<sub>t</sub></em> the hypothesis of pass <em>t</em>:</p>
        <p style="text-align:center;font-size:16px"><em>C</em> ← <em>C</em> ∪ LCP(<em>H</em><sub>t−1</sub> \\ <em>C</em>, <em>H</em><sub>t</sub> \\ <em>C</em>), &nbsp; drafts <em>D<sub>t</sub></em> = <em>H<sub>t</sub></em> \\ (<em>C</em> ∪ LCP)</p>
        <p>LCP is the <strong>longest common prefix</strong>: walk both word lists from the start and stop at the first difference. Words are compared after scoring normalisation, so a change of punctuation, diacritics or alef form does not block agreement; the text committed is the newest pass's.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.msa;
          const prevRow = h("div", { class: "chips" }), curRow = h("div", { class: "chips" }), outRow = h("div", { class: "chips" });
          const exp = h("div", { class: "explain" });
          const steps = ex.passes.map((p, i) => ({ p, prev: i ? ex.passes[i - 1].drafts : [], i }));
          const draw = k => {
            const { p, prev, i } = steps[k];
            const neu = [...p.commit, ...p.drafts];
            prevRow.innerHTML = ""; curRow.innerHTML = ""; outRow.innerHTML = "";
            prevRow.append(h("span", { class: "lbl" }, "H(t−1) drafts"));
            curRow.append(h("span", { class: "lbl" }, "H(t) new words"));
            outRow.append(h("span", { class: "lbl" }, "Result"));
            let lcp = 0;
            if (p.kind !== "final" && i > 0) while (lcp < Math.min(prev.length, neu.length) && forScoring(prev[lcp].text) === forScoring(neu[lcp].text)) lcp++;
            prev.forEach((w, j) => prevRow.append(chip(w, p.kind === "final" ? "" : j < lcp ? "agree" : "x")));
            if (!prev.length) prevRow.append(h("span", { class: "muted small" }, i === 0 ? "(no previous pass)" : "(none)"));
            neu.forEach((w, j) => curRow.append(chip(w, p.kind === "final" ? "c" : j < lcp ? "agree" : "d")));
            p.commit.forEach(w => outRow.append(chip(w, "c", "commit")));
            p.drafts.forEach(w => outRow.append(chip(w, "d", "draft")));
            const differ = p.kind !== "final" && lcp < Math.min(prev.length, neu.length) ? ` They first differ at ${ar(prev[lcp].text)} vs ${ar(neu[lcp].text)}.` : "";
            exp.innerHTML = p.kind === "final"
              ? `<b>Utterance closed (final).</b> No agreement needed: <code>flush()</code> decodes the whole utterance once more and commits all remaining words: ${ar(p.commit.map(w => w.text).join(" "))}. The policy is now “fresh” for the next utterance.`
              : i === 0 ? `<b>First pass.</b> There is nothing to agree with yet, so every word is a draft: ${ar(p.drafts.map(w => w.text).join(" "))}.`
                : `<b>LCP length ${lcp}.</b>${differ} ${lcp ? `Committed: ${ar(neu.slice(0, lcp).map(w => w.text).join(" "))}.` : "Nothing is committed."} ${prev.some((w, j) => j < lcp && w.text !== neu[j].text) ? "Note the agreement despite different punctuation: words are compared with <code>for_scoring</code>." : ""}`;
          };
          el.append(h("div", { class: "panel white", style: { display: "flex", flexDirection: "column", gap: "8px" } }, prevRow, curRow, h("div", { style: { borderTop: "1px solid #eaecf0", margin: "4px 0" } }), outRow),
            LL.u.stepper(steps.length, draw, { interval: 1400, label: i => `${steps[i].p.kind === "final" ? "Final" : "Pass " + (i + 1)} of ${steps.length}` }), exp);
        },
        code: ["lahja/engine/policy.py LocalAgreement.update()", "tests/test_policy.py"],
      },
      {
        title: "Try it yourself",
        body: `<p>Type the previous pass's drafts and a new hypothesis (words separated by spaces). The app runs the same comparison as <code>LocalAgreement.update()</code>.</p>`,
        viz(el) {
          const a = h("input", { class: "field ar", dir: "rtl", value: "والله اليوم الغيم" });
          const b = h("input", { class: "field ar", dir: "rtl", value: "والله اليوم بنختم القيم" });
          const out = h("div", { class: "chips", style: { marginTop: "12px" } });
          const exp = h("div", { class: "explain" });
          const run = () => {
            const la = new LocalAgreement(2);
            const mk = str => str.trim().split(/\s+/).filter(Boolean).map((t, i) => ({ text: t, start: i * 0.4, end: i * 0.4 + 0.4, prob: 0.9 }));
            la.update(mk(a.value));
            const { newly, drafts } = la.update(mk(b.value));
            out.innerHTML = "";
            newly.forEach(w => out.append(chip(w, "c", "commit")));
            drafts.forEach(w => out.append(chip(w, "d", "draft")));
            exp.innerHTML = `<b>${newly.length} committed, ${drafts.length} draft${drafts.length === 1 ? "" : "s"}.</b> Try changing a diacritic or an alef (${ar("أريد")} vs ${ar("اريد")}): they still agree. Change the first word: nothing commits, because agreement is a <em>prefix</em>.`;
          };
          a.oninput = b.oninput = run;
          el.append(h("div", { class: "grid-2" }, h("label", { class: "ctl" }, "Previous pass (drafts)", a), h("label", { class: "ctl" }, "This pass (new hypothesis)", b)), out, exp);
          run();
        },
        code: ["tests/test_policy.py test_agreed_prefix_is_committed_and_rest_stays_draft"],
      },
      {
        title: "Spot the bug: what the correctness critic found (I-10)",
        body: `<p>Because Whisper's word times shift a little between passes, the policy must drop the part of a new hypothesis that re-decodes audio already committed. The first version did this wrongly. A correctness critic reproduced three failures, each now a regression test. For each case, <strong>click the word the old policy deleted</strong>.</p>`,
        viz(el, { reward }) {
          const S = LL.state();
          const wrap = h("div", { style: { display: "flex", flexDirection: "column", gap: "14px" } });
          BUGS.forEach((B, bi) => {
            const key = `bug:${bi}`;
            const card = h("div", { class: "panel white" });
            const fb = h("div", { class: "explain" }, "Which word disappears from the viewer's screen?");
            const hypRow = h("div", { class: "chips" }, h("span", { class: "lbl" }, "New pass"));
            const solved = () => {
              const la = new LocalAgreement(2);
              la.committed = B.committed.map(W); la.fresh = !!B.flushed;
              const trace = [];
              const kept = la.uncommitted(B.hyp.map(W), trace);
              fb.innerHTML = `<b>Found it.</b> ${B.old}<br><b>Fix:</b> ${B.fix}<br><span class="muted small">Current policy keeps: ${kept.map(w => ar(w.text)).join(" ")} · regression test <code>${B.test}</code></span>`;
            };
            B.hyp.forEach((x, j) => {
              const c = chip(W(x), "", `${x[1].toFixed(2)}–${x[2].toFixed(2)} s`);
              c.style.cursor = "pointer";
              c.onclick = () => {
                if (j === B.victim) {
                  c.classList.add("x");
                  solved();
                  if (reward.once(key, 15, "bug found")) { S.once[key] = 1; }
                  if (BUGS.every((_, k) => S.once[`bug:${k}`])) reward.award("bughunter");
                } else { c.classList.add("dim"); fb.innerHTML = `<b>Not that one.</b> ${ar(x[0])} survives in both the old and new policy. Look at times and at what was committed before.`; }
              };
              hypRow.append(c);
            });
            card.append(h("div", { style: { fontWeight: 650, marginBottom: "6px" } }, `Case ${bi + 1}: ${B.name}`), h("div", { class: "small", style: { marginBottom: "10px", color: "#344054" }, html: B.story }),
              h("div", { class: "chips" }, h("span", { class: "lbl" }, B.flushed ? "Committed, then flush" : "Committed"), ...B.committed.map(x => chip(W(x), "c", `${x[1].toFixed(2)}–${x[2].toFixed(2)} s`))), hypRow, fb);
            if (S.once[key]) solved();
            wrap.append(card);
          });
          el.append(wrap);
        },
        after: `<p>The fixed rules, in <code>LocalAgreement._uncommitted()</code>: (1) right after a flush nothing is removed; (2) a word belongs to committed audio only if its <strong>midpoint</strong> is before the committed boundary; (3) of the remaining words, an n-gram repeating the committed tail is removed only if it starts within <strong>0.3 s</strong> of the boundary.</p>`,
        code: ["lahja/engine/policy.py _uncommitted()", "docs/ISSUES.md I-10", "tests/test_policy.py"],
      },
      {
        title: "Keeping the buffer bounded",
        body: `<p>Re-decoding from the utterance start gets more expensive as the buffer grows, and Whisper's window is 30 s. Two rules keep it bounded. When the buffer passes <strong>15 s</strong> (<code>max_buffer_s</code>), it is trimmed to <strong>0.5 s before the end of the last committed word</strong>; the margin exists because word end times are approximate, and the overlap rules remove the re-decoded tail. If nothing was committed for almost 30 s, the buffer is closed as a final at <strong>28 s</strong> (<code>SAFETY_FLUSH_S</code>).</p>`,
        viz(el) {
          const { wrap, svg } = svgBox(900, 150);
          const info = h("div", { class: "explain" });
          const draw = (len, committedEnd) => {
            svg.innerHTML = "";
            const X = t => 20 + t / 30 * 860;
            s("rect", { x: X(0), y: 40, width: X(30) - X(0), height: 40, rx: 8, fill: "#f7f8fa", stroke: "#eaecf0" }, svg);
            const trimmed = len > 15 && committedEnd - 0.5 > 0;
            const start = trimmed ? Math.min(committedEnd - 0.5, len) : 0;
            if (trimmed) s("rect", { x: X(0), y: 40, width: X(start) - X(0), height: 40, rx: 8, fill: "#f2f4f7" }, svg);
            s("rect", { x: X(start), y: 40, width: Math.max(2, X(Math.min(len, 28)) - X(start)), height: 40, rx: 8, fill: "#dbe6fe" }, svg);
            s("rect", { x: X(start), y: 40, width: Math.max(0, X(Math.min(committedEnd, len)) - X(start)), height: 40, rx: 8, fill: "#2563eb", opacity: .8 }, svg);
            [[15, "max_buffer_s 15 s"], [28, "safety flush 28 s"], [30, "Whisper window 30 s"]].forEach(([t, l]) => { s("line", { x1: X(t), x2: X(t), y1: 30, y2: 92, stroke: t === 30 ? "#0a0f1f" : "#dc2626", "stroke-dasharray": "4 3" }, svg); s("text", { x: X(t), y: 108, "text-anchor": "middle", "font-size": 10.5, fill: "#667085", text: l }, svg); });
            for (let t = 0; t <= 30; t += 5) s("text", { x: X(t), y: 140, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: `${t} s` }, svg);
            s("text", { x: X(start) + 6, y: 32, "font-size": 11, fill: "#1d4ed8", text: trimmed ? `buffer now starts at ${start.toFixed(1)} s` : "buffer starts at the utterance start" }, svg);
            info.innerHTML = len >= 28 ? "<b>Safety flush.</b> The buffer reached 28 s: it is queued as a final, decoded once more and committed, and a new buffer starts." :
              trimmed ? `<b>Trimmed.</b> The buffer is longer than 15 s, so after this pass it is cut at the last committed word's end (${committedEnd.toFixed(1)} s) minus 0.5 s. Each pass now decodes ${(len - start).toFixed(1)} s instead of ${len.toFixed(1)} s.` :
                "<b>Below 15 s.</b> Every pass decodes the whole utterance so far.";
          };
          let len = 18, ce = 14;
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), "committed audio"), h("span", null, h("i", { style: { background: "#dbe6fe" } }), "audio still being decoded"), h("span", null, h("i", { style: { background: "#f2f4f7" } }), "trimmed away"))),
            h("div", { class: "ctl-row", style: { marginTop: "12px" } },
              slider({ label: "Utterance length so far", min: 2, max: 29, step: 0.5, value: len, fmtv: v => `${v} s`, oninput: v => { len = v; draw(len, Math.min(ce, len)); } }),
              slider({ label: "End of last committed word", min: 0.5, max: 28, step: 0.5, value: ce, fmtv: v => `${v} s`, oninput: v => { ce = v; draw(len, Math.min(ce, len)); } })), info);
          draw(len, ce);
        },
        code: ["lahja/engine/stream_manager.py _maybe_trim(), push()", "configs/default.yaml streaming.max_buffer_s"],
      },
      {
        title: "Drafts that change: rewrite share and display options",
        body: `<p>Drafts make captions fast, but a draft that is later replaced is a <strong>rewrite</strong>: the viewer reads a word that then changes. PR-04 allows at most <strong>5%</strong> of displayed words to change. On dev data with drafts shown as soon as they appear, <strong>38%</strong> were rewritten. A dev analysis found 97% of rewritten words had been shown in only one pass and 62% were the last draft word, which led to new display options (protocol change C15). They change only what is <em>shown</em>; commits are unaffected.</p>
        <p>Replay the real Gulf example under each option. Watch ${ar("شنو؟")} appear as a draft and vanish.</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.gulf;
          const box = h("div", { style: { display: "flex", flexDirection: "column", gap: "6px" } });
          const exp = h("div", { class: "explain" });
          const MODES = [["h0", "Drafts as they come"], ["h03", "Hold back 0.3 s"], ["h06", "Hold back 0.6 s"], ["stable", "Stable drafts (2 passes)"], ["off", "Drafts off"]];
          const desc = {
            h0: "Every draft is shown immediately (the report baseline).",
            h03: "Drafts ending within 0.3 s of the end of the buffer are hidden: they are probably words still being spoken.",
            h06: "The same with 0.6 s.",
            stable: "A draft is shown only if the previous pass produced the same word in the aligned position (<code>draft_min_passes: 2</code>), and only as a prefix.",
            off: "Committed words only: no rewrites at all, but draft latency becomes commit latency.",
          };
          let mode = "h0";
          const draw = () => {
            box.innerHTML = "";
            const shown = display(ex.passes, mode);
            let committed = [];
            shown.forEach((p, i) => {
              box.append(h("div", { class: "chips", style: { minHeight: "40px" } }, h("span", { class: "lbl" }, `${p.kind === "final" ? "final" : "pass " + (i + 1)} · ${p.audio_end.toFixed(1)} s`),
                ...committed.map(w => chip(w, "dim")), ...p.commit.map(w => chip(w, "c")), ...p.shown.map(w => chip(w, "d"))));
              committed = committed.concat(p.commit);
            });
            const tl = replayTimeline(shown.map(p => ({ commit: p.commit.map(w => w.text), drafts: p.shown.map(w => w.text) })));
            exp.innerHTML = `${desc[mode]} In this one utterance: <b>${tl.retracted} of ${tl.appeared} displayed words rewritten</b> (${pct(tl.share, 0)}). Reference: ${ar(ex.ref)}.`;
          };
          const st = D.streams.rewrite_recomputed;
          const sr = D.results.streaming;
          const bars = [
            { label: "hold-back 0", value: sr.stream_h0.all.rewrite * 100, note: pct(sr.stream_h0.all.rewrite) },
            { label: "0.3 s", value: sr.stream_h03.all.rewrite * 100, note: pct(sr.stream_h03.all.rewrite) },
            { label: "0.6 s", value: sr.stream_h06.all.rewrite * 100, note: pct(sr.stream_h06.all.rewrite) },
            sr.stream_stable
              ? { label: "stable drafts", value: sr.stream_stable.all.rewrite * 100, note: pct(sr.stream_stable.all.rewrite) }
              : { label: "stable drafts*", value: st.stream_stable.pooled * 100, note: pct(st.stream_stable.pooled), color: "#93b4fb" },
          ];
          const stableNote = sr.stream_stable
            ? `Stable drafts: ${sr.stream_stable.all.sessions} sessions on Gulf and Egyptian dev, 95% CI ${pct(sr.stream_stable.all.rewrite_ci[0])}–${pct(sr.stream_stable.all.rewrite_ci[1])} (run ${sr.stream_stable.run}).`
            : `*Stable drafts: interim, ${Object.keys(st.stream_stable.sessions).length} finished sessions of run ${st.stream_stable.run}, recomputed with the evaluation's own rewrite algorithm.`;
          el.append(seg(MODES, mode, v => { mode = v; draw(); }), h("div", { class: "panel white", style: { marginTop: "12px" } }, box), exp,
            h("div", { class: "panel white", style: { marginTop: "14px" } }, h("div", { class: "muted small" }, "Rewritten words on dev sessions (real runs; lower is better)"),
              barChart(bars, { w: 640, hgt: 220, max: 45, fmtv: v => v.toFixed(0), unit: "%", target: 5 }),
              h("div", { class: "muted small" }, `Hold-back 0: ${sr.stream_h0.all.sessions} sessions on Gulf, Egyptian and MSA dev; 0.3 s and 0.6 s: ${sr.stream_h03.all.sessions} sessions on Gulf and Egyptian dev. ${stableNote}`)),
            h("div", { class: "note" }, h("span", { html: "<b>The trade-off.</b> Every option that removes rewrites shows drafts later. Hold-back delays drafts by up to the hold-back; stable drafts by one pass (0.5 s); drafts off removes drafts entirely. The protocol's rule: on dev data, pick the option that meets PR-04 with the smallest draft latency." })),
            h("div", { class: "note amber" }, h("span", { html: "<b>What was chosen (protocol C16).</b> Stable drafts were the only dev candidate that met PR-04, so <code>configs/final.yaml</code> sets <code>draft_min_passes: 2</code> with no hold-back. “Stable drafts + 0.3 s” and “drafts off” were not run, since each can only delay drafts further. Two honest caveats from LIMITATIONS: the dev sessions had no forced alignment, so the choice rested on rewrites alone (the latency part of the rule could not be applied); and a stable draft needs two agreeing passes, just like a commit, so draft and commit latency nearly coincide (within 0.02 s in the first test sessions). In this configuration drafts add little speed over committed words." })));
          draw();
        },
        code: ["lahja/engine/stream_manager.py _stable()", "docs/EVAL_PROTOCOL.md C15", "eval/metrics.py replay_timeline"],
      },
    ],
    quiz: [
      { q: `Pass t−1 drafted <span class="ar">لي ذا</span>; pass t's new words are <span class="ar">لي ذلك من.</span> What does LocalAgreement-2 commit?`, options: ["Nothing", "<span class=\"ar\">لي</span>", "<span class=\"ar\">لي ذلك</span>", "All of pass t"], answer: 1, why: "The longest common prefix is one word: <span class=\"ar\">لي</span>. <span class=\"ar\">ذا</span> and <span class=\"ar\">ذلك</span> differ, so the comparison stops there; <span class=\"ar\">ذلك من.</span> stay drafts." },
      { q: "Why does the policy compare words after <code>for_scoring</code> normalisation?", options: ["To make committed text look nicer", "So that changes in punctuation, diacritics or alef form between passes do not block agreement", "To compute CER", "To remove English words"], answer: 1, why: "In the real example, <span class=\"ar\">منطقيا.</span> was drafted and <span class=\"ar\">منطقيا،</span> came next; they agree after normalisation, and the newest text is committed." },
      { q: "What happens when the VAD closes an utterance?", options: ["The drafts are thrown away", "The whole utterance is decoded once more and <code>flush()</code> commits every remaining word", "The buffer keeps growing", "Captions are cleared immediately"], answer: 1, why: "A final job decodes the closed utterance; the policy commits all pending words and becomes “fresh”, so the next utterance's first words are never mistaken for re-decodings." },
      { q: "Which rule fixed the lost word after a shifted boundary (I-10)?", options: ["Comparing start times instead of end times", "A word belongs to committed audio only if its midpoint is before the committed boundary", "Committing after three passes", "Dropping all words near the boundary"], answer: 1, why: "Start times shift between passes; the midpoint is a more robust test. A duplicate n-gram is also only removed within 0.3 s of the boundary and never right after a flush." },
      { q: "On dev data, what share of displayed words was rewritten with drafts shown immediately, and what is the target?", options: ["5%, target 1%", "About 38%, target ≤ 5%", "About 14%, target ≤ 15%", "0%, no target"], answer: 1, why: "The hold-back-0 dev run rewrote 37.7% of displayed words; 0.3 s gave 21.9%, 0.6 s 14.3%, and stable drafts 1.2%. PR-04 asks for ≤ 5%." },
    ],
  });
})();
