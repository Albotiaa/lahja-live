// Chapter 1: the problem and the product.
(() => {
  "use strict";
  const { h, s, svgBox, ar, fitLines, isLatin } = LL.u;

  // A redrawn TikTok phone with the overlay's caption band (web/overlay/overlay.js
  // rules: newest words fill two lines of at most 42 characters, drafts at 60%).
  LL.phone = function phone({ comments = true, muted = true } = {}) {
    const box = h("div", { class: "ov-box empty" }, h("div", { class: "ov-line" }), h("div", { class: "ov-line" }));
    const band = h("div", { class: "ov-band preset-boxed pos-middle" }, box);
    const screen = h("div", { class: "screen" },
      h("div", { class: "mtop" }, h("span", { class: "who" }, h("i"), "أبو فهد"), h("span", { class: "live" }, "LIVE"), h("span", null, "12.4K")),
      muted ? h("span", { class: "muted-ic" }, "Sound off") : null,
      h("div", { class: "person" }), band,
      comments ? h("div", { class: "comments" }, h("p", null, h("i"), "كمل كمل"), h("p", null, h("i"), "وش اسم اللعبة؟"), h("p", null, h("i"), "هههه والله صادق"), h("div", { class: "inp" }, "أضف تعليقًا...")) : null);
    const el = h("div", { class: "phone" }, screen);
    el.set = (words, { maxChars = 42, preset, size, position } = {}) => {
      if (preset || position) band.className = `ov-band preset-${preset || el._preset || "boxed"} pos-${position || el._pos || "middle"}`;
      if (preset) el._preset = preset;
      if (position) el._pos = position;
      if (size != null) band.style.setProperty("--size", size);
      const lines = fitLines(words, maxChars, 2);
      const newest = words[words.length - 1];
      [...box.children].forEach((line, i) => {
        line.textContent = "";
        let run = null;
        (lines[i] || []).forEach(w => {
          const sp = h("span", { class: "ow" + (w.draft ? " draft" : "") + (w === newest ? " current" : "") }, w.text);
          if (w.latin ?? isLatin(w.text)) {
            if (!run) { run = h("span", { class: "ltr", dir: "ltr" }); if (line.childNodes.length) line.append(" "); line.append(run); } else run.append(" ");
            run.append(sp);
          } else { run = null; if (line.childNodes.length) line.append(" "); line.append(sp); }
        });
      });
      box.classList.toggle("empty", words.length === 0);
    };
    el.style.setProperty("container-type", "normal");
    return el;
  };

  const DEMO = "والله اليوم بنختم القيم مع الشباب، لا تروحون".split(" ");

  LL.chapter({
    id: 1, short: "The product", title: "The problem and the product", minutes: 12,
    summary: "Muted viewers, one overlay link, one-screen dashboard, and the requirements you are judged on.",
    intro: "TikTok LIVE has no captions. Lahja Live adds them by putting the words into the video picture itself. This chapter shows who that is for, how a streamer sets it up, and which requirements the project promised.",
    sections: [
      {
        title: "A muted viewer scrolls past",
        body: `<p>Most viewers watch on a phone, often with the sound off. TikTok captions <em>uploaded</em> videos, but generates no captions for <strong>LIVE</strong>, and viewers cannot add any in the app. So a muted viewer who lands on an Arabic stream sees someone talking, cannot follow, and scrolls on.</p>
        <p>The report names three groups who lose out: the <strong>muted scroller</strong>, <strong>deaf and hard-of-hearing</strong> viewers (live captions are a WCAG 2.1 AA requirement, success criterion 1.2.4), and viewers who speak <strong>another dialect</strong>. Streamers are the customers, because only the streamer can put captions into the stream.</p>`,
        viz(el) {
          const ph = LL.phone();
          const info = h("div", { class: "explain" });
          let timer = null;
          const play = on => {
            clearInterval(timer);
            if (!on) { ph.set([]); info.innerHTML = "<b>No overlay.</b> The viewer sees a face and the comment feed, nothing else. Swipe."; return; }
            let k = 0, words = [];
            timer = setInterval(() => {
              // Each tick: the previous draft is committed and the next word appears as a draft (lighter).
              words = DEMO.slice(0, k).map(t => ({ text: t })).concat(k < DEMO.length ? [{ text: DEMO[k], draft: true }] : []);
              ph.set(words);
              k++;
              if (k > DEMO.length) { clearInterval(timer); }
            }, 650);
            info.innerHTML = `<b>Overlay on.</b> Words arrive about a second after they are spoken, newest at the end of the second line. Lighter words are <em>drafts</em> that may still change; solid words are <em>committed</em>. ${ar("والله اليوم بنختم القيم مع الشباب، لا تروحون")} is the overlay's own demo sentence (<code>web/overlay/overlay.js</code>).`;
          };
          const toggle = LL.u.seg([["off", "Overlay off"], ["on", "Lahja Live on"]], "off", v => play(v === "on"));
          el.append(h("div", { class: "phone-row" }, ph, h("div", { class: "side" }, toggle, info,
            h("div", { class: "note grey" }, h("span", { html: "<b>Evidence, with its limit.</b> In a 2019 survey of 5,616 US consumers, 69% watched video with the sound off in public and 80% were more likely to finish a captioned video. It covered recorded video in the US, so the report treats the absence of any caption option, not the survey, as the starting point." })))));
          play(false);
        },
        code: ["web/overlay/overlay.js"],
      },
      {
        title: "One link, three places",
        body: `<p>The streamer adds <strong>one overlay link</strong> to TikTok LIVE Studio (Link source) or OBS (Browser source, 1080 × 1920). The overlay page is transparent; LIVE Studio or OBS draws it over the camera and encodes it into the video. Viewers install nothing, and the system never talks to a TikTok API: the captions are pixels in the picture.</p>
        <p>Click a box to see what it does and where it lives in the code. Dots show what crosses each boundary.</p>`,
        viz(el) {
          const { wrap, svg } = svgBox(860, 330);
          const zones = [[10, "Streamer's computer"], [300, "Lahja Live server (Mac M4 Pro now; NVIDIA L4 in the design)"], [700, "TikTok and viewers"]];
          zones.forEach(([x, t], i) => {
            s("rect", { x, y: 10, width: i === 1 ? 380 : 280 - (i === 2 ? 130 : 0), height: 310, rx: 16, fill: i === 1 ? "#eff4ff" : "#f7f8fa" }, svg);
            s("text", { x: x + 14, y: 32, "font-size": 12, "font-weight": 600, fill: i === 1 ? "#1d4ed8" : "#667085", text: t }, svg);
          });
          const boxes = {
            mic: [30, 56, 110, 40, "Microphone"],
            dash: [30, 126, 230, 52, "Browser dashboard"],
            obs: [30, 236, 230, 52, "LIVE Studio or OBS"],
            gate: [320, 56, 160, 40, "WebSocket gateway"],
            mgr: [320, 116, 160, 52, "Stream manager"],
            work: [510, 116, 150, 52, "Whisper worker"],
            clean: [510, 196, 150, 40, "Caption cleaner"],
            hub: [320, 196, 160, 40, "Pub/sub hub"],
            ovl: [320, 262, 340, 40, "Overlay page server  /o/{token}"],
            tiktok: [715, 116, 130, 52, "TikTok LIVE"],
            phones: [715, 236, 130, 52, "Viewers' phones"],
          };
          const info = {
            mic: ["Microphone", "Captured in the browser with getUserMedia. An AudioWorklet resamples to 16 kHz mono and cuts 100 ms frames of 16-bit PCM (FR-01).", "web/dashboard/pcm-worklet.js"],
            dash: ["Browser dashboard", "One screen: 9:16 preview, Start captions, a setup checklist that ticks itself, style presets, vocabulary list (FR-08). Sends audio frames and JSON control messages over one WebSocket.", "web/dashboard/"],
            obs: ["LIVE Studio or OBS", "Loads the overlay link as a transparent page and composites it over the camera, so the captions become part of the video picture. LIVE Studio has a known zero-size link-source fault, so OBS is the fallback for demos.", "web/guides/index.html"],
            gate: ["WebSocket gateway", "FastAPI. First message must be {type: auth, key}. Accepts only 3,200-byte frames (100 ms of 16 kHz int16) and never more than 2 s ahead of real time (I-11).", "lahja/server.py"],
            mgr: ["Stream manager", "Per stream: Silero VAD cuts utterances, a rolling buffer is re-decoded every 0.5 s, LocalAgreement-2 decides which words are committed, the loop guard cuts repetition loops.", "lahja/engine/stream_manager.py"],
            work: ["Whisper worker", "One loop serving every stream: Whisper large-v3-turbo with the dialect checkpoint, one pass = one encoder run + greedy decoding + word timing from cross-attention. On the Mac, streams are decoded one after another.", "lahja/engine/worker.py, lahja/backends/mlx_backend.py"],
            clean: ["Caption cleaner", "When unsure, show nothing: confidence threshold, hallucination block-list, display normalisation, Latin-run marking, optional profanity mask (FR-06).", "lahja/delivery/cleaner.py"],
            hub: ["Pub/sub hub", "Keyed by overlay token. Fans each update out to every subscribed page (overlays and the dashboard preview). A late joiner first gets the current style and the words on screen.", "lahja/delivery/hub.py"],
            ovl: ["Overlay page", "Transparent 9:16 page: at most two right-to-left lines, drafts lighter, Latin runs isolated, cleared after 3 s without speech (FR-07).", "web/overlay/"],
            tiktok: ["TikTok LIVE", "Receives an ordinary encoded video stream. No TikTok API is used, so nothing on TikTok's side needs to change.", "—"],
            phones: ["Viewers' phones", "Everyone sees the captions, because they are pixels in the video, not a player feature.", "—"],
          };
          const pane = h("div", { class: "explain arch-info" });
          const select = k => {
            Object.entries(rects).forEach(([kk, r]) => r.setAttribute("stroke", kk === k ? "#2563eb" : "#d0d5dd"));
            const [t, d, f] = info[k];
            pane.innerHTML = `<h4>${t}</h4>${d}<div class="refs" style="margin-top:6px">See <code>${f}</code></div>`;
          };
          const rects = {};
          Object.entries(boxes).forEach(([k, [x, y, w, hh, t]]) => {
            const g = s("g", { class: "hot", tabindex: 0 }, svg);
            rects[k] = s("rect", { x, y, width: w, height: hh, rx: 10, fill: "#fff", stroke: "#d0d5dd", "stroke-width": 1.5 }, g);
            s("text", { x: x + w / 2, y: y + hh / 2 + 4, "text-anchor": "middle", "font-size": 12.5, "font-weight": 550, fill: "#0a0f1f", text: t }, g);
            g.addEventListener("click", () => select(k));
            g.addEventListener("keydown", e => { if (e.key === "Enter") select(k); });
          });
          const links = [
            ["M85 96 V126", "audio"], ["M260 146 H300 Q310 146 310 90 H320", "frames"], ["M400 96 V116", ""], ["M480 142 H510", ""],
            ["M585 168 V196", ""], ["M510 216 H480", ""], ["M400 236 V262", ""], ["M320 282 H260", "words"], ["M260 262 H300", ""],
            ["M145 236 V178", "preview"], ["M145 288 V314 H700 V142 H715", "video"], ["M780 168 V236", ""],
          ];
          const paths = links.map(([d]) => s("path", { d, fill: "none", stroke: "#93b4fb", "stroke-width": 1.6 }, svg));
          // Moving dots along the main flows.
          const flows = [paths[1], paths[3], paths[4], paths[5], paths[7], paths[10]];
          const dots = flows.map(() => s("circle", { r: 3.5, fill: "#2563eb" }, svg));
          let t0 = performance.now(), raf;
          const tick = now => {
            if (!wrap.isConnected) return cancelAnimationFrame(raf);
            flows.forEach((p, i) => { const L = p.getTotalLength(); const f = (((now - t0) / 1600) + i * 0.17) % 1; const pt = p.getPointAtLength(L * f); dots[i].setAttribute("cx", pt.x); dots[i].setAttribute("cy", pt.y); });
            raf = requestAnimationFrame(tick);
          };
          raf = requestAnimationFrame(tick);
          el.append(wrap, pane);
          select("mgr");
        },
        code: ["lahja/server.py", "README.md (How it works)"],
      },
      {
        title: "Two secrets: the key and the token",
        body: `<p>Creating a stream returns two random strings. The <strong>key</strong> lets the dashboard send audio and change settings. The <strong>token</strong> goes into the overlay link and only lets a page <em>read</em> captions. The overlay link ends up inside LIVE Studio or OBS and may be seen by others, so it must not grant control.</p>`,
        viz(el) {
          const rows = [
            ["", "Key", "Token"],
            ["Created by", "POST /api/streams (secrets.token_urlsafe(24))", "POST /api/streams (secrets.token_urlsafe(12))"],
            ["Lives in", "The streamer's browser only (localStorage)", "The overlay link /o/{token}"],
            ["Sent how", "First WebSocket message {type: \"auth\", key} or an Authorization: Bearer header. Never in a URL.", "In the URL path (it is meant to be shared with LIVE Studio or OBS)"],
            ["Allows", "Send audio, start and stop, style, vocabulary, mask", "Receive caption, style and clear messages"],
            ["If leaked", "Someone could caption into your stream", "Someone could read your captions"],
          ];
          const t = h("table", { class: "tbl" });
          rows.forEach((r, i) => t.append(h("tr", null, ...r.map((c, j) => h(i === 0 || j === 0 ? "th" : "td", null, c)))));
          el.append(t, h("div", { class: "note" }, h("span", { html: "<b>Why it matters (I-12).</b> An early version sent the key in a URL. URLs end up in server logs, and a development log containing a working key had been committed. The fix moved the key into the first WebSocket message and a bearer header, added a log filter that redacts <code>key=</code>, untracked the logs, and deleted the leaked stream so the key no longer works." })));
        },
        code: ["lahja/server.py (create_stream, check_key, RedactKeys)"],
      },
      {
        title: "The one-screen dashboard",
        body: `<p>The dashboard follows a strict brief: white and one blue, one screen, one primary action. Click the numbered parts of this redrawn dashboard. Try the setup flow: copy the link, connect an overlay, start captions.</p>`,
        viz(el) {
          const ph = LL.phone({ comments: true, muted: false });
          const st = { copied: false, overlay: false, live: false, hidden: false };
          const state = h("span", { class: "mock-state" }, h("i"), "Ready");
          const title = h("div", { style: { fontWeight: 650, fontSize: "16px" } }, "Captions for every muted viewer");
          const steps = h("div", { class: "mock-steps" });
          const pane = h("div", { class: "explain" });
          const power = h("button", { class: "btn small primary", type: "button" }, "Start captions");
          const hide = h("button", { class: "btn small", type: "button" }, "Hide from viewers");
          const notes = {
            1: "<b>Live preview.</b> The dashboard embeds the overlay page itself (an iframe on the same token), so the streamer sees exactly what viewers see.",
            2: "<b>One primary action.</b> Start captions (or the space bar). While live, the state pill shows the median delay the server measures. Error states are explicit: “Captions are failing” when decoding errors reach the dashboard (I-13), “moved to another tab” when another window takes over (close code 4409).",
            3: "<b>Hide from viewers.</b> A kill switch: still listening, but nothing reaches viewers until shown again. It sends {type: \"captions\", on: false}, and the server publishes a clear to every overlay.",
            4: "<b>A checklist that ticks itself.</b> Step 2 turns blue only when the server reports more caption subscribers than the dashboard's own preview, i.e. an overlay really connected (I-08 fixed stale pages being counted).",
            5: "<b>Style.</b> Four presets (Clean, Boxed, Bold, Highlight), size 0.6–1.6 and position Top/Middle/Bottom. Changes are pushed to overlays without reloading them; PR-07 asks for ≤ 1 s (19–23 ms measured in Chrome).",
            6: "<b>Vocabulary and filters.</b> Words to get right (name, game titles, slang) become the decoder prompt, cut to Whisper's 224-token limit in the order listed (FR-05). The profanity mask is off by default.",
          };
          const hs = (n, ...kids) => { const d = h("div", { class: "hs", onclick: e => { e.stopPropagation(); el.querySelectorAll(".hs").forEach(x => x.classList.remove("on")); d.classList.add("on"); pane.innerHTML = notes[n]; } }, h("span", { class: "num" }, n), ...kids); return d; };
          const draw = () => {
            steps.innerHTML = "";
            [["Copy your overlay link", st.copied || st.overlay], ["Add it to LIVE Studio or OBS", st.overlay], ["Start captions and talk", st.live && !st.hidden]].forEach(([t, ok], i) =>
              steps.append(h("div", { class: ok ? "ok" : "" }, h("i", null, ok ? "✓" : String(i + 1)), t)));
            state.className = "mock-state" + (st.live ? (st.hidden ? "" : " live") : "");
            state.lastChild.textContent = st.live ? (st.hidden ? "Hidden from viewers" : "Live · 1.1 s delay (example)") : "Ready";
            title.textContent = st.live ? (st.hidden ? "Captions are hidden" : "Your captions are live") : "Captions for every muted viewer";
            power.textContent = st.live ? "Stop captions" : "Start captions";
            hide.style.display = st.live ? "" : "none";
            hide.textContent = st.hidden ? "Show to viewers" : "Hide from viewers";
            ph.set(st.live && !st.hidden ? DEMO.slice(0, 5).map(t => ({ text: t })).concat([{ text: DEMO[5], draft: true }]) : []);
          };
          power.onclick = () => { st.live = !st.live; st.hidden = false; draw(); };
          hide.onclick = () => { st.hidden = !st.hidden; draw(); };
          const copy = h("button", { class: "btn small", type: "button", onclick: () => { st.copied = true; draw(); } }, "Copy link");
          const conn = h("button", { class: "btn small", type: "button", onclick: () => { st.overlay = true; draw(); } }, "Simulate: overlay connects");
          const panel = h("div", { class: "mock-panel" },
            hs(2, state, title, h("div", { style: { display: "flex", gap: "6px", marginTop: "6px", flexWrap: "wrap" } }, power, hs(3, hide))),
            hs(4, steps, h("div", { style: { display: "flex", gap: "6px", marginTop: "8px", flexWrap: "wrap" } }, copy, conn)),
            hs(5, h("b", null, "Style"), h("div", { class: "muted" }, "Clean · Boxed · Bold · Highlight, size, position")),
            hs(6, h("b", null, "Vocabulary and filters"), h("div", { class: "muted" }, "أبو فهد · Fortnite · قيم")));
          const prev = hs(1, ph);
          prev.style.justifySelf = "center";
          el.append(h("div", { class: "mock-dash" }, prev, h("div", null, panel, pane)));
          pane.innerHTML = notes[4];
          draw();
        },
        code: ["web/dashboard/index.html", "web/dashboard/dashboard.js"],
      },
      {
        title: "What you promised: FR-01 to FR-08, PR-01 to PR-07",
        body: `<p>The report defines eight functional requirements and seven performance requirements. Examiners will measure the project against these, so know each target and where it is implemented. Click a card.</p>`,
        viz(el, { D }) {
          const off = D.results.offline.rows;
          const ph = D.results.phantom;
          const R = [
            ["FR-01", "Audio capture", "Browser captures the mic and sends 16 kHz mono PCM over a WebSocket.", "web/dashboard/pcm-worklet.js → lahja/server.py", "Implemented"],
            ["FR-02", "Speech segmentation", "VAD separates speech from non-speech and cuts at pauses.", "lahja/engine/vad.py (Silero v5)", "Implemented"],
            ["FR-03", "Streaming decoding", "Re-decode a rolling window every 0.5 s; drafts vs committed words; LocalAgreement-2. The attention-guided alternative was descoped on the Mac (protocol C14).", "lahja/engine/stream_manager.py, policy.py", "LocalAgreement-2 implemented"],
            ["FR-04", "Dialect model", "One large-v3-turbo checkpoint for Gulf, Egyptian and MSA, language fixed to Arabic.", "configs/default.yaml model.*", "Implemented"],
            ["FR-05", "Vocabulary prompt", "Streamer vocabulary as decoder prompt, ≤ 224 tokens.", "lahja/engine/prompt.py", "Implemented; effect must be measured (LIMITATIONS)"],
            ["FR-06", "Caption cleaning", "Confidence threshold, block-list, normalisation, bidi isolation, profanity mask.", "lahja/delivery/cleaner.py", "Implemented; frozen in configs/final.yaml (C16): no confidence threshold, block-list “شنو” in whole-utterance mode"],
            ["FR-07", "Overlay", "Push drafts and commits to every overlay; two RTL lines; clear after 3 s.", "web/overlay/, lahja/delivery/hub.py", "Implemented"],
            ["FR-08", "Dashboard", "Start/stop, 9:16 preview, four presets, size, position, vocabulary, copy link.", "web/dashboard/", "Implemented"],
            ["PR-01", "Draft latency", "Median ≤ 1.5 s and p95 ≤ 2.5 s from word end to first appearance.", "eval/metrics.py word_latency", "Pending: test-set streaming runs with aligned references"],
            ["PR-02", "Commit latency", "Median ≤ 3.0 s from word end to commit.", "eval/metrics.py", "Pending"],
            ["PR-03", "Accuracy", "CER ≤ 15% per test set.", "eval/metrics.py, eval/stats.py", `Offline dialect: ${off.map(r => `${r.label.split(" ")[0]} ${(r.dialect.cer * 100).toFixed(1)}% ${r.verdict}`).slice(0, 4).join(", ")} …`],
            ["PR-04", "Stability", "≤ 5% of displayed words change after appearing.", "eval/metrics.py replay_timeline", D.results.streaming.stream_stable ? `Dev: ${(D.results.streaming.stream_h0.all.rewrite * 100).toFixed(1)}% with drafts shown immediately, ${(D.results.streaming.stream_stable.all.rewrite * 100).toFixed(1)}% with stable drafts; the setting is chosen on dev before test runs` : "Dev: 37.7% with no hold-back; stable drafts being tested"],
            ["PR-05", "Hallucination", "≤ 1 phantom caption per hour of non-speech audio.", "eval/nonspeech_eval.py", `Tuning half before tuning: ${ph.rate.toFixed(1)}/h (not met); the frozen cleaner still gives ${ph.tuning.sweep.find(r => r.blocklist && r.tau === 0).phantom_per_hour.toFixed(1)}/h on the choose half. Test half pending`],
            ["PR-06", "Capacity", "≥ 4 concurrent streams on one NVIDIA L4 meeting PR-01.", "eval/capacity.py", "Defined on the L4; L4 backend written but untested"],
            ["PR-07", "Control", "Style change reaches the overlay in ≤ 1 s.", "web/overlay/overlay.js → /api/metrics/style", "19–23 ms measured in Chrome (PR #2)"],
          ];
          const grid = h("div", { class: "req-grid" });
          const pane = h("div", { class: "explain" });
          R.forEach((r, i) => {
            const b = h("button", { class: "req", type: "button" }, h("b", null, r[0]), r[1]);
            b.onclick = () => { grid.querySelectorAll(".req").forEach(x => x.classList.remove("on")); b.classList.add("on"); pane.innerHTML = `<b>${r[0]} ${r[1]}.</b> ${r[2]}<div class="refs" style="margin-top:6px">Where: <code>${r[3]}</code></div><div style="margin-top:6px"><span class="pill blue">Status</span> ${r[4]}</div>`; };
            grid.append(b);
            if (i === 8) b.click();
          });
          el.append(grid, pane, h("div", { class: "note grey" }, h("span", { html: "<b>Proxy data.</b> The report defines the targets on recorded TikTok LIVE streams. Until consented recordings are corrected, every verdict from public sets (SADA, Casablanca, FLEURS, Mixat) is labelled “proxy (public data)”." })));
        },
        code: ["Report Section 1.2", "docs/EVAL_PROTOCOL.md"],
      },
    ],
    quiz: [
      { q: "Why does Lahja Live put captions into the video picture instead of sending them to TikTok?", options: ["Burned-in captions are cheaper to compute", "TikTok LIVE offers no caption feature or API, so the only way to reach every viewer is pixels in the stream", "TikTok's API only accepts English captions", "It lets viewers turn captions off"], answer: 1, why: "TikTok captions uploaded videos but not LIVE, and there is no caption interface to integrate with. The overlay is composited by LIVE Studio or OBS, so every viewer sees it and nobody installs anything." },
      { q: "Someone copies the overlay link from your OBS scene. What can they do?", options: ["Send audio into your stream", "Change your caption style", "Read your captions, nothing more", "Delete your stream"], answer: 2, why: "The link carries the <b>token</b>, which only subscribes to caption, style and clear messages. Control needs the <b>key</b>, which never leaves the streamer's browser." },
      { q: "Why is the stream key never put in a URL?", options: ["URLs are limited to 256 characters", "URLs get written to server logs and history, and a committed dev log once contained a working key (I-12)", "Browsers block keys in URLs", "WebSockets cannot carry query strings"], answer: 1, why: "The fix sends the key in the first WebSocket message or a bearer header, redacts <code>key=</code> from logs, and the leaked dev stream was deleted." },
      { q: "When does step 2 of the dashboard checklist (“Add it to LIVE Studio or OBS”) turn blue?", options: ["When you click Copy", "When the server reports more caption subscribers than the dashboard's own preview", "After 10 seconds", "When the microphone is allowed"], answer: 1, why: "The checklist ticks itself from what the server sees: subscribers minus the preview iframe. Closed pages are unsubscribed immediately since the I-08 fix." },
      { q: "What is PR-01?", options: ["CER ≤ 15% on each test set", "Median draft latency ≤ 1.5 s and 95th percentile ≤ 2.5 s", "At most one phantom caption per hour", "Style changes within 1 s"], answer: 1, why: "PR-01 is draft latency: from the end of a spoken word to its first stable appearance on the overlay. PR-02 is commit latency (median ≤ 3.0 s), PR-03 accuracy, PR-05 hallucination, PR-07 control." },
    ],
  });
})();
