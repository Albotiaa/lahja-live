// Chapter 8: right-to-left captions (bidi isolation, two-line roll-up, presets, display spelling).
(() => {
  "use strict";
  const { h, ar, slider, seg, forDisplay, forScoring, isLatin } = LL.u;

  // Render words into an RTL line three ways, with real DOM so the browser's
  // Unicode bidi algorithm does the layout.
  function line(words, mode) {
    const el = h("div", { dir: "rtl", class: "ar", style: { fontSize: "24px", fontWeight: 600, padding: "10px 14px", background: "#0b1020", color: "#fff", borderRadius: "10px", textAlign: "center" } });
    if (mode === "none") { el.textContent = words.join(" "); return el; }
    if (mode === "word") {
      words.forEach((w, i) => { if (i) el.append(" "); el.append(isLatin(w) ? h("bdi", { dir: "ltr", style: { color: "#9cc0ff" } }, w) : w); });
      return el;
    }
    // run: one isolate per run of consecutive Latin words (normalise.isolate_latin_runs / overlay.js)
    let run = null;
    words.forEach((w, i) => {
      if (isLatin(w)) {
        if (!run) { run = h("bdi", { dir: "ltr", style: { color: "#9cc0ff" } }); if (i) el.append(" "); el.append(run); } else run.append(" ");
        run.append(w);
      } else { run = null; if (i) el.append(" "); el.append(w); }
    });
    return el;
  }

  LL.chapter({
    id: 8, short: "RTL captions", title: "Right-to-left captions", minutes: 12,
    summary: "Bidi isolation of English runs, two-line roll-up, presets and the safe band of a 9:16 frame.",
    intro: "Arabic captions run right to left, but streamers say game titles and slang in English. Getting the order of mixed text right, and keeping the captions readable on a small phone screen, is its own engineering problem.",
    sections: [
      {
        title: "When English sits inside an Arabic line",
        body: `<p>Browsers lay out mixed text with the <strong>Unicode bidirectional algorithm</strong> (UAX #9). It mostly works, but neutral characters (spaces, punctuation, digits) take their direction from their neighbours, and that goes wrong at the seams between Arabic and English. The fix is an <strong>isolate</strong>: wrap English in a unit that is laid out on its own (FSI … PDI in text, <code>unicode-bidi: isolate</code> in CSS).</p>
        <p>The subtle part is <em>what</em> to isolate. Each line below is rendered live by your browser.</p>`,
        viz(el) {
          const S1 = ["نلعب", "Call", "of", "Duty", "اليوم"], S2 = ["قلت", "OK،", "3", "مرات"];
          const grid = h("div", { style: { display: "grid", gridTemplateColumns: "150px 1fr 1fr", gap: "10px 14px", alignItems: "center" } });
          const head = t => h("div", { class: "muted small", style: { fontWeight: 600 } }, t);
          grid.append(head(""), head(`Game title: ${S1.join(" ")}`), head(`A number after English: ${S2.join(" ")}`));
          [["none", "No isolation"], ["word", "Each English word isolated"], ["run", "Whole English run isolated (Lahja Live)"]].forEach(([m, label]) => {
            grid.append(h("div", { class: "small", style: { fontWeight: 600 } }, label), line(S1, m), line(S2, m));
          });
          el.append(h("div", { class: "panel white" }, grid),
            h("div", { class: "note" }, h("span", { html: "<b>What to look for.</b> With every English word isolated on its own, each isolate behaves like one neutral character between Arabic words, so the three are laid out right to left and the title reads “Duty of Call” (the comment in <code>normalise.py</code> warns about exactly this). Without isolation, a digit after an English word joins the English run (rule W7), so “3” jumps away from <span class=\"ar\">مرات</span>. Isolating the whole run fixes both." })));
        },
        code: ["lahja/delivery/normalise.py isolate_latin_runs()", "web/overlay/overlay.js renderLine()", "lahja/delivery/cleaner.py (latin flag)"],
      },
      {
        title: "Two lines, newest at the end",
        body: `<p>The overlay shows <strong>at most two lines</strong> of at most <strong>42 characters</strong> (Netflix's Arabic guideline; BBC allows three lines on 9:16 but two keep the face visible). It fills lines from the newest word backwards, so older words roll off the top. Drafts are drawn at 60% opacity until committed. After 3 s without speech the server sends a clear.</p>
        <p>Press play to replay the real second MSA utterance at its real timing (17 passes from the dev run).</p>`,
        viz(el, { D }) {
          const ex = D.streams.examples.msa2;
          const ph = LL.phone();
          const log = h("div", { class: "explain" });
          let timers = [], maxChars = 42;
          let state = { committed: [], drafts: [] };
          const paint = () => ph.set([...state.committed.map(w => ({ text: w.text })), ...state.drafts.map(w => ({ text: w.text, draft: true }))], { maxChars });
          const play = () => {
            timers.forEach(clearTimeout); timers = [];
            state = { committed: [], drafts: [] }; paint();
            const T0 = ex.passes[0].t;
            ex.passes.forEach((p, i) => timers.push(setTimeout(() => {
              state.committed = state.committed.concat(p.commit); state.drafts = p.drafts; paint();
              log.innerHTML = `<b>t = ${p.t.toFixed(2)} s</b> · ${p.kind}${p.commit.length ? ` · committed ${ar(p.commit.map(w => w.text).join(" "))}` : ""}${p.drafts.length ? ` · drafts ${ar(p.drafts.map(w => w.text).join(" "))}` : ""}`;
            }, (p.t - T0) * 1000)));
            const end = ex.passes.at(-1).t - T0;
            timers.push(setTimeout(() => { log.innerHTML += " · (3 s later the server would clear the lines)"; }, end * 1000 + 600));
          };
          el.append(h("div", { class: "phone-row" }, ph, h("div", { class: "side" },
            h("div", null, h("button", { class: "btn primary", type: "button", onclick: play }, "Play at real speed"), " ", h("button", { class: "btn", type: "button", onclick: () => { timers.forEach(clearTimeout); state = { committed: ex.passes.flatMap(p => p.commit), drafts: [] }; paint(); log.innerHTML = "Whole utterance committed."; } }, "Show the end")),
            slider({ label: "Max characters per line", min: 16, max: 60, step: 1, value: 42, oninput: v => { maxChars = v; paint(); } }), log,
            h("div", { class: "muted small" }, `Reference: `, h("span", { class: "ar", dir: "rtl" }, ex.ref)))));
          paint();
        },
        code: ["web/overlay/overlay.js fitLines()", "configs/default.yaml overlay.*"],
      },
      {
        title: "Presets, size and the safe band",
        body: `<p>On a TikTok phone screen the face sits in the upper half and the comment feed covers roughly the lower third, so the default band centre is at <strong>58%</strong> of the frame height (Top 30%, Bottom 68%). Four presets keep contrast over any background. Style changes travel over the caption socket and apply without reloading the overlay; a page that joins later first receives the current style and the words on screen (the hub's snapshot).</p>`,
        viz(el) {
          const ph = LL.phone();
          const words = "والله اليوم بنختم القيم مع الشباب".split(" ").map(t => ({ text: t })).concat([{ text: "Call", draft: true }, { text: "of", draft: true }, { text: "Duty", draft: true }]);
          const st = { preset: "boxed", size: 1, position: "middle" };
          const paint = () => ph.set(words, st);
          el.append(h("div", { class: "phone-row" }, ph, h("div", { class: "side" },
            seg([["clean", "Clean"], ["boxed", "Boxed"], ["bold", "Bold"], ["highlight", "Highlight"]], "boxed", v => { st.preset = v; paint(); }),
            seg([["upper", "Top"], ["middle", "Middle"], ["lower", "Bottom"]], "middle", v => { st.position = v; paint(); }),
            slider({ label: "Size", min: 0.6, max: 1.6, step: 0.05, value: 1, fmtv: v => v.toFixed(2), oninput: v => { st.size = v; paint(); } }),
            h("div", { class: "explain", html: "<b>Highlight</b> lights up the newest word. <b>Clean</b> has no band, only a shadow. Sizes are clamped to 0.6–1.6 by the server (<code>_clean_style</code>). PR-07 asks for a style change to reach the overlay within 1 s; the overlay reports when it applied a change and 19–23 ms was measured in Chrome." }))));
          paint();
        },
        code: ["web/overlay/overlay.css", "lahja/server.py _clean_style()", "lahja/delivery/hub.py"],
      },
      {
        title: "Display spelling is not scoring spelling",
        body: `<p>Two normalisers with different jobs. <strong>For display</strong>, the cleaner removes diacritics and tatweel and unifies alef forms, so captions look consistent. <strong>For scoring</strong>, the evaluation also maps ${ar("ى")} → ${ar("ي")} and ${ar("ة")} → ${ar("ه")}, digits, punctuation and case, so spelling conventions do not count as errors. Alef maqsura and ta marbuta are never changed on screen, because they change how a word reads.</p>`,
        viz(el) {
          const inp = h("input", { class: "field ar", dir: "rtl", value: "رُبما يكون الشتاءُ بارداً في المستشفى، يا أخي!" });
          const out = h("div", { class: "grid-2", style: { marginTop: "12px" } });
          const run = () => {
            out.innerHTML = "";
            out.append(h("div", { class: "panel" }, h("div", { class: "muted small" }, "for_display (on screen)"), h("div", { class: "caption-strip" }, forDisplay(inp.value))),
              h("div", { class: "panel" }, h("div", { class: "muted small" }, "for_scoring (evaluation only)"), h("div", { class: "caption-strip" }, forScoring(inp.value))));
          };
          inp.oninput = run;
          el.append(inp, out);
          run();
        },
        code: ["lahja/delivery/normalise.py for_display(), for_scoring()"],
      },
    ],
    quiz: [
      { q: "Why does Lahja Live isolate the whole run of English words instead of each English word?", options: ["It is faster to render", "Isolating each word makes each one act as a neutral unit in the RTL line, so “Call of Duty” would read “Duty of Call”", "Browsers cannot isolate single words", "To save tokens"], answer: 1, why: "One isolate per run keeps the run's internal left-to-right order, while still protecting the surrounding Arabic from the English (and vice versa)." },
      { q: "How does the overlay decide which words to show when there are too many?", options: ["Oldest words first", "It fills lines from the newest word backwards, at most 42 characters per line and two lines, so older words roll off", "It shrinks the font", "It shows a scrolling ticker"], answer: 1, why: "<code>fitLines()</code> walks backwards from the newest word; when a line would exceed <code>MAX_CHARS</code> it starts a new one, and stops after two lines." },
      { q: "Why is <span class=\"ar\">ة</span> → <span class=\"ar\">ه</span> applied for scoring but never on screen?", options: ["It is too slow to compute live", "It changes how a word reads; for scoring it removes a spelling convention that should not count as an error", "Fonts cannot draw <span class=\"ar\">ة</span>", "The model never outputs <span class=\"ar\">ة</span>"], answer: 1, why: "Display keeps the reader's spelling; scoring unifies conventions (also <span class=\"ar\">ى</span> → <span class=\"ar\">ي</span>) so that writers' habits are not counted as recognition errors." },
      { q: "Where is the caption band placed by default, and why?", options: ["At the very bottom, like TV subtitles", "At 58% of the frame height: below the face and above TikTok's comment feed", "At the top, over the LIVE badge", "Wherever the streamer clicks"], answer: 1, why: "TikTok's comments and buttons cover roughly the lower third of the screen; Top (30%) and Bottom (68%) presets exist for other layouts." },
    ],
  });
})();
