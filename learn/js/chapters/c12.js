// Chapter 12: presentation prep (a 60-second story, number recall, hard questions, links to viva mode).
(() => {
  "use strict";
  const { h, ar, pct } = LL.u;

  LL.chapter({
    id: 12, short: "Presentation prep", title: "Presentation prep", minutes: 15,
    summary: "A 60-second story, the numbers you must know, how to answer hard questions, then viva mode and the cheat sheet.",
    intro: "You know how it works. Now practise saying it: a short story with the right numbers, honest limits, and calm answers to the questions examiners like to ask.",
    sections: [
      {
        title: "Your 60-second story",
        body: `<p>Five beats, each one or two sentences. Reveal them in order, then start the timer and say it aloud without looking.</p>`,
        viz(el, { D }) {
          const off = D.results.offline.rows;
          const sada = off[0], msa = off[3];
          const beats = [
            ["Problem", "TikTok LIVE has no captions, so Arab viewers who watch on mute, deaf and hard-of-hearing viewers and speakers of other dialects cannot follow Arabic streams."],
            ["Product", "Lahja Live: the streamer adds one overlay link to LIVE Studio or OBS; their microphone goes to a server, and captions appear in the video picture as at most two right-to-left lines."],
            ["AI core", "Whisper large-v3-turbo with a Gulf/Egyptian/MSA fine-tune, forced to Arabic, behind a streaming layer: Silero VAD cuts utterances, the buffer is re-decoded every 0.5 s, and LocalAgreement-2 commits words two passes agree on. A loop guard and a cleaner keep invented text off the screen."],
            ["Evidence", `Offline on public test sets, the fine-tune cuts CER on Gulf SADA from ${pct(sada.stock.cer)} to ${pct(sada.dialect.cer)}, with a small but significant loss on MSA (${pct(msa.stock.cer)} to ${pct(msa.dialect.cer)}). Every verdict uses pre-registered intervals: met, not met or inconclusive.`],
            ["Honest limits", "PR-03 is not met on SADA or Egyptian; drafts were rewritten 38% of the time until stable drafts (about 1%), which in turn make drafts barely faster than commits; phantom captions on music are not under 1 per hour on tuning data; latency and capacity on the L4 are still to be measured, and public data is only a proxy for live streams."],
          ];
          let shown = 0;
          const list = h("div", { style: { display: "flex", flexDirection: "column", gap: "8px" } });
          const btn = h("button", { class: "btn primary", type: "button" }, "Reveal next beat");
          const timer = h("span", { class: "chip" }, "60 s");
          let tId = null;
          const paint = () => {
            list.innerHTML = "";
            beats.forEach(([k, t], i) => list.append(h("div", { class: "panel" + (i < shown ? " white" : ""), style: { opacity: i < shown ? 1 : 0.4 } }, h("div", { class: "eyebrow" }, `${i + 1}. ${k}`), h("div", null, i < shown ? t : "…"))));
            btn.disabled = shown >= beats.length;
          };
          btn.onclick = () => { shown++; paint(); };
          const start = h("button", { class: "btn", type: "button", onclick: () => {
            clearInterval(tId); let left = 60; timer.textContent = "60 s";
            tId = setInterval(() => { left--; timer.textContent = `${left} s`; if (left <= 0) { clearInterval(tId); timer.textContent = "Time"; LL.reward.once("pitch", 10, "pitch practised"); } }, 1000);
          } }, "Start 60 s timer");
          el.append(list, h("div", { class: "stepper" }, btn, start, timer, h("button", { class: "btn ghost small", type: "button", onclick: () => { shown = 0; paint(); } }, "Hide all")));
          paint();
        },
        code: ["README.md", "Report abstract"],
      },
      {
        title: "Numbers you must know",
        body: `<p>Quick recall. Each right answer on the first try earns XP once.</p>`,
        viz(el, { D, reward }) {
          const off = D.results.offline.rows, ph = D.results.phantom, sr = D.results.streaming;
          const items = [
            ["Gulf (SADA) CER, stock → dialect checkpoint", [`${pct(off[0].stock.cer)} → ${pct(off[0].dialect.cer)}`, "25.0% → 15.3%", "23.8% → 21.2%"], 0],
            ["Gulf (Casablanca UAE) CER and PR-03 verdict", ["15.3%, inconclusive", "15.3%, met", "22.3%, not met"], 0],
            ["MSA (FLEURS): effect of the fine-tune", ["+0.6 pts, CI +0.3 to +0.9 (worse)", "−2.6 pts (better)", "no difference"], 0],
            ["One decoding pass on the M4 Pro", ["0.40 s (1 s buffer) to 0.62 s (15 s)", "2.4 s", "0.05 s"], 0],
            ["Rewritten drafts on dev, no hold-back", [pct(sr.stream_h0.all.rewrite, 0), "5%", "14%"], 0],
            ["Phantom captions on the tuning half, before tuning", [`${ph.rate.toFixed(1)}/h, all on music`, "1.0/h", "0/h"], 0],
            ["PR-01 draft latency target", ["median ≤ 1.5 s, p95 ≤ 2.5 s", "median ≤ 3.0 s", "≤ 1 s"], 0],
            ["Audio frame sent by the dashboard", ["100 ms, 16 kHz, 16-bit: 3,200 bytes", "30 s chunks", "20 ms, 48 kHz"], 0],
            ["Default VAD settings", ["threshold 0.5, end after 500 ms below 0.35, 200 ms pre-roll", "threshold 0.3, 300 ms", "energy above −40 dB"], 0],
            ["Loop guard rule", ["n-gram (1–4 words) repeated more than 3 times → cut to 3", "drop any repeated word", "tuned on test data"], 0],
          ];
          const R = LL.u.rng(12);
          const wrap = h("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: "10px" } });
          items.forEach(([q, opts, ans], i) => {
            const order = opts.map((o, j) => [o, j]).sort(() => R() - 0.5);
            const fb = h("div", { class: "small", style: { minHeight: "20px" } });
            let first = true;
            const card = h("div", { class: "panel white" }, h("div", { style: { fontWeight: 600, marginBottom: "8px" } }, q));
            order.forEach(([o, j]) => {
              const b = h("button", { class: "opt", type: "button", style: { padding: "8px 10px", fontSize: "13.5px", marginBottom: "6px", width: "100%" } }, o);
              b.onclick = () => {
                if (j === ans) { b.classList.add("right"); card.querySelectorAll("button").forEach(x => { x.disabled = true; }); fb.innerHTML = "<b style='color:#15803d'>Yes.</b>"; if (first) reward.once(`num:${i}`, 5, "number recalled"); }
                else { b.classList.add("wrong"); b.disabled = true; fb.innerHTML = "Try again."; first = false; }
              };
              card.append(b);
            });
            card.append(fb);
            wrap.append(card);
          });
          el.append(wrap);
        },
        code: ["results/tables/offline_baselines.md", "docs/ISSUES.md"],
      },
      {
        title: "When the examiner pushes",
        body: `<p>Good answers to hard questions share a shape: <strong>acknowledge, give the number, say what you did about it, say what remains.</strong> Open each question, answer it in your head, then compare.</p>`,
        viz(el, { D }) {
          const QA = LL.vivaCards(D).filter(c => c.hard);
          const wrap = h("div", { style: { display: "flex", flexDirection: "column", gap: "8px" } });
          QA.forEach(c => wrap.append(h("details", { class: "panel white" }, h("summary", { style: { cursor: "pointer", fontWeight: 600 } }, c.q), h("div", { class: "prose", style: { marginTop: "10px" }, html: c.a }))));
          el.append(wrap, h("div", { class: "note" }, h("span", { html: `There are ${LL.vivaCards(D).length} cards in <a href="#/viva">viva mode</a>, and a one-page <a href="#/cheat">cheat sheet</a> you can print.` })));
        },
        code: ["docs/LIMITATIONS.md", "docs/EVAL_PROTOCOL.md"],
      },
    ],
    quiz: [
      { q: "An examiner says: “Your CER on Gulf SADA is 22.3%, so the system fails.” Best answer?", options: ["“The data must be wrong.”", "“Yes, PR-03 is not met on SADA: the whole interval is above 15%. The fine-tune nearly halved the stock model's 41.5%, loops caused 17% of the remaining errors and the loop guard targets them; SADA is TV speech, a proxy for live streams.”", "“It is close enough.”", "“CER is not a good metric.”"], answer: 1, why: "Acknowledge, give the number and the verdict, say what was done and what remains. Never argue the metric after seeing the result: CER was fixed as primary in advance." },
      { q: "“Why not just use a commercial API?”", options: ["“They are all worse.”", "“That was concept 1: fastest to build, but no control over dialect spelling, streaming policy or hallucination filtering, and every streamer's audio goes to a third party. It is kept as the comparison system on the same audio.”", "“APIs do not support Arabic.”", "“Too expensive.”"], answer: 1, why: "The report compares three concepts. Deepgram Nova-3 is system 4 in the protocol, scored on the same sessions and clock." },
      { q: "“How do you know you didn't tune on the test set?”", options: ["“I was careful.”", "“Settings are chosen on dev only (rule R1), the protocol was frozen before any test streaming run and every change is listed; runs come from committed code with hashes, the first valid run is reported, and the pre-freeze offline runs are disclosed.”", "“There is no test set.”", "“The model was pre-trained.”"], answer: 1, why: "Point to written, dated rules and logs: EVAL_PROTOCOL.md, run.json hashes, the run inventory." },
      { q: "“Why is MSA worse after fine-tuning?”", options: ["“It isn't.”", "“A dialect fine-tune shifts the model towards dialect spelling and vocabulary. The loss is +0.6 points (CI +0.3 to +0.9), real but small, and MSA still meets PR-03 at 3.5%.”", "“FLEURS is broken.”", "“Random noise.”"], answer: 1, why: "Own the result, size it with the interval, and put it in context against the dialect gains." },
    ],
  });
})();
