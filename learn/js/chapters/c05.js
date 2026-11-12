// Chapter 5: word timestamps from cross-attention alignment heads and DTW.
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, seg, rng, dtw, fmt } = LL.u;

  const HEADS = [[2, 4], [2, 11], [3, 3], [3, 6], [3, 11], [3, 14]];
  const STEP = 0.04;   // the illustration uses 40 ms columns (the model's positions are 20 ms)

  // Build an illustrative cross-attention stack from the engine's word times:
  // each token's attention peaks inside its word, plus noise. "sharp" mimics
  // the six alignment heads, "blurry" mimics averaging all heads (I-02).
  function synth(D, mode, noise) {
    const S = D.tokens.sentences.msa_hyp, words = LL.exampleWords(D, "msa");
    const t0 = 33.2, t1 = 38.0, cols = Math.round((t1 - t0) / STEP);
    const centres = [];
    S.word_token_counts.forEach((n, wi) => {
      const w = words[wi];
      for (let k = 0; k < n; k++) centres.push(w.start + (w.end - w.start) * (k + 0.5) / n);
    });
    const R = rng(mode === "sharp" ? 7 : 11);
    const heads = (mode === "sharp" ? HEADS : Array.from({ length: 40 }, (_, i) => [2 + (i >= 20 ? 1 : 0), i % 20])).map((hd, hi) => {
      const good = mode === "sharp" || hi % 7 === 0;
      const shift = good ? (R() - 0.5) * 0.08 : (R() - 0.5) * 1.2;
      const width = good ? 0.06 + R() * 0.04 : 0.4 + R() * 0.6;
      return centres.map(c => Array.from({ length: cols }, (_, j) => {
        const t = t0 + (j + 0.5) * STEP;
        return 4 * Math.exp(-((t - c - shift) ** 2) / (2 * width ** 2)) + noise * 3 * (R() - 0.5);
      }));
    });
    return { heads, t0, t1, cols, tokens: S.pieces.map(p => p.text.trim()), counts: S.word_token_counts, words };
  }
  // The processing in lahja/backends/mlx_backend.py _align (after mlx_whisper.timing).
  function process(X) {
    const { heads, cols } = X, N = heads[0].length;
    const norm = heads.map(Hh => {
      const soft = Hh.map(row => { const m = Math.max(...row); const e = row.map(v => Math.exp(v - m)); const z = e.reduce((a, b) => a + b, 0); return e.map(v => v / z); });
      // z-score across tokens for every time position (axis -2), then median filter width 7 along time
      const out = soft.map(r => r.slice());
      for (let j = 0; j < cols; j++) {
        let mu = 0; for (let i = 0; i < N; i++) mu += soft[i][j]; mu /= N;
        let v = 0; for (let i = 0; i < N; i++) v += (soft[i][j] - mu) ** 2; const sd = Math.sqrt(v / N) || 1;
        for (let i = 0; i < N; i++) out[i][j] = (soft[i][j] - mu) / sd;
      }
      return out.map(r => r.map((_, j) => { const w = []; for (let k = -3; k <= 3; k++) { let jj = j + k; if (jj < 0) jj = -jj; if (jj >= cols) jj = 2 * cols - 2 - jj; w.push(r[jj]); } w.sort((a, b) => a - b); return w[3]; }));
    });
    const M = Array.from({ length: N }, (_, i) => Array.from({ length: cols }, (_, j) => norm.reduce((a, Hh) => a + Hh[i][j], 0) / norm.length));
    return M;
  }
  function wordsFromPath(X, path) {
    // first time index at which the path enters each token (a "jump" in text_idx)
    const enter = []; let last = -1;
    path.forEach(([i, j]) => { if (i !== last) { enter[i] = j; last = i; } });
    const out = []; let b = 0;
    X.counts.forEach((n, wi) => {
      const sj = enter[b], ej = b + n < enter.length ? enter[b + n] : path.at(-1)[1] + 1;
      out.push({ text: X.words[wi].text, start: X.t0 + sj * STEP, end: X.t0 + ej * STEP, ref: X.words[wi] });
      b += n;
    });
    return out;
  }
  function heat(svg, M, { x0, y0, w, hgt, color = "blue", maxAbs }) {
    const N = M.length, C = M[0].length, cw = w / C, ch = hgt / N;
    const mx = maxAbs ?? Math.max(...M.flat().map(Math.abs));
    M.forEach((row, i) => row.forEach((v, j) => {
      const f = Math.max(0, Math.min(1, v / mx));
      if (f < 0.04) return;
      const [r, g, b] = LL.ramp(f * 0.85);
      s("rect", { x: x0 + j * cw, y: y0 + i * ch, width: cw + 0.3, height: ch + 0.3, fill: `rgb(${r},${g},${b})` }, svg);
    }));
  }

  LL.chapter({
    id: 5, short: "Word timestamps", title: "Word timestamps", minutes: 15,
    summary: "Six cross-attention heads show where each token looked in the audio; DTW turns that into word start and end times.",
    intro: "The decoder writes text without times. But the commit policy, buffer trimming, draft hold-back and every latency number need to know when each word was spoken. Lahja Live recovers word times from where the decoder was looking.",
    sections: [
      {
        title: "Why every word needs a time",
        body: `<p>The dialect checkpoint is decoded with <code>&lt;|notimestamps|&gt;</code>, so a pass returns only tokens. Yet four parts of the system depend on word times:</p>
        <ul><li><strong>Commit policy:</strong> a hypothesis word belongs to already-committed audio if its <em>midpoint</em> is before the committed boundary (chapter 6).</li>
        <li><strong>Buffer trimming:</strong> long buffers are cut 0.5 s before the end of the last committed word.</li>
        <li><strong>Draft hold-back:</strong> a draft ending too close to the end of the buffer is hidden.</li>
        <li><strong>Latency:</strong> the evaluation compares display times with word end times.</li></ul>`,
        viz(el, { D }) {
          const words = LL.exampleWords(D, "msa");
          const t0 = 33.2, t1 = 38.0;
          const { wrap, svg } = svgBox(900, 120);
          const X = t => (t - t0) / (t1 - t0) * 900;
          words.forEach((w, i) => {
            s("rect", { x: X(w.start), y: 30, width: Math.max(2, X(w.end) - X(w.start) - 2), height: 34, rx: 6, fill: i % 2 ? "#dbe6fe" : "#eff4ff", stroke: "#93b4fb" }, svg);
            s("text", { x: (X(w.start) + X(w.end)) / 2, y: 52, "text-anchor": "middle", "font-size": 14, fill: "#0a0f1f", direction: "rtl", "font-family": "IBM Plex Sans Arabic, sans-serif", text: w.text }, svg);
            s("text", { x: X(w.start) + 2, y: 80, "font-size": 9.5, fill: "#98a2b3", text: w.start.toFixed(2) }, svg);
          });
          for (let t = 34; t <= 38; t++) s("text", { x: X(t), y: 112, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: `${t} s` }, svg);
          s("text", { x: 0, y: 18, "font-size": 11, fill: "#667085", text: "Engine word times for the MSA example (stream seconds). Time runs left to right even though Arabic reads right to left." }, svg);
          el.append(h("div", { class: "panel white" }, wrap));
        },
        code: ["lahja/engine/policy.py", "lahja/engine/stream_manager.py _maybe_trim()", "eval/metrics.py word_latency"],
      },
      {
        title: "Cross-attention: where the decoder looks",
        body: `<p>At every step the decoder's cross-attention gives each audio position (20 ms) a weight. Most heads attend loosely, but a few heads in the last decoder layers attend sharply to the sound of the token being written. The checkpoint lists six <strong>alignment heads</strong> as (layer, head): <code>(2,4) (2,11) (3,3) (3,6) (3,11) (3,14)</code>, in decoder layers 2 and 3 (counting from 0).</p>
        <p><strong>Issue I-02:</strong> the converted MLX checkpoint had no alignment heads stored, so the code fell back to <em>all heads of the last two layers</em> and word times were silently wrong. The converter now writes the six heads into the weights, and the backend refuses to start if the loaded heads differ.</p>`,
        viz(el, { D }) {
          const box = h("div");
          let mode = "sharp";
          const draw = () => {
            box.innerHTML = "";
            const X = synth(D, mode, 0.15);
            const M = process(X);
            const N = M.length;
            const { wrap, svg } = svgBox(900, 40 + N * 12);
            heat(svg, M, { x0: 70, y0: 10, w: 820, hgt: N * 12 });
            X.tokens.forEach((t, i) => s("text", { x: 64, y: 19 + i * 12, "text-anchor": "end", "font-size": 10, fill: "#344054", "font-family": "IBM Plex Sans Arabic, sans-serif", text: t || "·" }, svg));
            for (let t = 34; t <= 38; t++) s("text", { x: 70 + (t - X.t0) / (X.t1 - X.t0) * 820, y: 28 + N * 12, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: `${t} s` }, svg);
            box.append(wrap);
          };
          el.append(seg([["sharp", "The six alignment heads"], ["blurry", "All heads of the last two layers (I-02)"]], mode, v => { mode = v; draw(); }), h("div", { class: "panel white", style: { marginTop: "12px" } }, box),
            h("div", { class: "note amber" }, h("span", { html: "<b>Illustration.</b> The app cannot run the model, so this matrix is synthesised from the word times the engine reported, with noise. Rows are the 24 text tokens, columns are time. The real matrix comes from <code>cross_qk</code> of the six heads during the alignment forward pass." })));
          draw();
        },
        code: ["lahja/backends/mlx_backend.py _align()", "configs/default.yaml model.alignment_heads", "docs/ISSUES.md I-02"],
      },
      {
        title: "DTW: the cheapest monotonic path",
        body: `<p>Speech is in order: token 5 cannot be spoken before token 4. <strong>Dynamic time warping</strong> finds the path through the token × time matrix that moves only right, down, or diagonally, and collects as much attention as possible (it minimises the cost <code>−matrix</code>). Wherever the path steps onto the first token of a word, that column is the word's start; the next word's start is its end. Each model position is 20 ms (<code>TOKENS_PER_SECOND = 50</code>).</p>
        <p>Step through the pipeline exactly as <code>_align()</code> runs it. Raise the noise to see DTW stay monotonic when attention gets messy.</p>`,
        viz(el, { D }) {
          const box = h("div");
          const exp = h("div", { class: "explain" });
          let noise = 0.15, X, M, res, words;
          const recompute = () => {
            X = synth(D, "sharp", noise);
            M = process(X);
            res = dtw(M.map(r => r.map(v => -v)));
            words = wordsFromPath(X, res.path);
          };
          const N = () => M.length, C = () => M[0].length;
          const texts = [
            "<b>1. Raw cross-attention</b> of the six heads, averaged here for display. Each row is a token, each column a time step.",
            "<b>2. Normalise.</b> Softmax over time for each head and token, then z-score each time column across tokens, then a median filter of width 7 along time to remove spikes; average the six heads.",
            "<b>3. DTW cost.</b> Every cell stores the cheapest way to reach it from the top-left using right, down or diagonal moves. Darker means cheaper (more attention collected).",
            "<b>4. Backtrace.</b> From the bottom-right corner, follow the stored choices back: the monotonic path that best explains the attention.",
            "<b>5. Word times.</b> Where the path enters the first token of each word gives its start; the next word's start gives its end. Grey brackets: the times the engine reported.",
          ];
          const draw = k => {
            box.innerHTML = "";
            const n = N(), c = C(), cell = 12;
            const { wrap, svg } = svgBox(900, 70 + n * cell);
            const x0 = 70, w = 820, cw = w / c;
            if (k === 0) heat(svg, X.heads[0].map((row, i) => row.map((_, j) => X.heads.reduce((a, Hh) => a + Math.max(0, Hh[i][j]), 0) / X.heads.length)), { x0, y0: 10, w, hgt: n * cell });
            else if (k === 1) heat(svg, M, { x0, y0: 10, w, hgt: n * cell });
            else {
              const cost = res.cost;
              let mn = Infinity, mxv = -Infinity;
              for (let i = 1; i <= n; i++) for (let j = 1; j <= c; j++) { const v = cost[i][j] / (i + j); if (v < mn) mn = v; if (v > mxv) mxv = v; }
              heat(svg, Array.from({ length: n }, (_, i) => Array.from({ length: c }, (_, j) => 1 - (cost[i + 1][j + 1] / (i + j + 2) - mn) / (mxv - mn))), { x0, y0: 10, w, hgt: n * cell, maxAbs: 1 });
              if (k >= 3) {
                let d = "";
                res.path.forEach(([i, j], q) => { d += (q ? "L" : "M") + (x0 + (j + 0.5) * cw).toFixed(1) + " " + (10 + (i + 0.5) * cell).toFixed(1); });
                s("path", { d, fill: "none", stroke: "#dc2626", "stroke-width": 2 }, svg);
              }
              if (k >= 4) {
                let b = 0;
                words.forEach((wd, wi) => {
                  const xs = x0 + (wd.start - X.t0) / (X.t1 - X.t0) * w, xe = x0 + (wd.end - X.t0) / (X.t1 - X.t0) * w;
                  s("rect", { x: xs, y: 10 + b * cell, width: Math.max(2, xe - xs), height: X.counts[wi] * cell, fill: "none", stroke: "#1e3a8a", "stroke-width": 1.5, rx: 3 }, svg);
                  const rs = x0 + (wd.ref.start - X.t0) / (X.t1 - X.t0) * w, re = x0 + (wd.ref.end - X.t0) / (X.t1 - X.t0) * w;
                  s("path", { d: `M${rs} ${14 + n * cell} v6 H${re} v-6`, fill: "none", stroke: "#98a2b3" }, svg);
                  b += X.counts[wi];
                });
              }
            }
            X.tokens.forEach((t, i) => s("text", { x: x0 - 6, y: 19 + i * cell, "text-anchor": "end", "font-size": 10, fill: "#344054", "font-family": "IBM Plex Sans Arabic, sans-serif", text: t || "·" }, svg));
            for (let t = 34; t <= 38; t++) s("text", { x: x0 + (t - X.t0) / (X.t1 - X.t0) * w, y: 40 + n * cell, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: `${t} s` }, svg);
            box.append(wrap);
            exp.innerHTML = texts[k] + (k === 4 ? `<div class="chips" style="margin-top:8px">${words.map(wd => `<span class="wchip">${wd.text}<small>${wd.start.toFixed(2)}–${wd.end.toFixed(2)}</small></span>`).join("")}</div>` : "");
          };
          recompute();
          const st = LL.u.stepper(5, draw, { interval: 1400 });
          el.append(h("div", { class: "panel white" }, box), st, exp, h("div", { class: "ctl-row", style: { marginTop: "12px" } },
            slider({ label: "Attention noise", min: 0, max: 1, step: 0.05, value: noise, fmtv: v => v.toFixed(2), oninput: v => { noise = v; recompute(); draw(st.get()); } })));
        },
        code: ["lahja/backends/mlx_backend.py _align()", "mlx_whisper/timing.py dtw (followed, MIT)"],
      },
      {
        title: "What a pass returns",
        body: `<p>Each pass returns a list of words with start, end and a <strong>probability</strong>: the mean probability of the word's tokens, read from the logits of the same alignment forward pass. Punctuation that comes out as its own word is joined to the previous word, as in <code>transcribe()</code>. The I-03 check found these times and probabilities match <code>transcribe()</code> to within 0.02 s.</p>`,
        viz(el, { D }) {
          const words = LL.exampleWords(D, "msa");
          const t = h("table", { class: "tbl" });
          t.append(h("tr", null, h("th", null, "Word"), h("th", { class: "num" }, "Start (s)"), h("th", { class: "num" }, "End (s)"), h("th", { class: "num" }, "Duration"), h("th", { class: "num" }, "Probability")));
          words.forEach(w => t.append(h("tr", null, h("td", { class: "ar", dir: "rtl", style: { fontSize: "16px" } }, w.text), h("td", { class: "num" }, w.start.toFixed(2)), h("td", { class: "num" }, w.end.toFixed(2)), h("td", { class: "num" }, `${Math.round((w.end - w.start) * 1000)} ms`), h("td", { class: "num" }, w.prob.toFixed(2)))));
          el.append(t, h("div", { class: "note grey" }, h("span", { html: `<b>Approximate by nature.</b> Times are quantised to 20 ms and come from attention, not from a phonetic aligner. ${ar("منطقيا،")} is said to end at 35.83 s, inside the pause that the spectrogram shows from about 35.7 s. That is why the commit policy compares word <em>midpoints</em> with boundaries and tolerates a 0.3 s window (chapter 6), and why the evaluation uses forced-aligned reference times instead (MMS-300m aligner).` })));
        },
        code: ["lahja/words.py", "lahja/backends/mlx_backend.py", "eval/align.py"],
      },
    ],
    quiz: [
      { q: "Why does Lahja Live need word times at all, if it decodes without timestamp tokens?", options: ["Only for the dashboard clock", "The commit policy, buffer trimming, draft hold-back and latency measurement all use word start and end times", "Whisper requires them", "To compute CER"], answer: 1, why: "Midpoint rule, trim to last committed word, hide drafts near the buffer end, and latency per word all depend on times." },
      { q: "What went wrong in issue I-02?", options: ["The model forgot Arabic", "The converted checkpoint had no alignment heads, so times came from all heads of the last two layers and were silently wrong", "DTW ran backwards", "The heads were in the encoder"], answer: 1, why: "The converter now writes the six heads from <code>generation_config.json</code> into the weights, and the backend refuses to start if the loaded heads differ." },
      { q: "Which constraint does DTW enforce on the token-to-time path?", options: ["Each token gets the same duration", "The path is monotonic: it never goes back in time or back to an earlier token", "Tokens must align to silence", "The path must be a straight diagonal"], answer: 1, why: "Moves are right, down or diagonal only, so tokens stay in order in time, and the path collects the most attention (minimum −matrix cost)." },
      { q: "How is a word's probability computed?", options: ["The highest token probability in the word", "The mean of its tokens' probabilities from the alignment forward pass", "The VAD score", "1 − no_speech_prob"], answer: 1, why: "<code>float(np.mean(token_probs[i:j]))</code> over the word's tokens. The cleaner's confidence threshold compares against this number." },
    ],
  });
})();
