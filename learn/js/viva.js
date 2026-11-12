// Viva mode (flashcards with model answers) and the one-page cheat sheet.
(() => {
  "use strict";
  const { h, ar, pct } = LL.u;

  LL.vivaCards = D => {
    const off = D.results.offline.rows, by = Object.fromEntries(off.map(r => [r.set, r]));
    const ph = D.results.phantom, sr = D.results.streaming, st = D.streams.rewrite_recomputed.stream_stable, dec = D.streams.decode;
    const f = (r, k = "dialect") => pct(r[k].cer);
    return [
      { topic: "Product", q: "What problem does Lahja Live solve, and for whom?", a: "TikTok LIVE generates no captions, and viewers cannot add any. Muted viewers on phones, deaf and hard-of-hearing viewers (live captions are WCAG 2.1 AA, SC 1.2.4) and speakers of other dialects cannot follow Arabic streams. Streamers are the customers: they add one overlay link to LIVE Studio or OBS, and the captions become part of the video picture." },
      { topic: "Product", q: "Walk me through the architecture.", a: "Browser dashboard captures the mic, resamples to 16 kHz and sends 100 ms int16 frames over a WebSocket. On the server: Silero VAD cuts utterances, a per-stream buffer is re-decoded every 0.5 s by Whisper large-v3-turbo (dialect checkpoint, MLX on the Mac, CTranslate2 planned on an L4), LocalAgreement-2 splits words into drafts and committed words, the loop guard cuts repetition loops, the cleaner filters and normalises, and a pub/sub hub pushes updates to every overlay page, which LIVE Studio or OBS composite into the video." },
      { topic: "Product", hard: true, q: "Why build your own pipeline instead of using a commercial streaming API?", a: "The report compared three concepts. A commercial API is fastest to build, but the project could not control whether dialect is written verbatim, could not change the streaming policy, could only filter hallucinations after the fact, and every streamer's audio would go to a third party. A local OBS plugin needs installation and competes with the game for the GPU. The chosen design keeps control of model, prompt, policy and cleaner. The API is still used: Deepgram Nova-3 is system 4 in the protocol, scored on the same audio and clock." },
      { topic: "Audio and VAD", q: "What exactly does Whisper's encoder receive?", a: "A 128 × 3,000 log-Mel spectrogram: 25 ms Hann windows every 10 ms (100 per second), 201 FFT bins summed by 128 Mel filters, log10, clamped to the maximum minus 8, then (x + 4) / 4. Every buffer is padded to 30 s, so the encoder cost is the same for 1 s or 15 s of speech." },
      { topic: "Audio and VAD", q: "How does the VAD decide where an utterance starts and ends?", a: "Silero v5 scores 512-sample (32 ms) windows. Speech starts when a score reaches 0.5; it ends after 500 ms of scores below 0.35 (threshold − 0.15). That hysteresis stops flicker. 200 ms of audio before the start is kept so the first syllable is not cut. At the end, the utterance is decoded once more and all its words are committed." },
      { topic: "Audio and VAD", hard: true, q: "What is the VAD trade-off, and what did your data show?", a: `A permissive threshold lets music and game audio open utterances that Whisper turns into text; a strict one loses quiet speech. On the 1 h non-speech tuning half, all ${ph.events} phantom captions came from instrumental music, none from noise or room tone, so at 0.5 some music gets through and the cleaner must catch the rest. Own recordings are segmented with a permissive 0.3 for correction, where an extra segment is cheap.` },
      { topic: "Whisper", q: "Why large-v3-turbo?", a: "It has the large-v3 encoder (32 layers, 128 Mel bins) but only 4 decoder layers instead of 32 (809 M parameters). The decoder runs once per output token, so this makes decoding much cheaper, which matters for a pass every 0.5 s and for serving several streams per GPU." },
      { topic: "Whisper", q: "Why force <|ar|> and <|transcribe|>?", a: "Whisper can detect languages and can translate. Forcing Arabic and transcribe (FR-04) stops it switching to another language or translating into English on code-switched speech; English words stay in Latin script. &lt;|notimestamps|&gt; is forced because the dialect checkpoint was fine-tuned without timestamp tokens." },
      { topic: "Whisper", hard: true, q: "Why does one pass cost 0.4–0.6 s, and what was issue I-03?", a: `Profiling: encoder 0.37 s (fixed, 30 s input), greedy decoding about 0.1 s, alignment 0.01 s. Measured medians: 0.40 s for a 1 s buffer to 0.62 s for 15 s; in the dev streaming run the median pass was ${dec.median.toFixed(2)} s (p95 ${dec.p95.toFixed(2)} s). The first version used mlx_whisper.transcribe() with word timestamps, which moved its seek pointer to the last word and decoded the leftover tail again, costing about 2.4 s per pass. The own single pass runs the encoder once and reuses its output for alignment.` },
      { topic: "Whisper", q: "Why greedy decoding?", a: "Temperature 0, one beam, no temperature fallback, a 160-token cap per pass. Beam search multiplies decoder work; with a pass already near 0.44 s on the Mac and a 0.5 s interval, greedy keeps each pass inside the interval. The cap stops runaway loops from eating the budget." },
      { topic: "Word times", q: "How do you get word timestamps when decoding with <|notimestamps|>?", a: "A decoder-only forward pass over the decoded tokens, reusing the encoder output, collects cross-attention from six alignment heads (layers 2 and 3). Softmax over time, z-score across tokens, median filter width 7, average heads, then DTW on the negative matrix gives a monotonic token-to-time path; where the path enters a word's first token is its start. Positions are 20 ms." },
      { topic: "Word times", q: "What was I-02?", a: "The converted MLX checkpoint had no alignment heads, so times came from all heads of the last two decoder layers and were silently wrong. The converter now writes the six heads from generation_config.json into the weights, and the backend refuses to start if the loaded heads differ." },
      { topic: "Streaming", q: "Explain LocalAgreement-2 with an example.", a: `A word is committed once two consecutive passes agree on it: C ← C ∪ LCP(H(t−1) \\ C, H(t) \\ C), the rest are drafts. Real example: one pass drafted ${ar("لي ذا")}, the next produced ${ar("لي ذلك من.")}; the longest common prefix is ${ar("لي")}, so it was committed and the rest stayed drafts. Words are compared after scoring normalisation, so punctuation or alef changes do not block agreement.` },
      { topic: "Streaming", q: "What happens when the streamer pauses?", a: "After 500 ms of silence the VAD closes the utterance; it is decoded once more in full as a final job and flush() commits every remaining word, so nothing waits for agreement. The policy becomes “fresh”, so the next utterance's first words are never mistaken for re-decodings. After 3 s without speech the overlay is cleared." },
      { topic: "Streaming", q: "How do you keep decoding cost bounded?", a: "Beyond 15 s the buffer is trimmed to 0.5 s before the end of the last committed word (word times are approximate; the overlap rules drop the re-decoded tail). A buffer is never allowed to reach Whisper's 30 s: at 28 s it is closed as a final. Utterances under 0.3 s are not decoded." },
      { topic: "Streaming", hard: true, q: "What did the correctness critic find in the commit policy (I-10)?", a: "Three reproduced failures: a word repeated at the start of the next utterance (شكرا) was deleted; a word really repeated later (لا … لا) was deleted; and a word after a boundary whose time shifted by ≥ 0.1 s could be lost. Causes: the duplicate check compared text only, with no time limit, and the overlap cut used start times. Fix: a word belongs to committed audio only if its midpoint is before the boundary; duplicates are only removed within 0.3 s of it and never right after a flush. Three regression tests reproduce the cases." },
      { topic: "Streaming", hard: true, q: "Your drafts change a lot. What are you doing about it?", a: `With drafts shown immediately, ${pct(sr.stream_h0.all.rewrite)} of displayed words were rewritten on dev (PR-04 target ≤ 5%). Hold-back 0.3 s gave ${pct(sr.stream_h03.all.rewrite)}, 0.6 s ${pct(sr.stream_h06.all.rewrite)}. A dev analysis showed 97% of rewritten words had been shown in only one pass, so “stable drafts” show a draft only after two passes agree: ${sr.stream_stable ? `${pct(sr.stream_stable.all.rewrite)} on dev (95% CI ${pct(sr.stream_stable.all.rewrite_ci[0])}–${pct(sr.stream_stable.all.rewrite_ci[1])})` : `interim ${pct(st.pooled)} over ${Object.keys(st.sessions).length} sessions`}. It was the only dev candidate meeting PR-04, so it is frozen in configs/final.yaml (C16). The honest caveat: a stable draft needs two agreeing passes, like a commit, so draft and commit latency nearly coincide; and with no alignment on dev, the choice rested on rewrites alone.` },
      { topic: "Hallucinations", q: "What is the loop guard, and how was its threshold chosen?", a: "An n-gram of 1 to 4 words repeated more than 3 times in a row is cut to 3 copies. The threshold was fixed a priori: natural speech repeats a word two or three times but practically never four or more. It was motivated by offline loops (17% of SADA and 12% of Egyptian character errors) and is evaluated by an ablation with the guard off; offline baselines stay the raw model." },
      { topic: "Hallucinations", hard: true, q: "Why not simply raise the confidence threshold to stop phantom captions?", a: "Because the model is confident about its phantom words: شنو؟ came out with probability about 0.57–0.75, above many real dialect words. In the tuning sweep, τ = 0.7 removed 18% of real words on dev speech and still left about 10 phantom captions per hour on the choose half. The registered rule had no answer, so a fallback was added before any test run: cap real-word loss at 2%, which gives τ = 0 (disclosed: chosen after seeing the sweep). The mined block-list (شنو) is applied only to whole utterances, because شنو is a real Gulf word inside sentences; it brings the tuning-half rate to 14.2/h, and شنوة is a different string. PR-05 is not met on tuning data; the 3 h test half decides." },
      { topic: "Hallucinations", q: "What counts as a phantom caption, and what was the rate?", a: `A closed VAD utterance during which any word was shown on non-speech audio, per hour of non-speech content. Before tuning: ${ph.events} in ${ph.hours.toFixed(2)} h = ${ph.rate.toFixed(1)}/h (exact 95% CI ${ph.ci95[0].toFixed(1)}–${ph.ci95[1].toFixed(1)}), all on music; 7 of the 12 were the single word شنو؟/شنوة؟ (or a cut-off ش). Text was on screen ${pct(ph.on_screen_share)} of the time.` },
      { topic: "Display", q: "How do you keep “Call of Duty” in the right order inside an Arabic line?", a: "Each run of consecutive Latin words is wrapped in one bidi isolate (FSI … PDI, or unicode-bidi: isolate in the overlay). Isolating each English word separately would make each one a neutral unit in the right-to-left line, so the title would read “Duty of Call”." },
      { topic: "Display", q: "Why two lines of 42 characters?", a: "Netflix's Arabic guideline uses 42 characters and two lines; BBC guidance allows three lines on 9:16 but two keep the face and the comment feed clear. The overlay fills from the newest word backwards so older words roll off; drafts are 60% opacity; lines clear after 3 s without speech; the band sits at 58% of the frame height by default." },
      { topic: "Metrics", q: "Why is CER the primary metric rather than WER?", a: "Arabic attaches clitics to words and spelling varies between writers, which inflates WER. The report cites normalised CER correlating 0.80 with human judgement on Arabic-English code-switched speech, against 0.55–0.59 for WER. CER is primary and WER secondary; this is not switched after seeing results." },
      { topic: "Metrics", q: "Define draft latency and commit latency.", a: "For each reference word matched to a caption word: draft latency = when the caption word first appeared and stayed until committed, minus the word's end time in the audio (PR-01: median ≤ 1.5 s, p95 ≤ 2.5 s). Commit latency = when it was committed, minus the same end time (PR-02: median ≤ 3.0 s). Reference end times come from forced alignment (MMS-300m); badly aligned words are excluded from latency only. All times are on the replay harness's capture clock." },
      { topic: "Metrics", q: "What does scoring normalisation do, and why?", a: "Both reference and hypothesis: NFKC, remove bidi controls, diacritics and tatweel, unify alef forms, ى → ي and ة → ه, Eastern digits → Western, punctuation to spaces, lower-case Latin. Spelling conventions are not recognition errors, and the same rules apply to every system. Display normalisation is lighter: ى and ة are never changed on screen." },
      { topic: "Metrics", q: "What is the rewrite share?", a: "Displayed draft words that were later removed or replaced, divided by all words that appeared on the overlay (PR-04 ≤ 5%). Computed by replaying the updates and aligning each old tail with the new one (difflib matching blocks over normalised words)." },
      { topic: "Statistics", q: "Why bootstrap intervals, and why over clusters?", a: "One test set is one sample; resampling utterances with replacement (10,000 times, seed 4312) shows how much the pooled CER would move with another sample. Utterances from the same source video (Casablanca) or the same sentence (FLEURS) are related, so whole clusters are resampled; where no grouping exists (SADA, Mixat) the interval is labelled as understating uncertainty." },
      { topic: "Statistics", q: "How can the MSA loss be significant if the two intervals overlap?", a: "The comparison is paired: both systems are scored on the same utterances, so the difference is bootstrapped over clusters (+0.6 points, CI +0.3 to +0.9) and tested by sign-flipping per-cluster differences (p ≈ 0.0002). Overlapping marginal intervals do not imply no difference." },
      { topic: "Statistics", q: "Why does the non-speech test half last 3 hours?", a: "PR-05 uses an exact Poisson interval. With zero events the one-sided 95% upper bound is −ln(0.05)/hours ≈ 3.0/h for 1 h, so even a perfect system could not demonstrate ≤ 1/h. With 3 h and zero events the bound is 0.999/h. The test half was grown from 1 h to 3 h with sources disjoint from tuning (C5)." },
      { topic: "Statistics", hard: true, q: "What does “inconclusive” mean in your tables?", a: "The pre-registered rule: met if the whole 95% interval is on the passing side, not met if it is wholly on the failing side, otherwise inconclusive. Gulf (Casablanca UAE) is 15.3% with a cluster interval of 14.3–16.5%, which contains 15%: the data cannot decide. I report the point estimate and the verdict, not “almost met”." },
      { topic: "Results", q: "Summarise the offline results.", a: `Dialect checkpoint vs stock, CER: Gulf SADA ${f(by.gulf_sada22, "stock")} → ${f(by.gulf_sada22)} (not met), Gulf UAE ${f(by.gulf_casablanca_uae, "stock")} → ${f(by.gulf_casablanca_uae)} (inconclusive), Egyptian ${f(by.egy_casablanca, "stock")} → ${f(by.egy_casablanca)} (not met), MSA ${f(by.msa_fleurs, "stock")} → ${f(by.msa_fleurs)} (met, but significantly worse than stock), code-switch ${f(by.cs_mixat_tri, "stock")} → ${f(by.cs_mixat_tri)} (met). All proxy verdicts from public data.` },
      { topic: "Results", hard: true, q: "What do the streaming results show so far?", a: `In this data snapshot (${D.built}) only development streaming runs are finished; the test-set runs use the configuration frozen on dev. On dev with no hold-back: CER ${pct(sr.stream_h0.sets.gulf_sada22_dev.cer)} Gulf, ${pct(sr.stream_h0.sets.egy_casablanca_dev.cer)} Egyptian, ${pct(sr.stream_h0.sets.msa_fleurs_dev.cer)} MSA; every run valid (no errors, drops or lag). Rewrites ${pct(sr.stream_h0.all.rewrite)}, falling with hold-back (${pct(sr.stream_h06.all.rewrite)} at 0.6 s)${sr.stream_stable ? ` and to ${pct(sr.stream_stable.all.rewrite)} with stable drafts` : ""}. Latency is not yet measured because the dev sets were not aligned; the streaming cost (Q2) is measured on identical test utterances.` },
      { topic: "Limits", hard: true, q: "What are the main limitations?", a: "PR-01, PR-02 and PR-06 are defined on an NVIDIA L4, which is not yet measured (the L4 backend is written but untested); the Mac decodes streams one after another. Public sets are proxies (TV, read, podcast speech). The checkpoint's training data is undocumented; the text leakage check is a lower bound. SADA and Mixat intervals understate uncertainty. The vocabulary prompt's effect must be measured because the checkpoint was fine-tuned without prompts. The attention-guided policy was descoped on the Mac. Evaluation process (disclosed after the fact-check): offline baselines touched the test sets before the freeze, the stock baseline ran from a dirty tree, the cleaner fallback was chosen after seeing the sweep, and dev data had no latency." },
      { topic: "Engineering", hard: true, q: "How did you make sure the evaluation is trustworthy?", a: "The protocol was frozen before any streaming test run and revised only before it, after plan and statistics critics (C1–C17, listed); configs/final.yaml was frozen from dev runs. Settings are chosen on dev only (R1); runs refuse a dirty tree and record hashes (R3); the first valid run is reported and every run listed (R4); runs carry integrity counters and a valid flag; a leakage check was run; every public-data verdict is labelled proxy. Where the process fell short, an independent fact-check (I-19) put it in LIMITATIONS rather than in the report's favour." },
      { topic: "Engineering", q: "Tell me about a security problem you fixed.", a: "The stream key was sent in URLs and a committed dev log contained a working key (I-12). Now the key goes in the first WebSocket message or a bearer header, a log filter redacts key=, logs are untracked, and the leaked stream was deleted. The overlay link carries a separate read-only token. The security critic also forced input limits: only 100 ms frames, at most 2 s ahead of real time, caps on streams, overlays and queued utterances (I-11)." },
    ];
  };

  // ------------------------------------------------------------ viva mode
  LL.viva = root => {
    const D = LL.D, S = LL.state();
    const cards = LL.vivaCards(D);
    const topics = ["All", ...new Set(cards.map(c => c.topic))];
    let topic = "All", order = cards.map((_, i) => i), pos = 0, onlyAgain = false;
    const face = h("div", { class: "flash" });
    const meta = h("div", { class: "muted small" });
    const side = h("div", { class: "rail" });
    const knownCount = () => Object.values(S.cards).filter(v => v === "known").length;
    const pool = () => order.filter(i => (topic === "All" || cards[i].topic === topic) && (!onlyAgain || S.cards[i] !== "known"));
    const paintSide = () => {
      side.innerHTML = "";
      const per = topics.slice(1).map(t => { const ids = cards.map((c, i) => [c, i]).filter(([c]) => c.topic === t); return [t, ids.filter(([, i]) => S.cards[i] === "known").length, ids.length]; });
      side.append(h("div", { class: "card" }, h("div", { class: "section-title" }, "Progress", h("span", null, `${knownCount()} of ${cards.length} known`)),
        h("div", { class: "progress" }, h("span", { style: { width: `${100 * knownCount() / cards.length}%` } })),
        h("div", { style: { display: "flex", flexDirection: "column", gap: "6px", marginTop: "12px" } }, ...per.map(([t, k, n]) => h("div", { class: "small", style: { display: "flex", justifyContent: "space-between" } }, h("span", null, t), h("span", { class: "muted" }, `${k}/${n}`))))),
        h("div", { class: "card wash" }, h("p", { class: "small" }, "Say your answer out loud before turning the card. Mark “I knew it” only if you would have said the key number or mechanism."), h("p", { class: "small muted" }, "Space or click turns the card; ← and → move.")));
    };
    const paint = () => {
      const p = pool();
      if (!p.length) { face.innerHTML = ""; face.append(h("div", { class: "face" }, h("h3", null, "Nothing left in this filter."), h("p", { class: "muted" }, "Switch the filter or show all cards."))); meta.textContent = ""; return; }
      pos = (pos + p.length) % p.length;
      const c = cards[p[pos]];
      face.classList.remove("flip");
      face.innerHTML = "";
      face.append(h("div", { class: "flash-in" },
        h("div", { class: "face" }, h("div", { class: "topic" }, `${c.topic}${c.hard ? " · hard" : ""}`), h("h3", { html: c.q.replace(/</g, "&lt;").replace(/&lt;(\/?)span/g, "<$1span") }), h("div", { class: "hint" }, "Click to see a model answer")),
        h("div", { class: "face back" }, h("div", { class: "topic" }, "Model answer"), h("div", { class: "ans", html: c.a }))));
      meta.textContent = `Card ${pos + 1} of ${p.length}${S.cards[p[pos]] === "known" ? " · marked known" : ""}`;
    };
    face.onclick = () => face.classList.toggle("flip");
    const mark = v => {
      const p = pool(); if (!p.length) return;
      const id = p[pos];
      const was = S.cards[id];
      S.cards[id] = v;
      LL.save();
      if (v === "known" && was !== "known") LL.reward.once(`card:${id}`, 2, "card known");
      if (knownCount() >= 20) LL.reward.award("cards");
      if (!(onlyAgain && v === "known")) pos++;
      paint(); paintSide();
    };
    const keys = e => {
      if (!document.body.contains(face)) return document.removeEventListener("keydown", keys);
      if (e.target.closest("input, textarea, select")) return;
      if (e.code === "Space") { e.preventDefault(); face.classList.toggle("flip"); }
      if (e.key === "ArrowRight") { pos++; paint(); }
      if (e.key === "ArrowLeft") { pos--; paint(); }
    };
    document.addEventListener("keydown", keys);
    root.append(h("header", { class: "ch-head" }, h("span", { class: "eyebrow" }, "Viva mode"), h("h1", null, "Likely examiner questions"), h("p", null, `${cards.length} questions with model answers built from the project's documents and results. Answer aloud, turn the card, be honest with yourself.`)),
      h("div", { class: "ctl-row", style: { marginBottom: "16px" } },
        LL.u.seg(topics.map(t => [t, t]), "All", v => { topic = v; pos = 0; paint(); }),
        LL.u.seg([["all", "All cards"], ["again", "Only not yet known"]], "all", v => { onlyAgain = v === "again"; pos = 0; paint(); }),
        h("button", { class: "btn small ghost", type: "button", onclick: () => { const R = LL.u.rng(Date.now() & 0xffff); order = order.map(i => [R(), i]).sort((a, b) => a[0] - b[0]).map(x => x[1]); pos = 0; paint(); } }, "Shuffle")),
      h("div", { class: "flash-wrap" },
        h("div", null, face, h("div", { class: "flash-ctl" }, meta, h("div", { style: { display: "flex", gap: "8px", flexWrap: "wrap" } },
          h("button", { class: "btn", type: "button", onclick: () => { pos--; paint(); } }, "Back"),
          h("button", { class: "btn", type: "button", onclick: () => mark("again") }, "Review again"),
          h("button", { class: "btn primary", type: "button", onclick: () => mark("known") }, "I knew it")))),
        side));
    paint(); paintSide();
  };

  // ------------------------------------------------------------ cheat sheet
  LL.cheat = root => {
    const D = LL.D;
    const off = D.results.offline.rows, ph = D.results.phantom, sr = D.results.streaming, st = D.streams.rewrite_recomputed.stream_stable, dec = D.streams.decode;
    const tbl = (head, rows, numeric = false) => { const cls = i => (numeric && i ? "num" : ""); const t = h("table", { class: "tbl" }); t.append(h("tr", null, ...head.map((x, i) => h("th", { class: cls(i) }, x)))); rows.forEach(r => t.append(h("tr", null, ...r.map((x, i) => h("td", { class: cls(i), html: String(x) }))))); return t; };
    const card = (title, ...kids) => h("div", { class: "card" }, h("h3", null, title), ...kids);
    root.append(h("header", { class: "ch-head no-print" }, h("span", { class: "eyebrow" }, "Cheat sheet"), h("h1", null, "Key numbers and definitions"), h("p", null, `One page to revise from and to keep beside you. Data snapshot ${D.built}. `), h("button", { class: "btn", type: "button", onclick: () => window.print() }, LL.icon("print"), "Print")),
      h("div", { class: "cheat" },
        card("Pipeline", h("p", { class: "small" }, "Mic (browser) → 16 kHz int16, 100 ms frames (3,200 B) over WebSocket → Silero VAD → per-stream buffer → Whisper large-v3-turbo, dialect checkpoint (MLX) every 0.5 s → LocalAgreement-2 → loop guard → cleaner → hub → overlay pages (LIVE Studio / OBS) → video to TikTok. No TikTok API.")),
        card("Offline CER (public test sets, proxy)", tbl(["Set", "Stock", "Dialect", "Δ [95% CI]", "PR-03"], off.map(r => [r.label, pct(r.stock.cer), pct(r.dialect.cer), `${r.delta.cer > 0 ? "+" : ""}${(r.delta.cer * 100).toFixed(1)} [${(r.delta.ci[0] * 100).toFixed(1)}, ${(r.delta.ci[1] * 100).toFixed(1)}]`, LL.u.verdictPill(r.verdict)]), true),
          h("p", { class: "small muted", style: { marginTop: "6px" } }, "Verdict from the 95% CI (clusters where available) vs 15%. Loops: 17% of SADA and 12% of Egyptian dialect errors.")),
        card("Settings (configs/default.yaml and code)", tbl(["Setting", "Value"], [
          ["VAD", "Silero v5, 32 ms windows; start ≥ 0.5; end after 500 ms &lt; 0.35; 200 ms pre-roll"],
          ["Decode interval", "0.5 s; min audio 0.3 s"], ["Buffer", "trim beyond 15 s to last commit − 0.5 s; safety flush 28 s"],
          ["Policy", "LocalAgreement-2; midpoint rule; duplicates only within 0.3 s, never after flush"],
          ["Decoding", "greedy, temp 0, Arabic + transcribe + notimestamps, ≤ 160 tokens/pass"], ["Prompt", "vocabulary ≤ 224 tokens"],
          ["No-speech gate", "no_speech_prob &gt; 0.6 and avg_logprob &lt; −1.0"], ["Loop guard", "n-gram (1–4) repeated &gt; 3 times → 3"],
          ["Overlay", "2 lines × 42 chars, drafts 60%, clear after 3 s, band at 30/58/68%"],
          ["Limits", "8 streams, 16 overlays, 8 queued utterances, ≤ 2 s ahead of real time"]])),
        card("Model", tbl(["Item", "Value"], [["Checkpoint", "oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2"], ["Shape", "128 Mel × 3,000 → 1,500 positions; 32 encoder / 4 decoder layers; width 1,280; 20 heads; 51,866 tokens"], ["Alignment heads", "(2,4) (2,11) (3,3) (3,6) (3,11) (3,14)"], ["Pass time (M4 Pro)", `0.40 s (1 s) to 0.62 s (15 s); dev median ${dec.median.toFixed(2)} s, p95 ${dec.p95.toFixed(2)} s; transcribe() route 2.4 s (I-03)`]])),
        card("Streaming (dev, Mac)", tbl(["Display option", "Rewritten words"], [["Drafts immediately (3 sets)", pct(sr.stream_h0.all.rewrite)], ["Hold-back 0.3 s (2 sets)", pct(sr.stream_h03.all.rewrite)], ["Hold-back 0.6 s (2 sets)", pct(sr.stream_h06.all.rewrite)], sr.stream_stable ? ["Stable drafts, 2 passes (2 sets)", pct(sr.stream_stable.all.rewrite)] : [`Stable drafts (interim, ${Object.keys(st.sessions).length} sessions)`, pct(st.pooled)]], true),
          h("p", { class: "small muted", style: { marginTop: "6px" } }, `Dev streaming CER (no hold-back): Gulf ${pct(sr.stream_h0.sets.gulf_sada22_dev.cer)}, Egyptian ${pct(sr.stream_h0.sets.egy_casablanca_dev.cer)}, MSA ${pct(sr.stream_h0.sets.msa_fleurs_dev.cer)}. Latency not measured on dev (no alignments).`)),
        card("Final configuration (configs/final.yaml, C16)", tbl(["Setting", "Frozen value and reason"], [
          ["Draft display", "stable drafts (draft_min_passes 2), no hold-back: the only dev candidate meeting PR-04"],
          ["Loop guard", "on, more than 3 repeats → 3"],
          ["Confidence threshold", "0: within a 2% real-word-loss cap every τ gives the same phantom rate"],
          ["Block-list", "شنو, whole-utterance mode (held back while the utterance could be a phantom)"],
          ["VAD", "0.5: no threshold up to 0.8 removes music detections, and speech kept falls"]])),
        card("Phantom captions (PR-05)", h("p", { class: "small" }, `Tuning half before tuning: ${ph.events} in ${ph.hours.toFixed(3)} h = ${ph.rate.toFixed(1)}/h, exact 95% CI ${ph.ci95[0].toFixed(1)}–${ph.ci95[1].toFixed(1)}, all music, mostly شنو؟. Sweep: τ = 0.7 + block-list → ${ph.tuning.recommended.phantom_per_hour}/h with 18% of real words lost; frozen setting (τ = 0 + list) → ${ph.tuning.sweep.find(r => r.blocklist && r.tau === 0).phantom_per_hour.toFixed(1)}/h on the choose half. Not met on tuning data. Test half: 3 h (0 events → upper bound 0.999/h).`)),
        card("Targets", tbl(["ID", "Target"], [["PR-01", "draft latency median ≤ 1.5 s, p95 ≤ 2.5 s"], ["PR-02", "commit latency median ≤ 3.0 s"], ["PR-03", "CER ≤ 15% per test set"], ["PR-04", "rewritten words ≤ 5%"], ["PR-05", "≤ 1 phantom caption / hour"], ["PR-06", "≥ 4 streams on one L4"], ["PR-07", "style change ≤ 1 s (19–23 ms measured)"]])),
        card("Definitions", h("dl", null,
          h("dt", null, "CER / WER"), h("dd", null, "(S + D + I) / reference length after for_scoring, pooled over the set; CER counts spaces."),
          h("dt", null, "Draft / commit latency"), h("dd", null, "first stable appearance / commit time minus the forced-aligned end of the spoken word."),
          h("dt", null, "Rewrite share"), h("dd", null, "displayed words later removed or replaced / all words that appeared."),
          h("dt", null, "Phantom caption"), h("dd", null, "closed VAD utterance with any word shown on non-speech audio, per hour of content."),
          h("dt", null, "LocalAgreement-2"), h("dd", null, "commit the longest common prefix of two consecutive hypotheses beyond what is committed."),
          h("dt", null, "Bootstrap"), h("dd", null, "resample units with replacement (10,000, seed 4312); 2.5–97.5 percentiles."),
          h("dt", null, "Paired / sign-flip"), h("dd", null, "difference on the same clusters; randomly flip per-cluster differences for a p-value."),
          h("dt", null, "Block bootstrap"), h("dd", null, "resample ~30 s blocks of utterances within each session (streaming)."),
          h("dt", null, "Verdict"), h("dd", null, "met: whole CI on the passing side; not met: whole CI on the failing side; else inconclusive."))),
        card("Issues to tell", tbl(["ID", "Story"], [["I-02", "missing alignment heads → wrong word times; heads written and checked"], ["I-03", "transcribe() 2.4 s/pass → own single pass 0.40–0.62 s"], ["I-06", "repetition loops → loop guard (&gt; 3 repeats)"], ["I-10", "policy deleted real repeats → midpoint rule, 0.3 s window, fresh after flush"], ["I-12", "key in URLs/logs → first-message auth, redaction"], ["I-14", "silent evaluation failures → integrity counters, valid flag"]]))));
  };
})();
