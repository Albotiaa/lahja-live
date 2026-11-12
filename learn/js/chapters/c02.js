// Chapter 2: sound to numbers (PCM frames, STFT, Mel filters, log-Mel spectrogram).
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, seg, clamp } = LL.u;

  // Decode the 8-bit spectrogram (time-major, 128 bins per frame).
  LL.melMatrix = D => {
    const m = D.audio.mel;
    const bin = atob(m.b64), q = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) q[i] = bin.charCodeAt(i);
    return { frames: m.frames, bins: m.bins, q, lo: m.lo, hi: m.hi, value: (t, b) => m.lo + (m.hi - m.lo) * q[t * m.bins + b] / 255 };
  };
  // White to deep blue colour ramp (one hue, matches the app).
  const ramp = v => {
    const stops = [[255, 255, 255], [219, 230, 254], [147, 180, 251], [37, 99, 235], [30, 58, 138], [10, 15, 31]];
    const x = clamp(v, 0, 1) * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(x)), f = x - i;
    return stops[i].map((c, k) => Math.round(c + (stops[i + 1][k] - c) * f));
  };
  LL.ramp = ramp;
  LL.drawMel = (canvas, M, { padTo } = {}) => {
    const W = padTo || M.frames;
    canvas.width = W; canvas.height = M.bins;
    const ctx = canvas.getContext("2d");
    const img = ctx.createImageData(W, M.bins);
    for (let t = 0; t < W; t++) for (let b = 0; b < M.bins; b++) {
      const v = t < M.frames ? M.q[t * M.bins + b] / 255 : 0;
      const [r, g, bb] = ramp(v);
      const k = ((M.bins - 1 - b) * W + t) * 4;
      img.data[k] = r; img.data[k + 1] = g; img.data[k + 2] = bb; img.data[k + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  };
  // Committed words of the MSA example with the engine's word times (session seconds).
  LL.exampleWords = (D, key = "msa") => D.streams.examples[key].passes.flatMap(p => p.commit);

  function waveCanvas(D, { hiFrom, hiTo } = {}) {
    const A = D.audio, env = A.envelope, n = env.length / 2;
    const c = h("canvas", { class: "spec", style: { height: "120px", background: "#fff", border: "1px solid #eaecf0" } });
    const draw = (from, to) => {
      const W = 1200, H = 240; c.width = W; c.height = H;
      const ctx = c.getContext("2d");
      ctx.clearRect(0, 0, W, H);
      if (from != null) {
        const x0 = (from - A.t0) / (A.t1 - A.t0) * W, x1 = (to - A.t0) / (A.t1 - A.t0) * W;
        ctx.fillStyle = "#eff4ff"; ctx.fillRect(x0, 0, Math.max(2, x1 - x0), H);
      }
      ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        const x = i / n * W;
        ctx.moveTo(x, H / 2 - env[2 * i + 1] * H * 0.9);
        ctx.lineTo(x, H / 2 - env[2 * i] * H * 0.9);
      }
      ctx.stroke();
    };
    draw(hiFrom, hiTo);
    c.redraw = draw;
    return c;
  }
  function wordAxis(D, words) {
    const A = D.audio;
    const ax = h("div", { style: { position: "relative", height: "34px", marginTop: "4px" } });
    words.forEach(w => {
      const l = (w.start - A.t0) / (A.t1 - A.t0) * 100, wd = (w.end - w.start) / (A.t1 - A.t0) * 100;
      ax.append(h("span", { class: "ar", dir: "rtl", style: { position: "absolute", left: l + "%", width: wd + "%", textAlign: "center", fontSize: "13px", color: "#344054", borderTop: "2px solid #93b4fb", paddingTop: "3px", whiteSpace: "nowrap", overflow: "visible" } }, w.text));
    });
    return ax;
  }
  function timeAxis(D) {
    const A = D.audio;
    const ax = h("div", { style: { position: "relative", height: "16px", fontSize: "11px", color: "#98a2b3", marginTop: "2px" } });
    for (let t = Math.ceil(A.t0); t <= A.t1; t++) ax.append(h("span", { style: { position: "absolute", left: `${(t - A.t0) / (A.t1 - A.t0) * 100}%`, transform: "translateX(-50%)" } }, `${t} s`));
    return ax;
  }

  LL.chapter({
    id: 2, short: "Sound to numbers", title: "Sound to numbers", minutes: 14,
    summary: "16 kHz PCM, 100 ms frames, windows, Mel filters and a real log-Mel spectrogram.",
    intro: "Whisper never hears sound. It reads a picture of sound: a log-Mel spectrogram. This chapter follows one real utterance from a dev session, from microphone samples to the 128 × 3000 grid the encoder sees.",
    sections: [
      {
        title: "Samples: 16,000 numbers per second",
        body: `<p>A microphone measures air pressure. The dashboard's AudioWorklet resamples whatever rate the browser runs at (often 44.1 or 48 kHz) to <strong>16 kHz</strong> by linear interpolation, converts each sample to a <strong>16-bit integer</strong> (−32,768 to 32,767), and sends a frame every <strong>100 ms</strong>: 1,600 samples × 2 bytes = <strong>3,200 bytes</strong>. The server rejects any other frame size (<code>FRAME_BYTES = 3200</code>).</p>
        <p>Below is a real utterance from the MSA dev session that the streaming runs replayed: ${ar("لم يبدُ لي ذلك منطقياً؛ بالتأكيد لم يكن عادلاً.")} (FLEURS, CC BY 4.0). Words are placed at the times the engine reported. Drag the slider to pick a 100 ms frame.</p>`,
        viz(el, { D }) {
          const A = D.audio;
          const wave = waveCanvas(D);
          const words = LL.exampleWords(D);
          const nums = h("div", { class: "codebox", style: { whiteSpace: "pre-wrap", maxHeight: "130px" } });
          const { wrap, svg } = svgBox(900, 150);
          const frameAt = A.frame.at;
          const drawFrame = () => {
            svg.innerHTML = "";
            const xs = A.frame.samples;
            const M = Math.max(...xs.map(Math.abs)) || 1;
            s("line", { x1: 0, x2: 900, y1: 75, y2: 75, stroke: "#eaecf0" }, svg);
            let d = "";
            xs.forEach((v, i) => { d += (i ? "L" : "M") + (i / xs.length * 900).toFixed(1) + " " + (75 - v / M * 68).toFixed(1); });
            s("path", { d, fill: "none", stroke: "#2563eb", "stroke-width": 1 }, svg);
            for (let k = 0; k <= 10; k++) s("text", { x: k * 90, y: 148, "font-size": 10, fill: "#98a2b3", "text-anchor": k === 0 ? "start" : k === 10 ? "end" : "middle", text: `${k * 10} ms` }, svg);
            nums.textContent = `frame at ${frameAt.toFixed(1)} s · 1,600 int16 samples · 3,200 bytes\n` + xs.slice(0, 96).join("  ") + "  …";
          };
          const pos = slider({ label: "Frame position", min: A.t0, max: A.t1 - 0.1, step: 0.1, value: frameAt, fmtv: v => v.toFixed(1) + " s", oninput: v => wave.redraw(v, v + 0.1) });
          wave.redraw(frameAt, frameAt + 0.1);
          el.append(h("div", { class: "panel white" }, wave, wordAxis(D, words), timeAxis(D)), h("div", { class: "ctl-row", style: { marginTop: "12px" } }, pos),
            h("div", { class: "panel", style: { marginTop: "12px" } }, h("div", { class: "muted small", style: { marginBottom: "6px" } }, `Zoom: the 100 ms frame at ${frameAt.toFixed(1)} s (stored in full; the slider above shows where any other frame sits)`), wrap, nums));
          drawFrame();
        },
        code: ["web/dashboard/pcm-worklet.js", "lahja/server.py (FRAME_BYTES)", "configs/default.yaml audio.frame_ms"],
      },
      {
        title: "Short windows and their frequencies",
        body: `<p>Speech changes fast, so Whisper analyses it in short overlapping slices: a <strong>25 ms window</strong> (400 samples, Hann-shaped) every <strong>10 ms</strong> (160 samples), which gives <strong>100 slices per second</strong>. A Fourier transform turns each slice into 201 frequency bins, 0 to 8 kHz in 40 Hz steps (8 kHz is the highest frequency 16 kHz sampling can represent).</p>
        <p>Move the window across the real frame. Vowels show strong low harmonics; fricatives such as ${ar("س")} and ${ar("ش")} put energy at high frequencies.</p>`,
        viz(el, { D }) {
          const xs = D.audio.frame.samples.map(v => v / 32768);
          const { wrap: wTop, svg: top } = svgBox(900, 110);
          const { wrap: wSpec, svg: spec } = svgBox(900, 200);
          const info = h("div", { class: "muted small" });
          const draw = off => {
            top.innerHTML = ""; spec.innerHTML = "";
            const M = Math.max(...xs.map(Math.abs)) || 1;
            let d = "";
            xs.forEach((v, i) => { d += (i ? "L" : "M") + (i / xs.length * 900).toFixed(1) + " " + (55 - v / M * 48).toFixed(1); });
            s("path", { d, fill: "none", stroke: "#98a2b3", "stroke-width": 1 }, top);
            for (let k = 0; k * 160 + 400 <= 1600; k++) s("rect", { x: k * 160 / 1600 * 900, y: 104, width: 400 / 1600 * 900, height: 3, fill: k * 160 === off ? "#2563eb" : "#dbe6fe", opacity: .9 }, top);
            const x0 = off / 1600 * 900, wpx = 400 / 1600 * 900;
            s("rect", { x: x0, y: 2, width: wpx, height: 100, fill: "#2563eb", opacity: .08, stroke: "#2563eb" }, top);
            let hd = "";
            for (let n = 0; n <= 400; n += 4) hd += (n ? "L" : "M") + (x0 + n / 400 * wpx).toFixed(1) + " " + (100 - (0.5 - 0.5 * Math.cos(2 * Math.PI * n / 400)) * 90).toFixed(1);
            s("path", { d: hd, fill: "none", stroke: "#2563eb", "stroke-dasharray": "3 3" }, top);
            // Power spectrum of the Hann-windowed slice (a plain DFT: 400 points, 201 bins).
            const seg = xs.slice(off, off + 400).map((v, n) => v * (0.5 - 0.5 * Math.cos(2 * Math.PI * n / 400)));
            const db = [];
            for (let k = 0; k <= 200; k++) {
              let re = 0, im = 0;
              for (let n = 0; n < 400; n++) { const a = 2 * Math.PI * k * n / 400; re += seg[n] * Math.cos(a); im -= seg[n] * Math.sin(a); }
              db.push(10 * Math.log10(re * re + im * im + 1e-10));
            }
            const mx = Math.max(...db), mn = mx - 80;
            db.forEach((v, k) => {
              const hh = clamp((v - mn) / (mx - mn), 0, 1) * 170;
              s("rect", { x: k / 201 * 900, y: 180 - hh, width: 900 / 201 - 0.6, height: hh, fill: "#2563eb", opacity: .85 }, spec);
            });
            [0, 2000, 4000, 6000, 8000].forEach(f => s("text", { x: f / 8000 * 896, y: 196, "font-size": 10.5, fill: "#98a2b3", "text-anchor": f === 0 ? "start" : f === 8000 ? "end" : "middle", text: `${f / 1000} kHz` }, spec));
            info.textContent = `Window starts ${off / 16} ms into the frame (hop ${off / 160}). Top: the 25 ms Hann window (dashed). Bottom: power per 40 Hz bin, in dB (top 80 dB shown).`;
          };
          const sl = slider({ label: "Window position", min: 0, max: 1200, step: 160, value: 480, fmtv: v => `${v / 16} ms`, oninput: draw });
          el.append(h("div", { class: "panel white" }, wTop, h("div", { class: "muted small", style: { margin: "2px 0 8px" } }, "Bars under the waveform: the overlapping 25 ms windows, one every 10 ms."), wSpec, info), h("div", { class: "ctl-row", style: { marginTop: "12px" } }, sl));
          draw(480);
        },
        code: ["mlx_whisper/audio.py (N_FFT = 400, HOP_LENGTH = 160)"],
      },
      {
        title: "Mel filters: hearing like a human",
        body: `<p>Human hearing separates low pitches finely and high pitches coarsely. The <strong>Mel scale</strong> copies that: Whisper sums the 201 bins into <strong>128 triangular filters</strong>, narrow at low frequencies, wide at high ones (large-v3 and turbo use 128; earlier Whisper models used 80). Then it takes the <strong>log10</strong> of each filter's energy, because loudness is perceived roughly logarithmically.</p>
        <p>Slide the frequency to see which filter responds and how wide it is. The filter edges below are read from the exact filterbank file the backend loads (<code>mel_filters.npz</code>).</p>`,
        viz(el, { D }) {
          const bands = D.audio.mel_bands_hz;
          const { wrap, svg } = svgBox(900, 170);
          const info = h("div", { class: "explain" });
          const draw = f => {
            svg.innerHTML = "";
            const X = hz => hz / 8000 * 896 + 2;
            bands.forEach(([lo, pk, hi], k) => {
              const on = f >= lo && f <= hi;
              s("path", { d: `M${X(lo)} 140 L${X(pk)} 20 L${X(hi)} 140`, fill: on ? "rgba(37,99,235,.16)" : "none", stroke: on ? "#2563eb" : "#c7d4f5", "stroke-width": on ? 1.6 : .7 }, svg);
            });
            s("line", { x1: X(f), x2: X(f), y1: 10, y2: 146, stroke: "#dc2626", "stroke-dasharray": "3 3" }, svg);
            [0, 1000, 2000, 4000, 6000, 8000].forEach(hz => s("text", { x: X(hz), y: 162, "font-size": 10.5, fill: "#98a2b3", "text-anchor": hz === 0 ? "start" : hz === 8000 ? "end" : "middle", text: `${hz / 1000} kHz` }, svg));
            const hits = bands.map((b, k) => [k, ...b]).filter(([, lo, , hi]) => f >= lo && f <= hi);
            const k = hits.length ? hits[0] : null;
            info.innerHTML = k ? `At <b>${f} Hz</b> filters ${hits.map(x => x[0]).join(" and ")} respond. Filter ${k[0]} spans ${k[1]}–${k[3]} Hz (<b>${k[3] - k[1]} Hz wide</b>). Below 1 kHz every filter is about 47 Hz wide (the Mel scale is linear there); near 7 kHz a filter is over 300 Hz wide.` : "";
          };
          const sl = slider({ label: "Frequency", min: 40, max: 7960, step: 20, value: 1000, fmtv: v => `${v} Hz`, oninput: draw });
          el.append(h("div", { class: "panel white" }, wrap), h("div", { class: "ctl-row", style: { marginTop: "12px" } }, sl), info,
            h("div", { class: "codebox", style: { marginTop: "12px" } }, "mel  = power_spectrum @ filters.T          # (frames, 128)\nlog  = log10(max(mel, 1e-10))\nlog  = max(log, log.max() - 8.0)           # keep the top 8 decades (80 dB)\nfeat = (log + 4.0) / 4.0                   # roughly into [-1, 1]"));
          draw(1000);
        },
        code: ["mlx_whisper/audio.py log_mel_spectrogram", "learn/tools/build_audio.py"],
      },
      {
        title: "The picture Whisper reads",
        body: `<p>Stack the 128 log-Mel values of every 10 ms slice side by side and you get the spectrogram below: time left to right, low frequencies at the bottom, darker means more energy. It was computed with numpy from the session audio, with the same window, hop, filters and log steps as <code>mlx_whisper</code>. Words sit at the times the engine reported for them.</p>
        <p>Now the important part: Whisper's encoder <strong>always takes 30 seconds</strong>, 3,000 slices. A shorter buffer is padded. Switch to “What the encoder sees” to see how much of the input is padding for this 7 s buffer.</p>`,
        viz(el, { D }) {
          const M = LL.melMatrix(D);
          const cv = h("canvas", { class: "spec", style: { height: "220px" } });
          const words = LL.exampleWords(D);
          const axisW = wordAxis(D, words), axisT = timeAxis(D);
          const readout = h("div", { class: "muted small", style: { marginTop: "6px", minHeight: "18px" } }, "Hover the spectrogram to read a value.");
          const note = h("div", { class: "explain" });
          let mode = "utt";
          const draw = () => {
            LL.drawMel(cv, M, mode === "pad" ? { padTo: 3000 } : {});
            axisW.classList.toggle("hidden", mode === "pad");
            axisT.classList.toggle("hidden", mode === "pad");
            note.innerHTML = mode === "pad"
              ? `<b>3,000 slices × 128 bins.</b> The real audio is the ${M.frames} slices on the left (${(M.frames / 100).toFixed(1)} s); everything else is padding. The encoder's cost is the same for a 1 s buffer and a 15 s buffer, which is why one decoding pass costs about 0.4 s even for very short audio (chapter 4).`
              : `<b>${M.frames} slices × 128 bins</b> (${(M.frames / 100).toFixed(2)} s at 100 slices per second). Dark vertical bands are syllables; the pale gap around 35.7–35.9 s is the short pause at the semicolon, before ${ar("بالتاكيد")}. Notice the horizontal stripes in vowels: the harmonics of the voice.`;
          };
          cv.addEventListener("mousemove", e => {
            const r = cv.getBoundingClientRect();
            const t = Math.floor((e.clientX - r.left) / r.width * cv.width), b = M.bins - 1 - Math.floor((e.clientY - r.top) / r.height * M.bins);
            if (t >= M.frames || t < 0) { readout.textContent = "Padding (no audio): the minimum value."; return; }
            const band = D.audio.mel_bands_hz[clamp(b, 0, 127)];
            readout.textContent = `t = ${(D.audio.t0 + t / 100).toFixed(2)} s · Mel bin ${b} (peak ${band[1]} Hz) · value ${M.value(t, b).toFixed(2)}`;
          });
          el.append(seg([["utt", "This utterance"], ["pad", "What the encoder sees (30 s)"]], "utt", v => { mode = v; draw(); }),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, cv, axisW, axisT, readout), note,
            h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#fff", border: "1px solid #d0d5dd" } }), "low energy"), h("span", null, h("i", { style: { background: "#2563eb" } }), "medium"), h("span", null, h("i", { style: { background: "#0a0f1f" } }), "high")));
          draw();
        },
        code: ["lahja/backends/mlx_backend.py decode()", "learn/tools/build_audio.py"],
      },
    ],
    quiz: [
      { q: "How many bytes does one audio frame from the dashboard carry?", options: ["1,600", "3,200", "16,000", "48,000"], answer: 1, why: "100 ms at 16 kHz is 1,600 samples, and each 16-bit sample is 2 bytes: 3,200 bytes. The server closes the socket (code 4400) on any other size." },
      { q: "Whisper computes features from 25 ms windows every 10 ms. How many feature slices cover 30 s?", options: ["300", "1,500", "3,000", "30,000"], answer: 2, why: "100 slices per second × 30 s = 3,000 (<code>N_FRAMES</code>). After the encoder's two convolutions (the second with stride 2) that becomes 1,500 positions, 20 ms each." },
      { q: "Why use Mel filters instead of the 201 raw frequency bins?", options: ["They remove background noise", "They match human hearing: fine resolution at low frequencies, coarse at high, and fewer numbers (128)", "They make the audio louder", "They convert Arabic to phonemes"], answer: 1, why: "Triangular filters spaced on the Mel scale are narrow at low frequencies and wide at high frequencies. Whisper large-v3 and turbo use 128 of them." },
      { q: "A streamer's buffer holds 3 s of speech. How long is the input Whisper's encoder processes?", options: ["3 s", "3.5 s", "15 s", "30 s, mostly padding"], answer: 3, why: "Every input is padded or trimmed to 30 s (480,000 samples, 3,000 slices). That is why the encoder costs the same for any buffer length and dominates a pass." },
    ],
  });
})();
