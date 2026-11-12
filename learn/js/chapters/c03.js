// Chapter 3: voice activity detection (Silero, hysteresis, utterance cuts).
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, rng, pct } = LL.u;

  const WIN_S = 512 / 16000;   // Silero v5 scores 512-sample windows: 32 ms
  // A simulated speech-probability trace (Silero itself is a neural network the
  // app does not run). Segments are labelled so the trade-off can be scored.
  function makeTrace() {
    const R = rng(4312), out = [];
    const add = (sec, kind, f) => { const n = Math.round(sec / WIN_S); for (let i = 0; i < n; i++) out.push({ kind, p: Math.max(0, Math.min(1, f(i, n))) }); };
    add(1.0, "tone", () => 0.03 + R() * 0.05);
    add(2.2, "speech", (i) => (i % 9 === 8 ? 0.35 + R() * 0.1 : 0.86 + R() * 0.12));
    add(0.3, "pause", () => 0.06 + R() * 0.08);
    add(2.4, "speech", (i, n) => (i > n - 8 ? 0.42 + R() * 0.18 : i % 11 === 10 ? 0.3 + R() * 0.1 : 0.82 + R() * 0.15));
    add(1.0, "pause", () => 0.04 + R() * 0.08);
    add(1.5, "quiet", () => 0.45 + R() * 0.2);
    add(1.0, "pause", () => 0.04 + R() * 0.06);
    add(4.5, "music", (i) => (i % 60 === 25 ? 0.6 + R() * 0.1 : 0.15 + 0.08 * Math.sin(i / 4) + R() * 0.14));
    add(1.6, "tone", () => 0.02 + R() * 0.05);
    return out;
  }
  // lahja/engine/vad.py SileroVAD.process, window by window.
  function runVad(trace, thr, minSilenceMs, padMs) {
    const neg = Math.max(0, thr - 0.15), minSil = minSilenceMs / 1000, pad = padMs / 1000;
    let inSpeech = false, silence = 0, start = 0;
    const utts = [];
    trace.forEach((w, i) => {
      const t0 = i * WIN_S, consumed = (i + 1) * WIN_S;
      if (!inSpeech) {
        if (w.p >= thr) { inSpeech = true; silence = 0; start = Math.max(0, t0 - pad); }
      } else if (w.p < neg) {
        silence += WIN_S;
        if (silence >= minSil - 1e-9) { inSpeech = false; utts.push([start, Math.min(consumed - silence + pad, consumed)]); silence = 0; }
      } else silence = 0;
    });
    if (inSpeech) utts.push([start, trace.length * WIN_S]);
    return utts;
  }
  function score(trace, utts) {
    const covered = i => utts.some(([a, b]) => (i + 0.5) * WIN_S >= a && (i + 0.5) * WIN_S <= b);
    let sp = 0, spIn = 0, mu = 0, muIn = 0, qu = 0, quIn = 0;
    trace.forEach((w, i) => {
      if (w.kind === "speech" || w.kind === "quiet") { sp++; if (covered(i)) spIn++; }
      if (w.kind === "quiet") { qu++; if (covered(i)) quIn++; }
      if (w.kind === "music") { mu++; if (covered(i)) muIn++; }
    });
    const kindAt = t => trace[Math.min(trace.length - 1, Math.floor(t / WIN_S))].kind;
    const music = utts.filter(([a, b]) => { for (let t = a; t < b; t += WIN_S) if (kindAt(t) === "music") return true; return false; }).length;
    return { kept: spIn / sp, music, musicShare: muIn / mu, musicSec: muIn * WIN_S, quiet: quIn / qu > 0.5 };
  }
  const COLORS = { speech: "#dbe6fe", quiet: "#e0e7ff", music: "#fde7c8", pause: "#f2f4f7", tone: "#f2f4f7" };

  LL.chapter({
    id: 3, short: "VAD", title: "Voice activity detection", minutes: 13,
    summary: "Silero scores every 32 ms; hysteresis turns scores into utterances; thresholds trade music against quiet speech.",
    intro: "Whisper should only ever see speech. Silence and music are where it invents text. The voice activity detector (VAD) decides where speech starts and ends, and each decision changes what reaches the screen.",
    sections: [
      {
        title: "A speech score every 32 ms",
        body: `<p>Lahja Live uses <strong>Silero VAD v5</strong>, a small neural network. It reads <strong>512-sample windows</strong> (32 ms at 16 kHz) and outputs a probability that the window contains speech. The server feeds it the 100 ms frames as they arrive; leftover samples wait for the next frame.</p>
        <p>Below: the real utterance from chapter 2 cut into 32 ms windows, shaded by their loudness. Loudness is only a stand-in here (the app does not run Silero): a network is needed precisely because loud music is not speech and quiet speech is still speech.</p>`,
        viz(el, { D }) {
          const db = D.audio.vad_rms_db;
          const { wrap, svg } = svgBox(900, 90);
          const w = 900 / db.length;
          db.forEach((v, i) => {
            const f = Math.max(0, Math.min(1, (v + 70) / 55));
            s("rect", { x: i * w, y: 70 - f * 60, width: Math.max(1, w - 0.6), height: f * 60 + 2, fill: f > 0.45 ? "#2563eb" : "#c7d4f5" }, svg);
          });
          s("text", { x: 0, y: 86, "font-size": 10.5, fill: "#98a2b3", text: `${D.audio.t0} s` }, svg);
          s("text", { x: 900, y: 86, "font-size": 10.5, fill: "#98a2b3", "text-anchor": "end", text: `${D.audio.t1} s · ${db.length} windows of 32 ms` }, svg);
          el.append(h("div", { class: "panel white" }, wrap), h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), "loud window"), h("span", null, h("i", { style: { background: "#c7d4f5" } }), "quiet window")));
        },
        code: ["lahja/engine/vad.py"],
      },
      {
        title: "From scores to utterances: hysteresis",
        body: `<p>A single threshold would flicker on and off. The VAD uses <strong>hysteresis</strong>: speech <em>starts</em> when a score reaches the threshold (0.5), but only <em>ends</em> after <strong>500 ms</strong> of scores below a lower threshold (0.5 − 0.15 = 0.35). On a start, <strong>200 ms</strong> of audio before it is kept (pre-roll) so the first syllable is not cut.</p>
        <p>Play with the three settings on a simulated trace with speech, a short pause, a quiet speaker, and music. Blue bars are the utterances the stream manager would decode.</p>`,
        viz(el) {
          const trace = makeTrace();
          const T = trace.length * WIN_S;
          const { wrap, svg } = svgBox(900, 250);
          const stats = h("div", { class: "stat-row", style: { marginTop: "12px" } });
          const cfg = { thr: 0.5, sil: 500, pad: 200 };
          const X = t => t / T * 900;
          const draw = () => {
            svg.innerHTML = "";
            let k0 = 0;
            for (let i = 1; i <= trace.length; i++) {
              if (i === trace.length || trace[i].kind !== trace[k0].kind) {
                s("rect", { x: X(k0 * WIN_S), y: 6, width: X((i - k0) * WIN_S), height: 16, fill: COLORS[trace[k0].kind], rx: 3 }, svg);
                s("text", { x: X(((k0 + i) / 2) * WIN_S), y: 18, "font-size": 10, "text-anchor": "middle", fill: "#667085", text: { speech: "speech", quiet: "quiet speech", music: "music", pause: "pause", tone: "room tone" }[trace[k0].kind] }, svg);
                k0 = i;
              }
            }
            const Y = p => 170 - p * 130;
            s("line", { x1: 0, x2: 900, y1: Y(cfg.thr), y2: Y(cfg.thr), stroke: "#2563eb", "stroke-dasharray": "5 4" }, svg);
            s("text", { x: 896, y: Y(cfg.thr) - 4, "text-anchor": "end", "font-size": 10.5, fill: "#2563eb", text: `start ≥ ${cfg.thr.toFixed(2)}` }, svg);
            s("line", { x1: 0, x2: 900, y1: Y(Math.max(0, cfg.thr - 0.15)), y2: Y(Math.max(0, cfg.thr - 0.15)), stroke: "#98a2b3", "stroke-dasharray": "3 4" }, svg);
            s("text", { x: 896, y: Y(Math.max(0, cfg.thr - 0.15)) + 12, "text-anchor": "end", "font-size": 10.5, fill: "#667085", text: `end < ${Math.max(0, cfg.thr - 0.15).toFixed(2)} for ${cfg.sil} ms` }, svg);
            let d = "";
            trace.forEach((w, i) => { d += (i ? "L" : "M") + X((i + 0.5) * WIN_S).toFixed(1) + " " + Y(w.p).toFixed(1); });
            s("path", { d, fill: "none", stroke: "#0a0f1f", "stroke-width": 1.1 }, svg);
            const utts = runVad(trace, cfg.thr, cfg.sil, cfg.pad);
            utts.forEach(([a, b], i) => {
              s("rect", { x: X(a), y: 190, width: Math.max(2, X(b - a)), height: 22, rx: 5, fill: "#2563eb" }, svg);
              s("text", { x: X((a + b) / 2), y: 205, "text-anchor": "middle", "font-size": 10.5, fill: "#fff", text: `utt ${i + 1}` }, svg);
            });
            for (let t = 0; t <= T; t += 2) s("text", { x: X(t), y: 240, "font-size": 10, fill: "#98a2b3", "text-anchor": t === 0 ? "start" : "middle", text: `${t} s` }, svg);
            const sc = score(trace, utts);
            stats.innerHTML = "";
            [["Utterances", utts.length], ["Speech windows kept", pct(sc.kept, 0)], ["Music sent to Whisper", `${sc.musicSec.toFixed(1)} of 4.5 s`], ["Quiet speaker caught", sc.quiet ? "yes" : "no"]].forEach(([k, v]) => stats.append(h("div", { class: "stat" }, h("span", null, k), h("b", null, v))));
          };
          el.append(h("div", { class: "panel white" }, wrap), stats, h("div", { class: "ctl-row", style: { marginTop: "14px" } },
            slider({ label: "Threshold", min: 0.1, max: 0.9, step: 0.05, value: 0.5, fmtv: v => v.toFixed(2), oninput: v => { cfg.thr = v; draw(); } }),
            slider({ label: "min_silence_ms", min: 100, max: 1500, step: 50, value: 500, fmtv: v => `${v} ms`, oninput: v => { cfg.sil = v; draw(); } }),
            slider({ label: "speech_pad_ms", min: 0, max: 500, step: 50, value: 200, fmtv: v => `${v} ms`, oninput: v => { cfg.pad = v; draw(); } })),
            h("div", { class: "note grey" }, h("span", { html: "<b>Try this.</b> At 0.5 two short music peaks still open utterances. Lower the threshold to 0.3: the low end-threshold (0.15) keeps the utterance open and almost all the music is sent to Whisper. Raise it to 0.7: no music gets through, but the quiet speaker disappears. Shorten min_silence to 200 ms: the 300 ms pause now splits the first sentence in two." })));
          draw();
        },
        code: ["lahja/engine/vad.py SileroVAD.process", "configs/default.yaml vad.*"],
      },
      {
        title: "What happens at each cut (real timeline)",
        body: `<p>The stream manager turns VAD events into decoding jobs. During speech the growing buffer gets a <strong>partial</strong> pass every 0.5 s. When speech ends, the utterance is closed and decoded once more as a <strong>final</strong>, and all its words are committed. After <strong>3 s</strong> without speech the overlay is cleared.</p>
        <p>This is the real message log of the MSA dev session (run <code>stream-dev-h0</code>), 29 to 51 s. Step through it. Notice the long sentence starting at 40 s: a pause inside it was longer than 500 ms, so the VAD cut it into two utterances.</p>`,
        viz(el, { D }) {
          const TL = D.streams.timeline_msa;
          const ev = TL.events;
          const t0 = 29, t1 = 51;
          const { wrap, svg } = svgBox(900, 170);
          const X = t => (t - t0) / (t1 - t0) * 900;
          const strip = h("div", { class: "caption-strip", style: { minHeight: "2.2em", marginTop: "10px" } });
          const exp = h("div", { class: "explain" });
          const draw = k => {
            svg.innerHTML = "";
            TL.clips.forEach(c => {
              const a = Math.max(c.start, t0), b = Math.min(c.end, t1);
              s("rect", { x: X(a), y: 8, width: X(b) - X(a), height: 18, rx: 4, fill: "#f2f4f7" }, svg);
              s("text", { x: (X(a) + X(b)) / 2, y: 21, "text-anchor": "middle", "font-size": 10, fill: "#667085", text: "clip " + c.id.split("-").pop() }, svg);
            });
            ev.forEach((e, i) => {
              const x = X(e.t), on = i <= k;
              if (e.type === "clear") { s("rect", { x: x - 1.5, y: 40, width: 3, height: 90, fill: on ? "#98a2b3" : "#eaecf0" }, svg); s("text", { x, y: 146, "font-size": 9.5, "text-anchor": "middle", fill: "#98a2b3", text: "clear" }, svg); return; }
              const fin = e.kind === "final";
              s("rect", { x: x - (fin ? 2 : 1.2), y: fin ? 40 : 70, width: fin ? 4 : 2.4, height: fin ? 90 : 60, rx: 1, fill: on ? (fin ? "#1e3a8a" : "#2563eb") : "#dbe6fe" }, svg);
            });
            s("rect", { x: X(ev[k].t) - 7, y: 34, width: 14, height: 102, rx: 4, fill: "none", stroke: "#dc2626" }, svg);
            for (let t = t0; t <= t1; t += 2) s("text", { x: X(t), y: 164, "font-size": 10, fill: "#98a2b3", "text-anchor": "middle", text: `${t}` }, svg);
            // What the overlay shows after message k (since the last clear).
            let words = [], drafts = [];
            for (let i = 0; i <= k; i++) {
              const e = ev[i];
              if (e.type === "clear") { words = []; drafts = []; continue; }
              words = words.concat(e.commit); drafts = e.drafts;
            }
            strip.innerHTML = words.map(w => `<span class="w">${w}</span>`).join(" ") + " " + drafts.map(w => `<span class="w draft">${w}</span>`).join(" ");
            const e = ev[k];
            exp.innerHTML = e.type === "clear"
              ? `<b>${e.t.toFixed(2)} s · clear.</b> No speech for 3 s since the last utterance ended, so <code>should_clear()</code> fires once and every overlay empties its lines.`
              : e.kind === "final"
                ? `<b>${e.t.toFixed(2)} s · final.</b> The VAD saw 500 ms of silence, the utterance (audio up to ${e.audio_end.toFixed(2)} s) was decoded in full once more, and <code>policy.flush()</code> committed everything left: ${e.commit.length ? ar(e.commit.join(" ")) : "nothing new"}.`
                : `<b>${e.t.toFixed(2)} s · partial pass ${e.seq}.</b> The buffer up to ${e.audio_end.toFixed(2)} s was decoded. Newly committed: ${e.commit.length ? ar(e.commit.join(" ")) : "none"}; drafts: ${e.drafts.length ? ar(e.drafts.join(" ")) : "none"}.`;
          };
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), "partial pass"), h("span", null, h("i", { style: { background: "#1e3a8a" } }), "final (utterance closed)"), h("span", null, h("i", { style: { background: "#98a2b3" } }), "clear"), h("span", null, h("i", { style: { background: "#f2f4f7" } }), "test clip in the session")), strip),
            LL.u.stepper(ev.length, draw, { interval: 700, label: i => `Message ${i + 1} of ${ev.length} · t = ${ev[i].t.toFixed(2)} s` }), exp);
        },
        after: `<p>Edge cases in <code>stream_manager.py</code>: an utterance shorter than <code>min_audio_s</code> (0.3 s) is not decoded (Whisper would see 30 s of padding); an empty final simply commits the drafts the viewer already saw. A buffer is never allowed to reach Whisper's 30 s window: at 28 s it is closed as a final (<code>SAFETY_FLUSH_S</code>). At most 8 closed utterances wait per stream; beyond that the oldest is dropped and counted.</p>`,
        code: ["lahja/engine/stream_manager.py push(), next_job(), should_clear()", "eval/stream_eval.py"],
      },
      {
        title: "The threshold trade-off",
        body: `<p>Every VAD setting trades two failures. Too permissive, and music or game audio opens utterances that Whisper turns into text. Too strict, and quiet or breathy speech never reaches the recogniser. The sweep below runs the same simulated trace at every threshold.</p>`,
        viz(el, { D }) {
          const trace = makeTrace();
          const thr = []; for (let t = 0.1; t <= 0.901; t += 0.05) thr.push(+t.toFixed(2));
          const rows = thr.map(t => ({ t, ...score(trace, runVad(trace, t, 500, 200)) }));
          const { wrap, svg } = svgBox(900, 230);
          const X = t => 40 + (t - 0.1) / 0.8 * 820, Y = v => 190 - v * 160;
          for (let g = 0; g <= 4; g++) { s("line", { x1: 40, x2: 860, y1: Y(g / 4), y2: Y(g / 4), stroke: "#eaecf0" }, svg); s("text", { x: 34, y: Y(g / 4) + 4, "text-anchor": "end", "font-size": 10.5, fill: "#98a2b3", text: `${g * 25}%` }, svg); }
          let d1 = "", d2 = "";
          rows.forEach((r, i) => { d1 += (i ? "L" : "M") + X(r.t) + " " + Y(r.kept); d2 += (i ? "L" : "M") + X(r.t) + " " + Y(r.musicShare); });
          s("path", { d: d1, fill: "none", stroke: "#2563eb", "stroke-width": 2.5 }, svg);
          s("path", { d: d2, fill: "none", stroke: "#b45309", "stroke-width": 2.5, "stroke-dasharray": "6 4" }, svg);
          rows.forEach(r => { s("circle", { cx: X(r.t), cy: Y(r.kept), r: 3, fill: "#2563eb" }, svg); s("circle", { cx: X(r.t), cy: Y(r.musicShare), r: 3, fill: "#b45309" }, svg); });
          [0.1, 0.3, 0.5, 0.7, 0.9].forEach(t => s("text", { x: X(t), y: 212, "text-anchor": "middle", "font-size": 10.5, fill: "#667085", text: t.toFixed(1) }, svg));
          s("line", { x1: X(0.5), x2: X(0.5), y1: 20, y2: 192, stroke: "#0a0f1f", "stroke-dasharray": "3 3" }, svg);
          s("text", { x: X(0.5) + 4, y: 28, "font-size": 10.5, fill: "#0a0f1f", text: "Lahja Live default 0.5" }, svg);
          s("text", { x: 450, y: 228, "text-anchor": "middle", "font-size": 11, fill: "#667085", text: "VAD threshold" }, svg);
          const ph = D.results.phantom;
          const VS = D.results.vad_sweep;
          let real = null;
          if (VS) {
            const t = h("table", { class: "tbl" });
            t.append(h("tr", null, h("th", null, "Silero threshold"), h("th", { class: "num" }, "Music triggers / h"), h("th", { class: "num" }, "Noise triggers / h"), h("th", { class: "num" }, "Room tone / h"), h("th", { class: "num" }, "Speech kept"), h("th", { class: "num" }, "Utterances missed")));
            VS.rows.forEach(r => t.append(h("tr", { class: r.threshold === 0.5 ? "sel" : "" }, h("td", null, r.threshold.toFixed(1) + (r.threshold === 0.5 ? " (kept)" : "")), h("td", { class: "num" }, r.triggers_per_hour.music.toFixed(1)), h("td", { class: "num" }, r.triggers_per_hour.noise.toFixed(1)), h("td", { class: "num" }, r.triggers_per_hour.roomtone.toFixed(1)), h("td", { class: "num" }, pct(r.speech_kept, 1)), h("td", { class: "num" }, `${r.utterances_missed} of ${r.utterances}`))));
            real = h("div", { class: "panel white", style: { marginTop: "12px" } }, h("div", { style: { fontWeight: 600, marginBottom: "6px" } }, "The real sweep (results/tables/vad_sweep.json, dev data only)"), t,
              h("p", { class: "small muted", style: { marginTop: "8px" } }, "Real Silero, no decoding: detections per hour on the 1 h non-speech tuning half, and the share of reference speech kept in six dev sessions (clips include their own leading and trailing silence, so 100% is not reachable). Raising the threshold to 0.8 still leaves about 24 music detections per hour while losing more speech, so protocol C16 keeps 0.5 and leaves music to the cleaner."));
          }
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), "speech windows kept"), h("span", null, h("i", { style: { background: "#b45309" } }), "share of the music sent to Whisper"), h("span", null, "simulated trace, min_silence 500 ms, pad 200 ms"))), real,
            h("div", { class: "note" }, h("span", { html: `<b>What the real runs show.</b> In the phantom test on the 1 h non-speech tuning half (noise, instrumental music, room tone), every one of the ${ph.events} phantom captions came from <b>music</b> (${Object.entries(ph.by_kind).map(([k, v]) => `${k}: ${v}`).join(", ")}); noise and room tone produced none. So at 0.5 the VAD lets some music through, and the cleaner has to catch what Whisper writes (chapter 7).` })),
            h("div", { class: "note grey" }, h("span", { html: "<b>Two thresholds in the project.</b> The live system uses 0.5 (<code>configs/default.yaml</code>). Segmenting own recordings for correction uses a permissive 0.3 with 300 ms padding (protocol, “Own recordings”), because there losing speech is worse than an extra segment that a person checks by listening. Behind the VAD, Whisper's own no-speech gate drops a pass when no_speech_prob &gt; 0.6 and avg_logprob &lt; −1.0." })));
        },
        code: ["configs/default.yaml vad.threshold", "docs/EVAL_PROTOCOL.md (Own recordings)", "lahja/backends/mlx_backend.py (no-speech gate)"],
      },
    ],
    quiz: [
      { q: "Silero VAD scores audio in windows of what length?", options: ["10 ms", "32 ms (512 samples)", "100 ms (one frame)", "500 ms"], answer: 1, why: "Silero v5 takes 512-sample windows at 16 kHz, 32 ms each. The 100 ms network frames are split into windows; leftovers wait for the next frame." },
      { q: "With the default settings, when does an utterance end?", options: ["As soon as one window scores below 0.5", "After 500 ms of windows scoring below 0.35", "After 3 s of silence", "After 15 s of audio"], answer: 1, why: "Hysteresis: start at ≥ 0.5, end after <code>min_silence_ms</code> = 500 ms below <code>threshold − 0.15</code> = 0.35. The 3 s figure is when the overlay is cleared, not when the utterance ends." },
      { q: "Why keep 200 ms of audio before the detected start?", options: ["To give the decoder context about the previous utterance", "So the first syllable, which scores low while it builds up, is not cut off", "To measure latency", "Because Silero needs it to reset"], answer: 1, why: "<code>speech_pad_ms</code> = 200: the buffer starts 200 ms before the first window that crossed the threshold, taken from a 3 s history ring." },
      { q: "You lower the VAD threshold from 0.5 to 0.3. What is the main risk?", options: ["Quiet speech is lost", "Music and game audio open utterances that Whisper may turn into phantom captions", "Latency doubles", "The 30 s window overflows"], answer: 1, why: "A permissive VAD passes more non-speech. In the tuning run all phantom captions already came from music at 0.5." },
      { q: "In the real session, why did the sentence that starts at 40 s produce two finals?", options: ["The buffer passed 15 s", "A pause inside the sentence lasted longer than 500 ms, so the VAD closed the utterance", "A decode error", "The loop guard fired"], answer: 1, why: "Any silence over <code>min_silence_ms</code> ends the utterance; the rest of the sentence becomes a new utterance with a fresh buffer." },
    ],
  });
})();
