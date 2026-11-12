// Chapter 11: engineering quality (history, critic gates, issue log, security, evaluation integrity).
(() => {
  "use strict";
  const { h, s, svgBox, seg } = LL.u;

  const HISTORY = [
    ["Phase 0", "Foundations", "MLX backend with a single-pass decoder (0.40 to 0.62 s per pass on the M4 Pro), LocalAgreement-2, scoring normalisation, latency and stability metrics, public data preparation, checkpoint conversion with strict checks, vendored critic skills and agents.", "Initial commit on main"],
    ["#1", "Live path", "FastAPI server, decoding worker, Silero VAD cuts, rolling buffer, LocalAgreement-2 commits, cleaner and hub, transparent 9:16 overlay with two RTL lines and bidi isolation, first dashboard, real-time replay harness, offline baseline scorer.", "Four-utterance Egyptian recording replayed through a fresh server: 31 passes, 0 errors."],
    ["#2", "Dashboard redesign", "Minimalist white-and-blue single screen: live 9:16 preview, one primary action, a setup checklist that ticks itself when the overlay connects, Arabic and English UI.", "Style changes reach the preview in 19–23 ms (PR-07 target 1 s)."],
    ["#3", "Evaluation tooling", "Streaming evaluation runner and sessions, forced alignment (MMS-300m), non-speech set, phantom-caption test and cleaner tuning, capacity test, Deepgram client, correction page, recorder wrapper.", "31 tests passing."],
    ["#4", "Critic gate fixes", "Three independent reviews (silent failures, correctness, security): commit policy no longer deletes repeated words; per-job retry; stream key out of URLs and logs; input limits; errors surfaced to the dashboard; strict run-integrity counters (I-10 to I-15).", "53 tests passing; server log checked: no key present."],
    ["#5", "Evaluation protocol", "Protocol frozen before any streaming test run, then revised (C1–C14) after a plan critic and a statistics critic: decision rules, block bootstrap, cluster and paired statistics, 3 h non-speech test half, exact Poisson, leakage check.", "Effect: MSA difference shown significant (+0.6 pts); UAE verdict becomes inconclusive."],
    ["#6", "Queues and tables", "Tuning queue (development data only), final-stage queue in protocol order, results tables with cluster and block-bootstrap intervals, paired deltas, pre-registered verdicts and an inventory of every run.", "—"],
    ["#16", "Changelog", "Changelog listing every PR, PR template (summary, verification, effect on evaluation), protocol note: the loop guard's motivation checked on dev data.", "Documentation only."],
    ["#17", "Draft stability", "Stable-draft and drafts-off display options after a dev analysis (38% of drafts rewritten; 97% seen in one pass only); dev candidate queue (C15).", "61 tests passing."],
    ["#18", "Manual", "MANUAL.md: everything only the student can do (API key, contacting creators, correcting transcripts, GPU account), progress page, recorder install.", "No effect on results."],
    ["#19", "Recording", "Recording of the own TikTok LIVE test set starts: 20 consulted creators, streamlink watcher that re-reads the consent file every cycle (I-18).", "streamlink reaches TikTok; first live capture pending."],
    ["#20", "Progress JSON", "The progress generator also writes results/progress.json for a live panel beside the chat.", "No effect on results."],
    ["#22", "Freeze", "configs/final.yaml frozen from development data (C16): stable drafts, no confidence threshold, block-list in whole-utterance mode, VAD 0.5 after a VAD sweep; a shortened deadline subset of test runs (C17).", "Chosen on dev runs only; recorded before any test run."],
    ["#23", "Report text", "Report Sections 4–10 rewritten after humanizer and lint checks; I-17 logged.", "No effect on results."],
    ["#24", "Figures", "Report figures, pinned report tooling, progress plan for the deadline runs.", "No effect on results."],
    ["#25", "Fact-check", "An independent critic checked the report against runs, manifests and code (I-19): overstatements corrected, evaluation caveats disclosed in LIMITATIONS.", "Each corrected sentence traced to its source file."],
    ["#26", "Results text", "Results narrative for streaming, ablation and capacity; stable drafts and commits coincide.", "Computed from the runs."],
  ];

  const ISSUES = [
    ["I-01", "data", "yt-dlp cannot record TikTok LIVE", "An open yt-dlp bug reports live rooms as “not currently live”.", "Use tiktok-live-recorder, with streamlink as fallback.", "Pending first consented recording."],
    ["I-02", "model", "Word times silently wrong", "The converted MLX checkpoint had no alignment heads, so times came from all heads of the last two layers.", "Converter writes the six heads into the weights; the backend refuses to start if loaded heads differ.", "Heads read back equal [[2,4],[2,11],[3,3],[3,6],[3,11],[3,14]]."],
    ["I-03", "performance", "2.4 s per pass", "transcribe() with word timestamps re-decoded the leftover tail, paying for several encoder runs.", "Own single pass: one encoder run, greedy decode, alignment reusing the encoder output.", "Median 0.40 s (1 s buffer) to 0.62 s (15 s); times match transcribe() within 0.02 s."],
    ["I-04", "model", "Mis-named layers could keep random weights", "The upstream converter loads weights with strict=False.", "tools/convert_mlx.py checks every parameter has a weight of the right shape.", "586 of 586 tensors matched for both checkpoints."],
    ["I-05", "tooling", "Import returned a function", "mlx_whisper re-exports a function named like its module.", "Import the module with importlib.import_module.", "Backend loads."],
    ["I-06", "model", "Repetition loops", "Whisper repeats a phrase until the token cap; 17% of SADA and 12% of Egyptian character errors offline.", "Loop guard: an n-gram repeated more than 3 times in a row is cut to 3; threshold fixed a priori.", "Unit tests; ablation with the guard off."],
    ["I-07", "data", "“غيرواضح” in SADA references", "An annotation token for “unclear”: 13 tokens in 11 of 639 test utterances.", "Left in the references (no scoring change after seeing results); stated in LIMITATIONS.", "—"],
    ["I-08", "silent", "Closed overlays still counted", "The caption socket noticed a closed page only when it next sent a message.", "The handler also waits on receive() and unsubscribes at once.", "Exactly one overlay counted after a reload."],
    ["I-09", "tooling", "Recorder install blocked", "Cloning and installing from GitHub was blocked by the coding agent's safety check.", "Student approved; installed from its pyproject.toml into its own virtualenv; records only consented creators.", "main.py -h runs."],
    ["I-10", "algorithm", "Commit policy deleted real words", "Duplicate check compared text only with no time limit; overlap cut used start times, which shift.", "Midpoint rule; duplicate check only within 0.3 s and never right after a flush.", "Three regression tests reproduce the critic's cases."],
    ["I-11", "security", "One client could starve the server", "Frames up to 1 MiB, audio faster than real time, unbounded queues, streams and overlays.", "Only 100 ms frames; ≤ 2 s ahead of real time; caps: 8 streams, 16 overlays, 8 queued utterances.", "tests/test_server.py (frame size, pacing)."],
    ["I-12", "security", "Stream key in URLs and logs", "The key was sent in URLs; a committed dev log contained a working key.", "Key in the first WebSocket message or a bearer header; log redaction; logs untracked; leaked stream deleted.", "Server log checked: key absent; test_keys_are_redacted_from_logs."],
    ["I-13", "silent", "Failing captions looked like silence", "Overlays ignored decode errors and the dashboard did not read the error count; an old socket could stop its replacement.", "Errors reach the dashboard (“Captions are failing”); each socket stops only its own session; a replaced tab is told (4409).", "Two server tests."],
    ["I-14", "silent", "Failures that could bias the evaluation", "One failing buffer discarded every stream's results; a dead engine looked healthy; missing counts read as zero.", "Per-job retry; failed finals commit shown drafts; /healthz 503 on engine death; strict integrity counters and a valid flag.", "53 tests; every metrics.json carries the counters."],
    ["I-15", "algorithm", "Smaller correctness gaps", "Delay counted decode time twice; block-list missed phrases split across updates; a missing list disabled filtering; mistyped --set keys ignored.", "Each fixed; block-list matched across commit/draft and the committed tail; missing lists and unknown keys raise.", "Regression tests."],
    ["I-16", "tooling", "A killed process looked successful", "In cmd | grep | tail the exit status was tail's; buffered output was lost.", "Re-run unbuffered with the real exit code; output files checked by row count.", "Alignment row counts match manifests."],
    ["I-17", "tooling", "Queue waits never ended", "until ! pgrep -f stream_eval matched the waiting shell itself, whose command line contains the pattern.", "Wait on the job's process id (while kill -0 $PID) instead of a name pattern.", "Queues advance; long queues run detached."],
    ["I-19", "integrity", "The report draft overstated the evaluation", "Claims such as test sets “used once” or the clean-tree rule applied to every run; a tuning rule followed that had no answer; method details wrong.", "Text corrected; disclosures added to LIMITATIONS (Evaluation process); recording length measured by decoding the audio.", "Fact-check by an independent asr-eval-critic agent; each sentence traced to its source."],
    ["I-18", "data", "Recorder could not reach live rooms", "Its HTTPS client tried IPv6 (hangs here); a third-party signing service closed connections.", "Forced IPv4; primary recorder switched to streamlink's TikTok plugin, checking consented creators every 5 min.", "streamlink reports offline creators correctly; first live capture pending."],
  ];

  LL.chapter({
    id: 11, short: "Engineering quality", title: "Engineering quality", minutes: 16,
    summary: "Pull-request history, critic gates, the issue log as stories, security fixes and evaluation integrity.",
    intro: "Examiners look for evidence that you found and fixed your own problems, and that the numbers cannot have been nudged. The project kept that evidence: every change is a pull request, every problem is in docs/ISSUES.md, and the evaluation rules were frozen before the test runs.",
    sections: [
      {
        title: "A history in pull requests",
        body: `<p>Every change goes through a pull request and is merged with a merge commit, never squashed, so the commit hashes recorded in each run's <code>run.json</code> stay valid. Click a step.</p>`,
        viz(el) {
          const { wrap, svg } = svgBox(900, 110);
          const info = h("div", { class: "explain" });
          const n = HISTORY.length, X = i => 40 + i * (820 / (n - 1));
          s("line", { x1: X(0), x2: X(n - 1), y1: 40, y2: 40, stroke: "#dbe6fe", "stroke-width": 4 }, svg);
          const dots = HISTORY.map((hh, i) => {
            const g = s("g", { class: "hot", tabindex: 0 }, svg);
            const c = s("circle", { cx: X(i), cy: 40, r: 13, fill: "#fff", stroke: "#2563eb", "stroke-width": 2 }, g);
            s("text", { x: X(i), y: 44, "text-anchor": "middle", "font-size": 9.5, "font-weight": 650, fill: "#1d4ed8", text: hh[0].replace("Phase ", "P") }, g);
            s("text", { x: X(i), y: 76, "text-anchor": "middle", "font-size": 10, fill: "#667085", text: hh[1].split(" ")[0] }, g);
            const pick = () => { dots.forEach(d => { d.setAttribute("fill", "#fff"); }); c.setAttribute("fill", "#dbe6fe"); info.innerHTML = `<b>${hh[0]} · ${hh[1]}.</b> ${hh[2]}<div class="muted small" style="margin-top:6px">Verification: ${hh[3]}</div>`; };
            g.addEventListener("click", pick); g.addEventListener("keydown", e => { if (e.key === "Enter") pick(); });
            return c;
          });
          el.append(h("div", { class: "panel white" }, wrap), info);
          svg.querySelectorAll("g")[4].dispatchEvent(new Event("click"));
        },
        code: ["CHANGELOG.md", ".github/pull_request_template.md"],
      },
      {
        title: "Critic gates",
        body: `<p>At the end of a build phase, independent reviewers read the changed code with one lens each, and before the evaluation design was frozen, two more reviewed the protocol. Every confirmed finding gets a fix, usually a regression test, and a row in the issue log.</p>`,
        viz(el) {
          const { wrap, svg } = svgBox(900, 220);
          const box = (x, y, w, hh, t, sub, fill) => { s("rect", { x, y, width: w, height: hh, rx: 12, fill: fill || "#fff", stroke: "#d0d5dd" }, svg); s("text", { x: x + w / 2, y: y + hh / 2 - 2, "text-anchor": "middle", "font-size": 12.5, "font-weight": 600, fill: "#0a0f1f", text: t }, svg); if (sub) s("text", { x: x + w / 2, y: y + hh / 2 + 14, "text-anchor": "middle", "font-size": 10.5, fill: "#667085", text: sub }, svg); };
          const arr = d => s("path", { d, fill: "none", stroke: "#93b4fb", "stroke-width": 2 }, svg);
          box(10, 85, 140, 50, "Build phase", "a pull request");
          box(200, 10, 200, 44, "Silent-failure hunter", "swallowed errors", "#eff4ff");
          box(200, 62, 200, 44, "Correctness critic", "reproduces bugs", "#eff4ff");
          box(200, 114, 200, 44, "Security critic", "keys, limits, inputs", "#eff4ff");
          box(200, 166, 200, 44, "Plan + statistics critics", "protocol C1–C14", "#eff4ff");
          box(450, 85, 160, 50, "Fix + regression test", "e.g. tests/test_policy.py");
          box(660, 60, 220, 44, "docs/ISSUES.md", "issue, cause, fix, verification");
          box(660, 116, 220, 44, "asr-eval-critic", "checks every run for leakage");
          arr("M150 110 H175 V32 H200"); arr("M175 84 H200"); arr("M175 110 V136 H200"); arr("M175 136 V188 H200");
          arr("M400 32 H425 V110 H450"); arr("M400 84 H425"); arr("M400 136 H425"); arr("M400 188 H425 V110");
          arr("M610 100 H635 V82 H660"); arr("M610 120 H635 V138 H660");
          el.append(h("div", { class: "panel white" }, wrap), h("div", { class: "stat-row", style: { marginTop: "12px" } },
            h("div", { class: "stat" }, h("span", null, "Issues logged"), h("b", null, "19"), h("span", null, "I-01 to I-19")),
            h("div", { class: "stat" }, h("span", null, "From the first critic gate"), h("b", null, "I-10 to I-15"), h("span", null, "plus the report fact-check, I-19")),
            h("div", { class: "stat" }, h("span", null, "Protocol revisions"), h("b", null, "C1–C17"), h("span", null, "all before test streaming")),
            h("div", { class: "stat" }, h("span", null, "Tests"), h("b", null, "31 → 53 → 61"), h("span", null, "#3 → #4 → #17"))));
        },
        code: [".claude/agents/", "docs/THIRD_PARTY.md (critic skills and agents)"],
      },
      {
        title: "The issue log as stories",
        body: `<p>Each row of <code>docs/ISSUES.md</code> is a short story you can tell: symptom, cause, fix, proof. Filter by kind and click a card to turn it over.</p>`,
        viz(el) {
          const grid = h("div", { style: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(250px, 1fr))", gap: "10px" } });
          const tags = { model: "Model", performance: "Performance", algorithm: "Algorithm", security: "Security", silent: "Silent failure", integrity: "Integrity", data: "Data", tooling: "Tooling" };
          const draw = f => {
            grid.innerHTML = "";
            ISSUES.filter(x => f === "all" || x[1] === f).forEach(([id, kind, title, cause, fix, ver]) => {
              let flipped = false;
              const body = h("div");
              const card = h("button", { type: "button", class: "req", style: { minHeight: "150px", display: "flex", flexDirection: "column", gap: "6px" } });
              const paint = () => {
                card.innerHTML = "";
                card.append(h("div", { style: { display: "flex", justifyContent: "space-between", gap: "8px" } }, h("b", null, id), h("span", { class: "pill blue" }, tags[kind])));
                if (!flipped) card.append(h("div", { style: { fontWeight: 600, fontSize: "14px", color: "#0a0f1f" } }, title), h("div", { class: "muted" }, cause), h("div", { class: "muted small", style: { marginTop: "auto" } }, "Click for the fix"));
                else card.append(h("div", null, h("b", { style: { color: "#0a0f1f", display: "inline" } }, "Fix: "), fix), h("div", { class: "muted small", style: { marginTop: "auto" } }, h("b", { style: { display: "inline", color: "#667085" } }, "Proof: "), ver));
                card.classList.toggle("on", flipped);
              };
              card.onclick = () => { flipped = !flipped; paint(); };
              paint();
              grid.append(card);
            });
          };
          el.append(seg([["all", "All"], ...Object.entries(tags)], "all", draw), h("div", { style: { marginTop: "12px" } }, grid));
          draw("all");
        },
        code: ["docs/ISSUES.md"],
      },
      {
        title: "Security: before and after",
        body: `<p>The security critic treated the server as something a stranger could reach. Each row is a threat it raised and the defence now in <code>lahja/server.py</code>.</p>`,
        viz(el) {
          const rows = [
            ["Key leaks through URLs and logs", "Key in the query string, written to access logs; a committed dev log held a working key", "First-message WebSocket auth, bearer header for REST, <code>RedactKeys</code> log filter, logs untracked, leaked stream deleted (I-12)"],
            ["Huge or malformed audio", "Frames up to 1 MiB accepted", "Only 3,200-byte frames (100 ms); anything else closes the socket with 4400 (I-11)"],
            ["Audio faster than real time", "A client could flood the decoder", "Audio may run at most 2 s ahead of wall-clock time (<code>pace_slack_s</code>), else close 4408"],
            ["Unbounded growth", "Unlimited streams, overlays and queued utterances", "Caps: 8 live streams, 16 overlays per stream, 8 queued utterances (overflow counted), hub queues of 256 drop the oldest"],
            ["Host header tricks", "Any Host accepted", "TrustedHostMiddleware allow-list (127.0.0.1, localhost)"],
            ["Debug features in production", "Ephemeral streams, named raw logs, detailed health for anyone", "Only with <code>server.allow_eval</code>; the default config has it off"],
            ["Error details to the public", "Overlays are semi-public pages", "Overlays get only an error code; details go to the authenticated dashboard (I-13)"],
          ];
          const t = h("table", { class: "tbl" });
          t.append(h("tr", null, h("th", null, "Threat"), h("th", null, "Before"), h("th", null, "Now")));
          rows.forEach(r => t.append(h("tr", null, h("td", { style: { fontWeight: 600 } }, r[0]), h("td", { class: "muted" }, r[1]), h("td", { html: r[2] }))));
          el.append(t);
        },
        code: ["lahja/server.py", "tests/test_server.py", "configs/default.yaml server.*"],
      },
      {
        title: "Evaluation integrity: is this allowed?",
        body: `<p>The protocol separates data roles: <strong>test sets</strong> (frozen, reported numbers only), <strong>development sets</strong> (every setting is chosen here) and <strong>own recordings</strong> (consented, corrected by the student). Five run rules keep results honest: settings chosen on dev only (R1), ablations descriptive (R2), runs from committed code with hashes (R3), the first valid run is reported and every run listed (R4), and a fixed run order with a closing replay to expose drift (R5). Decide each case.</p>`,
        viz(el, { reward }) {
          const cases = [
            ["Choose the draft hold-back by comparing rewrite shares on the SADA test set.", false, "R1: settings are chosen on development data only. The hold-back sweep ran on gulf_sada22_dev and egy_casablanca_dev."],
            ["Mine the Arabic block-list from the non-speech tuning half.", true, "That is the design: mine on even tuning sessions, choose τ on odd ones, score the 3 h test half once."],
            ["Replay the final configuration three times and report the best run.", false, "R4: the reported run is the first valid run; the replays measure run-to-run noise and every run is listed in the inventory."],
            ["A test run reveals a bug; fix it and report the new test numbers as the system.", false, "Allowed only as a listed “change after freezing”, re-validated on development data before it can be reported (R1)."],
            ["Run the evaluation from a working tree with uncommitted edits.", false, "R3: evaluation scripts refuse a dirty tree, and every run records hashes of the scoring code, config and manifests. The offline stock baseline predates this rule and did run from a dirty tree: LIMITATIONS says so and plans a clean rerun."],
            ["Report a Gulf verdict by pooling SADA and Casablanca UAE.", false, "Every target is judged per test set; Gulf is reported as SADA and as Casablanca UAE, never pooled."],
            ["Say in the report that the offline baselines were run before the protocol was frozen.", true, "Required: the protocol's “Pre-freeze exposure” section records exactly that, and what it motivated (the loop guard)."],
          ];
          const wrap = h("div", { style: { display: "flex", flexDirection: "column", gap: "10px" } });
          cases.forEach(([q, ok, why], i) => {
            const fb = h("div", { class: "small", style: { marginTop: "6px" } });
            const yes = h("button", { class: "btn small", type: "button" }, "Allowed");
            const no = h("button", { class: "btn small", type: "button" }, "Not allowed");
            const answer = v => {
              yes.disabled = no.disabled = true;
              const right = v === ok;
              (v ? yes : no).classList.add("on");
              fb.innerHTML = `<b style="color:${right ? "#15803d" : "#dc2626"}">${right ? "Right." : "Not quite."}</b> ${why}`;
              if (right) reward.once(`integrity:${i}`, 5, "integrity call");
            };
            yes.onclick = () => answer(true); no.onclick = () => answer(false);
            wrap.append(h("div", { class: "panel white" }, h("div", { style: { fontWeight: 550 } }, q), h("div", { style: { display: "flex", gap: "8px", marginTop: "8px" } }, yes, no), fb));
          });
          el.append(wrap,
            h("div", { class: "note amber" }, h("span", { html: "<b>Disclosed, not hidden (LIMITATIONS, “Evaluation process”, after the I-19 fact-check).</b> Before the freeze both offline baselines decoded all five test sets and Egyptian test clips were used for speed profiling; the stock baseline ran from a dirty tree; the cleaner's 2% fallback was chosen after the sweep was seen (before any test run); dev data had no latency, so draft display was chosen on rewrites alone. Saying these first, in your own words, is stronger than being asked." })),
            h("div", { class: "note grey" }, h("span", { html: "<b>Leakage.</b> The dialect checkpoint's training data is undocumented. Every test reference was compared with its 54,533 training transcripts: no exact or near (CER &lt; 0.1) match on any set (<code>data/manifests/leakage.json</code>). Audio reused under another transcript would not be detected, so this is a lower bound; only own recordings made after July 2026 are known clean." })));
        },
        code: ["docs/EVAL_PROTOCOL.md (Run rules, Data)", "eval/runs.py", "eval/leakage.py"],
      },
    ],
    quiz: [
      { q: "Why are pull requests merged with merge commits rather than squashed?", options: ["GitHub requires it", "So the commit hashes recorded in each run's run.json stay valid and every result can be traced to the exact code", "To make the history shorter", "Squashing loses tests"], answer: 1, why: "Runs record the git commit they came from. Squashing or rebasing would rewrite those hashes." },
      { q: "Which issue was a security finding?", options: ["I-03 (2.4 s per pass)", "I-12 (stream key in URLs and logs)", "I-06 (repetition loops)", "I-07 (غيرواضح in references)"], answer: 1, why: "I-11 and I-12 came from the security critic: input limits, and moving the key out of URLs and logs." },
      { q: "What does rule R4 say?", options: ["Ablations get p-values", "The reported run is the first valid run of each configuration, and every run, valid or not, is listed", "Only Mac runs count", "Runs must be repeated until CER improves"], answer: 1, why: "It prevents picking the best of several runs. The run inventory table lists all of them." },
      { q: "What did the text leakage check find, and what is its limit?", options: ["Five overlaps, which were removed", "No exact or near match against 54,533 training transcripts; it cannot detect the same audio transcribed differently, so it is a lower bound", "It was not run", "Leakage on SADA only"], answer: 1, why: "A clean text check does not prove clean audio. The limitation is stated in LIMITATIONS and the protocol." },
    ],
  });
})();
