// Chapter 4: Whisper inside (architecture, tokens, greedy decoding, the dialect fine-tune, cost of a pass).
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, seg, fmt, pct, barChart, histogram, verdictPill } = LL.u;

  LL.chapter({
    id: 4, short: "Whisper inside", title: "Whisper inside", minutes: 18,
    summary: "Encoder and decoder, tokens, greedy decoding, Arabic forcing, the turbo model, the dialect fine-tune and the cost of one pass.",
    intro: "Whisper large-v3-turbo is an encoder–decoder Transformer: the encoder reads the spectrogram once, the decoder writes text one token at a time while looking back at the audio. Knowing which part costs what explains most of the system's design.",
    sections: [
      {
        title: "Encoder and decoder",
        body: `<p>The checkpoint's own configuration (<code>models/mlx/turbo-dialectal-v2/config.json</code>) gives the shape: <strong>128 Mel bins</strong>, an audio context of <strong>1,500 positions</strong>, <strong>32 encoder layers</strong>, but only <strong>4 decoder layers</strong>, each 1,280 wide with 20 attention heads, and a vocabulary of <strong>51,866 tokens</strong>. Turbo is large-v3 with its 32-layer decoder cut to 4 (809 M parameters in total), which is what makes it fast enough for live use. Click a block.</p>`,
        viz(el) {
          const { wrap, svg } = svgBox(900, 320);
          const info = h("div", { class: "explain" });
          const B = {
            mel: [20, 130, 120, 60, "Log-Mel input", "128 × 3,000", "30 s of features, 100 slices per second (chapter 2). Every buffer is padded to this size."],
            conv: [170, 130, 120, 60, "2 convolutions", "stride 1, then 2", "Two 1-D convolutions with GELU; the second has stride 2, halving time: 3,000 slices → 1,500 positions of 20 ms. Sinusoidal positions are added."],
            enc: [320, 110, 150, 100, "Encoder", "32 layers", "32 Transformer blocks of self-attention (20 heads) and MLP, width 1,280. Runs once per pass over the whole 30 s, whatever the buffer length. About 0.37 s on the M4 Pro (I-03 profiling)."],
            feat: [500, 130, 120, 60, "Audio features", "1,500 × 1,280", "One 1,280-number vector per 20 ms of audio. The decoder reads them through cross-attention at every step."],
            dec: [650, 110, 130, 100, "Decoder", "4 layers", "Each block: masked self-attention over the tokens so far, cross-attention to the audio features, MLP. Runs once per output token, so a short decoder makes every word cheaper. large-v3 has 32 decoder layers; turbo has 4."],
            tok: [650, 250, 130, 50, "Tokens so far", "prompt + text", "The forced prompt (start, Arabic, transcribe, no timestamps) followed by the tokens already generated."],
            out: [810, 130, 80, 60, "Next token", "51,866-way", "A probability for every token in the vocabulary. Greedy decoding takes the most probable one."],
          };
          const rects = {};
          const pick = k => { Object.entries(rects).forEach(([kk, r]) => r.setAttribute("stroke", kk === k ? "#2563eb" : "#d0d5dd")); info.innerHTML = `<b>${B[k][4]} (${B[k][5]}).</b> ${B[k][6]}`; };
          const arrow = (d) => s("path", { d, fill: "none", stroke: "#93b4fb", "stroke-width": 2, "marker-end": "url(#ah)" }, svg);
          const defs = s("defs", null, svg);
          const mk = s("marker", { id: "ah", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, defs);
          s("path", { d: "M0 0L10 5L0 10z", fill: "#93b4fb" }, mk);
          arrow("M140 160H168"); arrow("M290 160H318"); arrow("M470 160H498"); arrow("M620 160H648"); arrow("M780 160H808"); arrow("M715 250V212");
          s("path", { d: "M850 192 V280 H782", fill: "none", stroke: "#93b4fb", "stroke-width": 2, "stroke-dasharray": "5 4", "marker-end": "url(#ah)" }, svg);
          s("text", { x: 856, y: 240, "font-size": 10.5, fill: "#667085", text: "append," }, svg);
          s("text", { x: 856, y: 253, "font-size": 10.5, fill: "#667085", text: "repeat" }, svg);
          s("rect", { x: 310, y: 60, width: 320, height: 172, rx: 14, fill: "none", stroke: "#dbe6fe", "stroke-dasharray": "4 4" }, svg);
          s("text", { x: 470, y: 80, "text-anchor": "middle", "font-size": 11, fill: "#1d4ed8", text: "once per pass" }, svg);
          s("rect", { x: 640, y: 60, width: 160, height: 250, rx: 14, fill: "none", stroke: "#fde7c8", "stroke-dasharray": "4 4" }, svg);
          s("text", { x: 720, y: 80, "text-anchor": "middle", "font-size": 11, fill: "#b45309", text: "once per token" }, svg);
          Object.entries(B).forEach(([k, [x, y, w, hh, t, sub]]) => {
            const g = s("g", { class: "hot", tabindex: 0 }, svg);
            rects[k] = s("rect", { x, y, width: w, height: hh, rx: 12, fill: k === "enc" || k === "dec" ? "#eff4ff" : "#fff", stroke: "#d0d5dd", "stroke-width": 1.5 }, g);
            s("text", { x: x + w / 2, y: y + hh / 2 - 2, "text-anchor": "middle", "font-size": 13, "font-weight": 600, fill: "#0a0f1f", text: t }, g);
            s("text", { x: x + w / 2, y: y + hh / 2 + 15, "text-anchor": "middle", "font-size": 11, fill: "#667085", text: sub }, g);
            g.addEventListener("click", () => pick(k));
            g.addEventListener("keydown", e => { if (e.key === "Enter") pick(k); });
          });
          el.append(wrap, info);
          pick("dec");
        },
        code: ["models/mlx/turbo-dialectal-v2/config.json (not in git)", "lahja/backends/mlx_backend.py"],
      },
      {
        title: "Tokens, and a prompt that forces Arabic",
        body: `<p>The decoder does not write letters or words but <strong>tokens</strong>: byte-pair pieces from a 51,866-entry vocabulary. Before any text, it is given a fixed prompt. Lahja Live forces <code>&lt;|ar|&gt;</code> and <code>&lt;|transcribe|&gt;</code>, so the model never switches to translating into English (FR-04), and <code>&lt;|notimestamps|&gt;</code>, because the dialect checkpoint was fine-tuned without timestamp tokens. The streamer's vocabulary list, if any, goes before the start token after <code>&lt;|startofprev|&gt;</code>, at most 224 tokens.</p>
        <p>These are the real token pieces for the engine's committed text of the MSA example, from Whisper's own tokenizer.</p>`,
        viz(el, { D }) {
          const T = D.tokens;
          const out = h("div");
          const draw = which => {
            out.innerHTML = "";
            const S = T.sentences[which];
            const row = h("div", { class: "chips ltr", style: { gap: "4px" } });
            const sp = (txt, cls, id) => h("span", { class: "wchip " + (cls || ""), style: { fontFamily: "var(--mono)", fontSize: "12px" } }, txt, id != null ? h("small", null, String(id)) : null);
            if (prompt) row.append(sp(T.sot_prev_text, "d", T.sot_prev), sp("…vocabulary tokens…", "d"));
            T.sot_sequence.forEach(t => row.append(sp(t.text, "c", t.id)));
            row.append(sp(T.no_timestamps_text, "c", T.no_timestamps));
            const text = h("div", { class: "chips", style: { gap: "4px", marginTop: "10px" } });
            S.pieces.forEach(p => text.append(h("span", { class: "wchip", style: { fontSize: "16px" } }, p.text.replace(/^ /, "␣"), h("small", null, String(p.id)))));
            text.append(sp(T.eot_text, "c", T.eot));
            out.append(h("div", { class: "muted small" }, "Forced prompt (fed in, not generated)"), row,
              h("div", { class: "muted small", style: { marginTop: "12px" } }, `Generated text: ${S.pieces.length} tokens for ${S.words.length} words (␣ marks a leading space, which starts a new word)`), text,
              h("div", { class: "explain" }, h("span", { html: which === "latin" ? "English words are cheap: <b>Call</b>, <b>of</b>, <b>Duty</b> are one token each, and stay in Latin script because the output language is Arabic but nothing forces transliteration." : `Arabic words often split into several pieces: ${ar("منطقيا")} is ${S.pieces.slice(7, 11).map(p => p.text.trim()).join(" + ")}. So a vocabulary list in Arabic uses up the 224-token prompt budget faster than the same number of English words.` })));
          };
          let prompt = false, cur = "msa_hyp";
          el.append(h("div", { class: "ctl-row" }, seg([["msa_hyp", "MSA example"], ["demo", "Overlay demo sentence"], ["latin", "With Call of Duty"]], cur, v => { cur = v; draw(v); }),
            seg([["no", "No vocabulary"], ["yes", "With vocabulary prompt"]], "no", v => { prompt = v === "yes"; draw(cur); })), h("div", { style: { marginTop: "14px" } }, out));
          draw(cur);
        },
        code: ["lahja/backends/mlx_backend.py _options()", "lahja/engine/prompt.py", "learn/tools/build_tokens.py"],
      },
      {
        title: "Greedy decoding, one token at a time",
        body: `<p>Decoding is a loop: run the decoder on everything so far, take the <strong>single most probable</strong> next token (temperature 0, no beam search, no temperature fallback), append it, repeat. It stops at <code>&lt;|endoftext|&gt;</code> or at the cap of <strong>160 tokens per pass</strong>, which stops a runaway repetition loop from eating the interval.</p>
        <p>Step through the 24 tokens of the MSA example. When a word is complete, its probability appears: the mean of its tokens' probabilities, which the cleaner later compares with its threshold.</p>`,
        viz(el, { D }) {
          const S = D.tokens.sentences.msa_hyp;
          const words = LL.exampleWords(D, "msa");
          const tape = h("div", { class: "chips", style: { gap: "4px" } });
          const wrow = h("div", { class: "chips", style: { marginTop: "12px" } });
          const exp = h("div", { class: "explain" });
          const bounds = []; let acc = 0;
          S.word_token_counts.forEach(n => { acc += n; bounds.push(acc); });
          const n = S.pieces.length + 1;
          const draw = k => {
            tape.innerHTML = ""; wrow.innerHTML = "";
            S.pieces.forEach((p, i) => tape.append(h("span", { class: "wchip " + (i < k ? "c" : i === k ? "agree" : "dim"), style: { fontSize: "16px" } }, p.text.replace(/^ /, "␣"))));
            tape.append(h("span", { class: "wchip " + (k >= S.pieces.length ? "agree" : "dim"), style: { fontFamily: "var(--mono)", fontSize: "11px" } }, "<|endoftext|>"));
            bounds.forEach((b, wi) => { if (b <= k && words[wi]) wrow.append(h("span", { class: "wchip" }, words[wi].text, h("small", null, `p = ${words[wi].prob.toFixed(2)}`))); });
            exp.innerHTML = k < S.pieces.length
              ? `<b>Step ${k + 1}.</b> The 4-layer decoder reads the prompt plus ${k} generated token${k === 1 ? "" : "s"}, attends to the audio features, and the highest-probability token is <b>${S.pieces[k].text.trim() || "(space)"}</b> (id ${S.pieces[k].id}). One decoder run per token; the encoder is not run again.`
              : `<b>Step ${k + 1}.</b> <code>&lt;|endoftext|&gt;</code> wins: the pass is done after ${S.pieces.length} tokens, well under the 160-token cap.`;
          };
          el.append(h("div", { class: "panel white" }, h("div", { class: "muted small" }, "Tokens"), tape, h("div", { class: "muted small", style: { marginTop: "10px" } }, "Completed words, with the probability the engine reported"), wrow),
            LL.u.stepper(n, draw, { interval: 600 }), exp);
        },
        after: `<p>Whisper's own safety check is applied too: if the pass's no-speech probability is above 0.6 <em>and</em> its average log-probability is below −1.0, the result is dropped as non-speech, as in <code>transcribe()</code>.</p>`,
        code: ["lahja/backends/mlx_backend.py decode()", "configs/default.yaml model.max_tokens_per_pass"],
      },
      {
        title: "The dialect fine-tune: what it buys, what it costs",
        body: `<p>Stock Whisper writes Gulf and Egyptian speech badly: it normalises dialect towards MSA and falls into loops. Lahja Live uses a community checkpoint fine-tuned on dialect speech, <code>oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2</code>, converted to MLX with strict checks. The offline comparison scores both models on the same utterances, one pass each.</p>`,
        viz(el, { D }) {
          const rows = D.results.offline.rows;
          const { wrap, svg } = svgBox(900, 260);
          const info = h("div", { class: "explain" });
          const M = 0.45, X0 = 50, bw = 840 / rows.length;
          const Y = v => 220 - v / M * 190;
          for (let g = 0; g <= 4; g++) { const v = g * 0.1; s("line", { x1: X0, x2: 890, y1: Y(v), y2: Y(v), stroke: "#eaecf0" }, svg); s("text", { x: X0 - 6, y: Y(v) + 4, "text-anchor": "end", "font-size": 10.5, fill: "#98a2b3", text: `${g * 10}%` }, svg); }
          s("line", { x1: X0, x2: 890, y1: Y(0.15), y2: Y(0.15), stroke: "#dc2626", "stroke-dasharray": "4 4" }, svg);
          s("text", { x: 888, y: Y(0.15) - 5, "text-anchor": "end", "font-size": 10.5, fill: "#dc2626", text: "PR-03 target 15%" }, svg);
          const pick = i => {
            const r = rows[i];
            info.innerHTML = `<b>${r.label}</b> (${r.utterances} utterances, ${r.audio_min} min). Stock ${pct(r.stock.cer)} → dialect ${pct(r.dialect.cer)}. Paired difference ${r.delta.cer > 0 ? "+" : ""}${(r.delta.cer * 100).toFixed(1)} points, 95% CI [${(r.delta.ci[0] * 100).toFixed(1)}, ${(r.delta.ci[1] * 100).toFixed(1)}], sign-flip p ${r.delta.p < 0.0001 ? "< 0.0001" : r.delta.p.toFixed(4)}. Looping utterances: stock ${r.stock.loops}, dialect ${r.dialect.loops}${r.dialect.loops ? ` (loops cause ${pct(r.dialect.loop_error_share, 0)} of the dialect model's character errors)` : ""}. PR-03 verdict for the dialect model: ${verdictPill(r.verdict)}.`;
          };
          rows.forEach((r, i) => {
            const x = X0 + i * bw;
            const g = s("g", { class: "hot" }, svg);
            s("rect", { x: x + bw * 0.16, y: Y(r.stock.cer), width: bw * 0.3, height: 220 - Y(r.stock.cer), rx: 4, fill: "#c7d4f5" }, g);
            s("rect", { x: x + bw * 0.5, y: Y(r.dialect.cer), width: bw * 0.3, height: 220 - Y(r.dialect.cer), rx: 4, fill: "#2563eb" }, g);
            s("text", { x: x + bw * 0.31, y: Y(r.stock.cer) - 5, "text-anchor": "middle", "font-size": 11, fill: "#667085", text: (r.stock.cer * 100).toFixed(1) }, g);
            s("text", { x: x + bw * 0.65, y: Y(r.dialect.cer) - 5, "text-anchor": "middle", "font-size": 11, "font-weight": 650, fill: "#1d4ed8", text: (r.dialect.cer * 100).toFixed(1) }, g);
            s("text", { x: x + bw * 0.48, y: 240, "text-anchor": "middle", "font-size": 11.5, fill: "#344054", text: r.label.replace(/ \(.*\)/, "") }, g);
            s("text", { x: x + bw * 0.48, y: 254, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: r.label.match(/\((.*)\)/)[1] }, g);
            s("rect", { x, y: 0, width: bw, height: 260, fill: "transparent" }, g);
            g.addEventListener("click", () => pick(i));
          });
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#c7d4f5" } }), "stock large-v3-turbo"), h("span", null, h("i", { style: { background: "#2563eb" } }), "dialect checkpoint"), h("span", null, "Click a set for its interval and loops"))), info,
            h("div", { class: "note amber" }, h("span", { html: "<b>Say this plainly in the viva.</b> The fine-tune helps every dialect set (Gulf SADA almost halves) but makes MSA <b>slightly and significantly worse</b>: +0.6 points, 95% CI +0.3 to +0.9. A dialect-tuned model trades a little MSA accuracy for large dialect gains." })),
            h("div", { class: "note grey" }, h("span", { html: "<b>Caveats.</b> The checkpoint's training set (<code>oddadmix/lahgtna-v3-small</code>) names no sources and the author's v1 notes admit train/test leakage. A text check against its 54,533 training transcripts found no exact or near match (CER &lt; 0.1) for any test reference, but the same audio with a different transcript would not be detected, so this is a lower bound. Offline baselines are the raw model: no loop guard, no cleaner." })));
          pick(0);
        },
        code: ["results/tables/offline_baselines.md", "eval/baselines.py", "docs/LIMITATIONS.md"],
      },
      {
        title: "Why one pass costs 0.4 to 0.6 s, and why the stock route cost 2.4 s",
        body: `<p>Profiling on the M4 Pro (issue I-03): <strong>encoder 0.37 s</strong>, greedy decoding about 0.1 s, alignment forward 0.01 s. The encoder always processes 30 s, so a 1 s buffer costs almost as much as a 15 s one; only decoding grows with the number of words.</p>
        <p>The first version called <code>mlx_whisper.transcribe()</code> with word timestamps. That function moves its seek pointer to the last word and decodes the leftover tail of the window <em>again</em>, so every buffer paid for several encoder runs: about <strong>2.4 s per pass</strong> whatever the buffer length, far too slow for a 0.5 s interval. The fix is the project's own single pass: one encoder run, one greedy decode, then the word-timing forward that <em>reuses</em> the encoder output.</p>`,
        viz(el, { D }) {
          const sum = D.results.spike.summary;
          const lens = Object.keys(sum).map(Number).sort((a, b) => a - b);
          const box = h("div");
          const draw = len => {
            box.innerHTML = "";
            const k = lens.reduce((b, x) => (Math.abs(x - len) < Math.abs(b - len) ? x : b), lens[0]);
            const med = sum[String(k.toFixed(1))].median_s;
            const enc = 0.37, align = 0.01, decode = Math.max(0, med - enc - align);
            const { wrap, svg } = svgBox(900, 150);
            const X = v => v / 2.6 * 880;
            const bar = (y, parts, label) => {
              s("text", { x: 0, y: y - 6, "font-size": 12, fill: "#344054", "font-weight": 600, text: label }, svg);
              let x = 0;
              parts.forEach(([v, c, t]) => { s("rect", { x: X(x), y, width: Math.max(1, X(v) - 1), height: 26, rx: 4, fill: c }, svg); if (X(v) > 50) s("text", { x: X(x) + X(v) / 2, y: y + 17, "text-anchor": "middle", "font-size": 10.5, fill: "#fff", text: t }, svg); x += v; });
              s("text", { x: X(x) + 8, y: y + 18, "font-size": 12, "font-weight": 650, fill: "#0a0f1f", text: `${x.toFixed(2)} s` }, svg);
            };
            bar(28, [[enc, "#1e3a8a", "encoder 0.37"], [decode, "#2563eb", "decode"], [align, "#93b4fb", ""]], `Single pass (measured median for a ${k} s buffer)`);
            bar(98, [[enc, "#9a3412", "encoder"], [0.2, "#ea580c", ""], [enc, "#9a3412", "encoder"], [0.2, "#ea580c", ""], [enc, "#9a3412", "encoder"], [0.2, "#ea580c", ""], [enc, "#9a3412", "encoder"], [0.32, "#ea580c", ""]], "transcribe() with word timestamps (schematic of the seek loop; the measured total was about 2.4 s)");
            s("line", { x1: X(0.5), x2: X(0.5), y1: 10, y2: 140, stroke: "#dc2626", "stroke-dasharray": "4 4" }, svg);
            s("text", { x: X(0.5) + 4, y: 146, "font-size": 10.5, fill: "#dc2626", text: "0.5 s interval" }, svg);
            box.append(wrap);
          };
          const sl = slider({ label: "Buffer length", min: 1, max: 15, step: 1, value: 8, fmtv: v => `${v} s`, oninput: draw });
          const sp = lens.map(l => ({ label: `${l} s`, value: sum[String(l.toFixed(1))].median_s, note: sum[String(l.toFixed(1))].median_s.toFixed(2) }));
          const dec = D.streams.decode;
          el.append(h("div", { class: "panel white" }, box, h("div", { class: "ctl-row" }, sl)),
            h("div", { class: "viz-row", style: { marginTop: "14px" } },
              h("div", { class: "panel white" }, h("div", { class: "muted small" }, "Measured median pass time by buffer length (10 Egyptian test clips each, profiled before the protocol freeze, as LIMITATIONS discloses; results/spike)"), barChart(sp, { w: 420, hgt: 200, max: 0.8, fmtv: v => v.toFixed(1), unit: " s" })),
              h("div", { class: "panel white" }, h("div", { class: "muted small" }, `Every pass in the dev streaming run (n = ${dec.n.toLocaleString()}): median ${dec.median.toFixed(2)} s, p95 ${dec.p95.toFixed(2)} s, max ${dec.max.toFixed(2)} s`),
                histogram(dec.hist.counts, { lo: dec.hist.lo, hi: dec.hist.hi, w: 420, hgt: 200, xfmt: v => v.toFixed(1) + " s", marks: [{ x: 0.5, label: "0.5 s interval", color: "#dc2626" }] }))),
            h("div", { class: "note" }, h("span", { html: "<b>Why it matters.</b> The worker re-decodes every 0.5 s. A pass that takes longer than the interval makes jobs queue and latency grow. On the Mac, MLX has no batched decode with per-stream prompts, so streams are decoded one after another: the Mac's capacity understates what batching on an L4 GPU allows (LIMITATIONS)." })));
          draw(8);
        },
        code: ["lahja/backends/mlx_backend.py", "docs/ISSUES.md I-03", "results/spike/mlx_turbo-dialectal-v2.json"],
      },
    ],
    quiz: [
      { q: "Which part of Whisper runs once per output token?", options: ["The convolutions", "The 32-layer encoder", "The 4-layer decoder", "The Mel filterbank"], answer: 2, why: "The encoder runs once per pass; the decoder runs once per generated token, attending to the encoder's audio features. Turbo's 4-layer decoder (instead of 32) is what makes it fast." },
      { q: "Why does Lahja Live force the <code>&lt;|ar|&gt;</code> and <code>&lt;|transcribe|&gt;</code> tokens?", options: ["To make decoding faster", "So the model never switches to another language or to translating into English (FR-04)", "Because the tokenizer has no other languages", "To enable timestamps"], answer: 1, why: "Whisper can detect language and can translate. Fixing Arabic + transcribe keeps output in Arabic, with English words left in Latin script." },
      { q: "In I-03, why did <code>transcribe()</code> cost about 2.4 s per pass?", options: ["The model was loaded in fp32", "With word timestamps on, it moved its seek pointer to the last word and decoded the leftover tail again, paying for several encoder runs", "The GPU was busy with another job", "The buffer was 30 s long"], answer: 1, why: "Profiling showed encoder 0.37 s, decode 0.1 s, alignment 0.01 s. The own single pass runs the encoder once and reuses its output for alignment: 0.40 s (1 s buffer) to 0.62 s (15 s)." },
      { q: "What did the dialect fine-tune do to MSA (FLEURS) accuracy?", options: ["Improved it a lot", "No measurable change", "Made it slightly but significantly worse: +0.6 CER points, CI +0.3 to +0.9", "Made it fail PR-03"], answer: 2, why: "MSA CER went from 2.9% to 3.5%. The interval excludes zero, so the loss is real, but MSA still meets PR-03 comfortably." },
      { q: "Why is a 1 s buffer almost as expensive to decode as a 15 s buffer?", options: ["Because of network latency", "The encoder always processes a padded 30 s input; only decoding grows with the number of words", "Because the loop guard runs on every word", "Because VAD runs twice"], answer: 1, why: "Measured medians: 0.40 s for 1 s, 0.62 s for 15 s. The fixed encoder cost (about 0.37 s) dominates." },
    ],
  });
})();
