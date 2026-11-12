// Chapter 7: hallucinations, the loop guard and the caption cleaner.
(() => {
  "use strict";
  const { h, s, svgBox, ar, slider, seg, forScoring, forDisplay, isLatin, collapseLoops, pct, fmt } = LL.u;

  // lahja/delivery/cleaner.py _blocklist_mask: keep-flags for keys[prefix:].
  function blocklistMask(keys, prefix, phrases) {
    const keep = keys.map(() => true);
    const list = phrases.map(p => forScoring(p).split(" ").filter(Boolean)).filter(p => p.length).sort((a, b) => b.length - a.length);
    let i = 0;
    while (i < keys.length) {
      const hit = (list.find(p => p.every((x, k) => keys[i + k] === x)) || []).length;
      if (hit && i + hit > prefix) { for (let j = Math.max(i, prefix); j < i + hit; j++) keep[j] = false; i += hit; } else i++;
    }
    return keep.slice(prefix);
  }
  LL.blocklistMask = blocklistMask;

  LL.chapter({
    id: 7, short: "Hallucinations", title: "Hallucinations and the cleaner", minutes: 18,
    summary: "Repetition loops and the loop guard, phantom captions on music, and why confidence alone cannot separate them from speech.",
    intro: "Whisper sometimes writes text nobody said: it loops, or it invents words on music. On a live stream that text appears on screen as if the streamer had said it. The rule of the cleaner is simple: when unsure, show nothing.",
    sections: [
      {
        title: "Loops: Whisper gets stuck",
        body: `<p>A decoder that feeds on its own output can fall into a cycle: ${ar("ال ال ال …")} or ${ar("الله يلا الله يلا …")} until the token cap (issue I-06). On the offline test sets, looping utterances (compression ratio above 2.4, the run's own marker) are rare but expensive:</p>`,
        viz(el, { D }) {
          const rows = D.results.offline.rows, dev = D.results.offline_dev;
          const t = h("table", { class: "tbl" });
          t.append(h("tr", null, h("th", null, "Set"), h("th", { class: "num" }, "Utterances"), h("th", { class: "num" }, "Stock: looping"), h("th", { class: "num" }, "Share of stock errors"), h("th", { class: "num" }, "Dialect: looping"), h("th", { class: "num" }, "Share of dialect errors")));
          rows.forEach(r => t.append(h("tr", null, h("td", null, r.label), h("td", { class: "num" }, r.utterances), h("td", { class: "num" }, r.stock.loops), h("td", { class: "num" }, pct(r.stock.loop_error_share, 0)), h("td", { class: "num" }, r.dialect.loops), h("td", { class: "num" }, h("b", null, pct(r.dialect.loop_error_share, 0))))));
          const e = dev.egy_casablanca_dev;
          el.append(h("div", { class: "panel white" }, t),
            h("div", { class: "note grey" }, h("span", { html: `<b>Read it.</b> On Gulf (SADA), 8 looping utterances out of 639 cause 17% of the dialect checkpoint's character errors; on Egyptian, 8 cause 12%. On dev data the motivation holds only partly: Egyptian dev has ${e.loops} looping utterances of ${e.utterances} (${pct(e.loop_error_share, 0)} of its errors), SADA dev and MSA dev none. This was recorded in the protocol before any streaming test run.` })));
        },
        code: ["docs/ISSUES.md I-06", "docs/EVAL_PROTOCOL.md (Pre-freeze exposure)"],
      },
      {
        title: "The loop guard",
        body: `<p>The rule, fixed a priori and not tuned on test data: <strong>an n-gram of 1 to 4 words repeated more than 3 times in a row is cut to 3 copies</strong>. Natural speech repeats a word two or three times (${ar("كمل كمل")}, ${ar("لا لا لا")}) but practically never four or more. It runs on every pass in the engine; the offline baselines stay the raw model, and the effect is measured by an ablation with the guard off.</p>
        <p>Edit the text or pick an example. Struck-out words are what the guard removes.</p>`,
        viz(el) {
          const inp = h("textarea", { class: "field ar", dir: "rtl", rows: 2 });
          const out = h("div", { class: "caption-strip", style: { marginTop: "12px" } });
          const exp = h("div", { class: "explain" });
          let maxR = 3;
          const examples = {
            loop1: "ال ال ال ال ال ال ال ال ال",
            loop2: "الله يلا الله يلا الله يلا الله يلا الله يلا",
            natural: "كمل كمل لا لا لا تروحون",
            phantom: "سجانت مانيس، وفي الكمبوزيشن، وفي الوسط، وفي الوسط، وفي الوسط،",
          };
          const run = () => {
            const words = inp.value.trim().split(/\s+/).filter(Boolean);
            const keep = maxR > 0 ? collapseLoops(words.map(t => t), maxR) : words.map(() => true);
            out.innerHTML = words.map((w, i) => `<span class="w ${keep[i] ? "keep" : "cut"}">${w}</span>`).join(" ");
            const cut = keep.filter(k => !k).length;
            exp.innerHTML = maxR === 0 ? "<b>Guard off</b> (<code>loop_guard_max_repeats: 0</code>): the ablation setting." : `<b>${cut} word${cut === 1 ? "" : "s"} removed</b> with max repeats = ${maxR}. ${cut === 0 ? "Repeats of 3 or fewer are left alone." : ""}`;
          };
          inp.value = examples.loop2;
          inp.oninput = run;
          el.append(seg([["loop2", "الله يلا loop"], ["loop1", "ال ال loop"], ["natural", "Natural repeats"], ["phantom", "Real phantom caption"]], "loop2", v => { inp.value = examples[v]; run(); }),
            h("div", { style: { marginTop: "12px" } }, inp), out, h("div", { class: "ctl-row", style: { marginTop: "10px" } }, slider({ label: "max repeats", min: 0, max: 5, step: 1, value: 3, oninput: v => { maxR = v; run(); } })), exp,
            h("div", { class: "note grey" }, h("span", { html: `<b>A real edge case.</b> On music, the engine once committed ${ar("وفي الوسط، وفي الوسط، وفي الوسط،")}: exactly three repeats, so the guard (more than 3) leaves it. The guard targets runaway loops, not every invented phrase; that is the cleaner's job. The 160-token cap per pass bounds any loop the guard misses.` })));
          run();
        },
        code: ["lahja/engine/loopguard.py", "lahja/engine/stream_manager.py apply()", "tests/test_loopguard.py"],
      },
      {
        title: "Phantom captions on music",
        body: `<p>PR-05 allows at most <strong>one phantom caption per hour</strong> of non-speech audio. A phantom caption is a closed VAD utterance during which any word was shown, as a draft or committed. The tuning half of the non-speech set (1 h: MUSAN noise, instrumental MUSAN music, synthetic room tone) was replayed through the full pipeline <em>before</em> any cleaner tuning (no threshold, empty block-list). Every word the overlay received:</p>`,
        viz(el, { D }) {
          const P = D.results.phantom, ups = D.streams.phantom_updates, fam = D.streams.phantom_single_shin_word;
          const list = h("div", { style: { display: "flex", flexDirection: "column", gap: "4px", maxHeight: "340px", overflow: "auto" } });
          ups.forEach(u => {
            const ws = [...u.commit.map(w => ({ ...w, c: true })), ...u.drafts.map(w => ({ ...w, c: false }))];
            list.append(h("div", { class: "chips", style: { minHeight: "36px" } }, h("span", { class: "lbl", style: { minWidth: "150px" } }, `${u.session.replace("nonspeech_tune-", "")} · ${u.t.toFixed(1)} s · ${u.kind}`),
              ...ws.map(w => h("span", { class: "wchip " + (w.c ? "c" : "d") }, w.text, h("small", null, `p ${w.prob.toFixed(2)}`)))));
          });
          el.append(h("div", { class: "stat-row" },
            h("div", { class: "stat" }, h("span", null, "Phantom captions"), h("b", null, `${P.events} in ${P.hours.toFixed(2)} h`)),
            h("div", { class: "stat" }, h("span", null, "Rate (exact 95% CI)"), h("b", null, `${P.rate.toFixed(1)}/h`), h("span", null, `${P.ci95[0].toFixed(1)} to ${P.ci95[1].toFixed(1)}`)),
            h("div", { class: "stat" }, h("span", null, "By source"), h("b", null, Object.entries(P.by_kind).map(([k, v]) => `${k} ${v}`).join(", "))),
            h("div", { class: "stat" }, h("span", null, "Text on screen"), h("b", null, pct(P.on_screen_share, 1)), h("span", null, "of the non-speech time"))),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, list),
            h("div", { class: "note" }, h("span", { html: `<b>A habit, not noise.</b> ${fam.single_word_shno_family} of the ${fam.captions} phantom captions were the single word ${ar("شنو؟")} or ${ar("شنوة؟")} (“what?”), or a cut-off ${ar("ش")}. The same word appears at speech onsets too: for the Gulf dev clip ${ar("عرفت انه عم سالم")} the engine wrote ${ar("شنو؟ حمسالم.")}. PR-05 verdict on the tuning half before tuning: ${LL.u.verdictPill(P.verdict)}.` })));
        },
        code: ["eval/nonspeech_eval.py count_phantoms()", `results/runs/20261112-151706-phantom-tune-946e9d00`],
      },
      {
        title: "Why confidence cannot separate them",
        body: `<p>The obvious filter is a <strong>confidence threshold</strong> τ: drop words whose probability is below τ. But the model is <em>confident</em> about its phantom words. Compare the probability of every committed word on dev speech with every committed phantom word, then move τ.</p>`,
        viz(el, { D }) {
          const Pr = D.streams.probs, sweep = D.results.phantom.tuning.sweep;
          const { wrap, svg } = svgBox(900, 230);
          const info = h("div", { class: "stat-row", style: { marginTop: "12px" } });
          const sumS = Pr.speech.reduce((a, b) => a + b, 0), sumP = Pr.phantom.reduce((a, b) => a + b, 0);
          const draw = tau => {
            svg.innerHTML = "";
            const X = v => 30 + v * 840, bw = 840 / Pr.bins;
            const mS = Math.max(...Pr.speech.map(c => c / sumS)), mP = Math.max(...Pr.phantom.map(c => c / sumP));
            const M = Math.max(mS, mP);
            Pr.speech.forEach((c, i) => s("rect", { x: X(i / Pr.bins) + 1, y: 190 - (c / sumS) / M * 160, width: bw / 2 - 1, height: (c / sumS) / M * 160, fill: i / Pr.bins < tau ? "#c7d4f5" : "#2563eb" }, svg));
            Pr.phantom.forEach((c, i) => s("rect", { x: X(i / Pr.bins) + bw / 2, y: 190 - (c / sumP) / M * 160, width: bw / 2 - 1, height: (c / sumP) / M * 160, fill: i / Pr.bins < tau ? "#fde7c8" : "#b45309" }, svg));
            s("line", { x1: X(tau), x2: X(tau), y1: 16, y2: 194, stroke: "#dc2626", "stroke-width": 2 }, svg);
            s("text", { x: X(tau) + 5, y: 26, "font-size": 11, fill: "#dc2626", text: `τ = ${tau.toFixed(2)}: words left of the line are dropped` }, svg);
            for (let g = 0; g <= 10; g += 2) s("text", { x: X(g / 10), y: 210, "text-anchor": "middle", "font-size": 10.5, fill: "#98a2b3", text: (g / 10).toFixed(1) }, svg);
            s("text", { x: 450, y: 226, "text-anchor": "middle", "font-size": 11, fill: "#667085", text: "word probability (share of words per bin)" }, svg);
            const below = Pr.phantom_values.filter(v => v < tau).length;
            const near = sweep.filter(r => !r.blocklist).reduce((b, r) => (Math.abs(r.tau - tau) < Math.abs(b.tau - tau) ? r : b));
            info.innerHTML = "";
            [["Real speech words dropped (dev)", pct(near.speech_words_removed, 1), `sweep at τ = ${near.tau}`], ["Phantom words below τ", `${below} of ${Pr.phantom_values.length}`, "committed phantom words"], ["Phantom captions left per hour", near.phantom_per_hour.toFixed(1), "choose half, no block-list"]].forEach(([k, v, n]) => info.append(h("div", { class: "stat" }, h("span", null, k), h("b", null, v), h("span", null, n))));
          };
          el.append(h("div", { class: "panel white" }, wrap, h("div", { class: "legend" }, h("span", null, h("i", { style: { background: "#2563eb" } }), `real speech words (n = ${Pr.speech_n.toLocaleString()}, dev run)`), h("span", null, h("i", { style: { background: "#b45309" } }), `phantom words (n = ${Pr.phantom_n})`))),
            h("div", { class: "ctl-row", style: { marginTop: "12px" } }, slider({ label: "Confidence threshold τ", min: 0, max: 0.7, step: 0.1, value: 0.3, fmtv: v => v.toFixed(1), oninput: draw })), info,
            h("div", { class: "note amber" }, h("span", { html: `<b>The finding.</b> ${ar("شنو؟")} comes out with probability 0.57 to 0.75 (as a draft or a commit), higher than many real dialect words. Even τ = 0.7 removes 18% of real words on dev speech and still leaves 10.2 phantom captions per hour on the choose half. A threshold high enough to stop phantoms destroys real captions.` })));
          draw(0.3);
        },
        code: ["eval/tune_cleaner.py", "results/tables/cleaner_tuning.json"],
      },
      {
        title: "A block-list of whole phantom phrases",
        body: `<p>The other filter is a <strong>block-list</strong>. The published hallucination list (Barański et al.) is English only, so the Arabic list is mined from the tuning half: whole utterances the engine committed on non-speech, normalised, seen at least twice. To avoid fitting and checking on the same data, phrases are mined on the <em>even</em> tuning sessions and the threshold is chosen on the <em>odd</em> ones (protocol C7).</p>
        <p>The first sweep mined exactly one phrase: ${ar("شنو")} (seen 3 times). Test it below: the cleaner drops a block-listed phrase wherever its normalised words appear, even split across a commit and a draft, or across two updates (I-15).</p>`,
        viz(el, { D }) {
          const T = D.results.phantom.tuning;
          const list = h("input", { class: "field ar", dir: "rtl", value: T.mined.map(m => m[0]).join("، ") });
          const cap = h("input", { class: "field ar", dir: "rtl", value: "شنو؟" });
          const out = h("div", { class: "caption-strip", style: { marginTop: "10px" } });
          const exp = h("div", { class: "explain" });
          const run = () => {
            const phrases = list.value.split(/[،,\n]/).map(x => x.trim()).filter(Boolean);
            const words = cap.value.trim().split(/\s+/).filter(Boolean);
            const keep = blocklistMask(words.map(forScoring), 0, phrases);
            out.innerHTML = words.map((w, i) => `<span class="w ${keep[i] ? "keep" : "cut"}">${w}</span>`).join(" ");
            const n = keep.filter(k => !k).length;
            exp.innerHTML = n ? `<b>${n} word${n > 1 ? "s" : ""} dropped.</b> ${words.length > n ? "Careful: in a real question the streamer may really say this word." : ""}` : `<b>Nothing dropped.</b> ${words.some(w => forScoring(w).startsWith("شنو")) ? `${ar("شنوة")} normalises to ${ar(forScoring("شنوة"))}, a different string from ${ar("شنو")}, so the exact-phrase list misses it.` : ""}`;
          };
          list.oninput = cap.oninput = run;
          const tries = h("div", { class: "seg" });
          ["شنو؟", "شنوة؟", "شنو اسم اللعبة؟", "والله شنو؟"].forEach(t => tries.append(h("button", { type: "button", onclick: () => { cap.value = t; run(); } }, t)));
          const rows = T.sweep.filter(r => r.tau === 0 || r.tau === 0.7);
          const t = h("table", { class: "tbl", style: { marginTop: "14px" } });
          t.append(h("tr", null, h("th", null, "Setting (choose half, " + T.hours.toFixed(2) + " h)"), h("th", { class: "num" }, "Phantom captions / h"), h("th", { class: "num" }, "Real words removed (dev)")));
          rows.forEach(r => t.append(h("tr", { class: r.blocklist && r.tau === 0.7 ? "sel" : "" }, h("td", null, `${r.blocklist ? "block-list" : "no list"}, τ = ${r.tau}`), h("td", { class: "num" }, r.phantom_per_hour.toFixed(2)), h("td", { class: "num" }, pct(r.speech_words_removed, 2)))));
          el.append(h("div", { class: "grid-2" }, h("label", { class: "ctl" }, "Block-list (comma separated)", list), h("label", { class: "ctl" }, "Caption", cap)), h("div", { style: { marginTop: "8px" } }, tries), out, exp, t,
            h("div", { class: "note amber" }, h("span", { html: `<b>Status, honestly.</b> The sweep's best option (block-list + τ = 0.7) still gives ${T.recommended.phantom_per_hour}/h on the tuning half, so PR-05 is <b>not met on tuning data</b> (<code>meets_pr05_on_tuning: false</code>), at the cost of 18% of real words. Tuning is still in progress; the final setting is frozen in <code>configs/final.yaml</code> before the 3 h test half is scored once.` })));
          run();
        },
        code: ["lahja/delivery/cleaner.py _blocklist_mask()", "lahja/delivery/blocklist_ar.txt", "eval/tune_cleaner.py mine()"],
      },
      {
        title: "The cleaner, step by step",
        body: `<p>Every engine update passes through five steps in this order (report Section 3.2.2). Dropped committed words are counted by reason, so the evaluation can report how many real words the filters cost; drafts are not counted because they are re-sent every pass.</p>`,
        viz(el) {
          const words = [
            { text: "والله", prob: 0.97, c: true }, { text: "اليوم", prob: 0.91, c: true }, { text: "شنو؟", prob: 0.62, c: true },
            { text: "نلعبُ", prob: 0.48, c: false }, { text: "Call", prob: 0.88, c: false }, { text: "of", prob: 0.93, c: false }, { text: "Duty", prob: 0.9, c: false }, { text: "يا", prob: 0.7, c: false }, { text: "حمار", prob: 0.85, c: false },
          ];
          const cfg = { tau: 0.5, list: true, mask: true };
          const box = h("div", { style: { display: "flex", flexDirection: "column", gap: "8px" } });
          const draw = () => {
            box.innerHTML = "";
            const row = (label, ws, note) => box.append(h("div", { class: "chips" }, h("span", { class: "lbl", style: { minWidth: "150px" } }, label),
              ...ws.map(w => h("span", { class: "wchip " + (w.gone ? "x" : w.c ? "c" : "d") }, w.show ?? w.text, h("small", null, w.tag || `p ${w.prob.toFixed(2)}`))), note ? h("span", { class: "muted small", style: { direction: "ltr" } }, note) : null));
            let ws = words.map(w => ({ ...w }));
            row("Engine update", ws);
            ws = ws.map(w => (w.prob < cfg.tau ? { ...w, gone: true, tag: "low prob" } : w));
            row(`1. τ = ${cfg.tau.toFixed(1)}`, ws);
            const alive = ws.filter(w => !w.gone);
            const keep = cfg.list ? blocklistMask(alive.map(w => forScoring(w.text)), 0, ["شنو"]) : alive.map(() => true);
            let k = 0; ws = ws.map(w => (w.gone ? w : (keep[k++] ? w : { ...w, gone: true, tag: "block-list" })));
            row("2. Block-list", ws);
            ws = ws.map(w => (w.gone ? w : { ...w, show: forDisplay(w.text), tag: forDisplay(w.text) !== w.text ? "normalised" : w.tag }));
            row("3. Display spelling", ws);
            ws = ws.map(w => (w.gone ? w : { ...w, tag: isLatin(w.text) ? "latin: true" : w.tag }));
            row("4. Mark Latin", ws);
            ws = ws.map(w => (w.gone || !cfg.mask || forScoring(w.text) !== "حمار" ? w : { ...w, show: "*".repeat(w.text.length), tag: "masked" }));
            row("5. Profanity mask", ws, cfg.mask ? "" : "(mask off)");
          };
          el.append(h("div", { class: "ctl-row" },
            slider({ label: "τ (min_word_prob)", min: 0, max: 0.9, step: 0.1, value: 0.5, fmtv: v => v.toFixed(1), oninput: v => { cfg.tau = v; draw(); } }),
            seg([["on", "Block-list on"], ["off", "Block-list off"]], "on", v => { cfg.list = v === "on"; draw(); }),
            seg([["on", "Mask on"], ["off", "Mask off"]], "on", v => { cfg.mask = v === "on"; draw(); })),
            h("div", { class: "panel white", style: { marginTop: "12px" } }, box),
            h("div", { class: "note grey" }, h("span", { html: `Illustrative update; the word list for the mask here is a stand-in (${ar("حمار")}), not the project's list. Blue = committed, dashed = draft, red = dropped. Display spelling removes diacritics (${ar("نلعبُ")} → ${ar("نلعب")}), tatweel and alef variants; the mask also catches clitic prefixes ${ar("و")}, ${ar("ف")}, ${ar("يا")} glued to a listed word.` })));
          draw();
        },
        after: `<p>Why “when unsure, show nothing”? A missing word costs a viewer less than an invented one, and invented text can be harmful: the report cites a study in which 38% of the phrases Whisper invented contained harmful content. On a stream, a caption that puts a slur in the streamer's mouth could even trigger a platform strike.</p>`,
        code: ["lahja/delivery/cleaner.py", "configs/default.yaml cleaner.*"],
      },
    ],
    quiz: [
      { q: "What does the loop guard do with <span class=\"ar\">الله يلا</span> repeated five times in a row?", options: ["Removes all five", "Keeps three copies and cuts the other two", "Keeps one copy", "Nothing: it only works on single words"], answer: 1, why: "Any n-gram of 1 to 4 words repeated more than <code>max_repeats</code> = 3 times in a row is cut to 3 copies. Two-word n-grams are covered." },
      { q: "How was the loop guard's threshold (more than 3 repeats) chosen?", options: ["Tuned on the test sets for the best CER", "Fixed a priori from how often natural speech repeats a word, before any streaming test run", "Copied from Whisper's defaults", "Chosen by the cleaner sweep"], answer: 1, why: "Speech repeats a word two or three times but practically never four or more. Fixing it in advance avoids tuning on test data; its effect is measured by an ablation." },
      { q: "On the non-speech tuning half before tuning, where did the phantom captions come from?", options: ["Room tone", "Noise", "All 12 from instrumental music", "Evenly from all three"], answer: 2, why: "<code>by_kind: music 12</code>. Noise and room tone produced none. Most were the single word <span class=\"ar\">شنو؟</span> or <span class=\"ar\">شنوة؟</span>." },
      { q: "Why can't a confidence threshold alone stop phantom captions?", options: ["Phantom words have probability 0", "The model gives phantom words like <span class=\"ar\">شنو؟</span> probabilities of about 0.57–0.75, above many real words; τ = 0.7 removes 18% of real words and still leaves about 10 phantom captions per hour", "The threshold is applied after display", "Whisper reports no probabilities"], answer: 1, why: "Confidence measures the model's certainty, and the model is certain about its habit. Separating them needs other signals (a block-list, the VAD, Whisper's no-speech gate)." },
      { q: "Why is the block-list mined on even tuning sessions and the threshold chosen on odd ones?", options: ["To halve the computation", "So the chosen setting is not checked on the same data it was fitted to (protocol C7)", "Because odd sessions contain music only", "To match the test set"], answer: 1, why: "Mining and choosing on the same sessions would make the tuning half look better than it is. The test half (3 h, different sources) is scored once with the frozen setting." },
    ],
  });
})();
