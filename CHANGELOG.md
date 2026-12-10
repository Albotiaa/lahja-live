# Changelog

Every change goes through a pull request on
[Albotiaa/lahja-live](https://github.com/Albotiaa/lahja-live). Commits are
merged with merge commits (never squashed or rebased) so that the commit
hashes recorded in `results/runs/*/run.json` stay valid. Problems found and
fixed are logged in `docs/ISSUES.md`; changes to the evaluation design in
`docs/EVAL_PROTOCOL.md` ("Changes after freezing").

## Unreleased

- [#16](https://github.com/Albotiaa/lahja-live/pull/16) Changelog, pull request template, protocol note on dev-set loops.
- [#17](https://github.com/Albotiaa/lahja-live/pull/17) Stable-draft and drafts-off display options; dev candidate queue (protocol C15).
- [#18](https://github.com/Albotiaa/lahja-live/pull/18) MANUAL.md (what the student does, step by step), progress page, recorder install from pyproject.
- [#19](https://github.com/Albotiaa/lahja-live/pull/19) Recording starts: 20 consulted creators; streamlink watcher (I-18); recordings on the progress page.
- [#20](https://github.com/Albotiaa/lahja-live/pull/20) Progress data as JSON for a live panel beside the chat (Claude Code mod `lahja-progress`, kept outside the repo).
- [#22](https://github.com/Albotiaa/lahja-live/pull/22) Final configuration frozen (protocol C16), deadline test-run subset (C17), exact run-name selection, VAD sweep, report generator and AI-writing check.
- [#23](https://github.com/Albotiaa/lahja-live/pull/23) Report Sections 4-10 rewritten after the humanizer and lint checks; template subsections; references [71]-[78]; I-17 logged.
- [#24](https://github.com/Albotiaa/lahja-live/pull/24) Report figures 6-8, pinned report tooling (matplotlib, python-docx), progress plan for the deadline runs.
- [#25](https://github.com/Albotiaa/lahja-live/pull/25) Report fact-check (I-19): overstatements corrected, evaluation caveats disclosed in LIMITATIONS.md.
- [#26](https://github.com/Albotiaa/lahja-live/pull/26) Report results narrative for streaming, ablation and capacity; stable drafts and commits coincide.
- [#27](https://github.com/Albotiaa/lahja-live/pull/27) Learning app (`learn/`): gamified, visual guide to how Lahja Live works, with quizzes, viva flashcards and a cheat sheet, built from the project's own code and results.
- [#28](https://github.com/Albotiaa/lahja-live/pull/28) Streaming test results (stream-final, deadline subset): all sets valid; tables, latency figure and report text.
- [#29](https://github.com/Albotiaa/lahja-live/pull/29) Deepgram run names (dev language checks, smoke test); progress panel needs a real key.
- [#30](https://github.com/Albotiaa/lahja-live/pull/30) Error analysis (9.7), phantom test result (6.0/h, PR-05 not met), Deepgram queue.
- [#31](https://github.com/Albotiaa/lahja-live/pull/31) Recorder: at most one capped recording per live session; report picks up Deepgram results.
- [#32](https://github.com/Albotiaa/lahja-live/pull/32) Deadline runs complete: loop-guard ablation, capacity, Deepgram language-mode check.
- [#33](https://github.com/Albotiaa/lahja-live/pull/33) Second report fact-check; cleaner drops bare punctuation (I-20); streaming-cost table matching fixed (I-21); protocol C18.
- [#34](https://github.com/Albotiaa/lahja-live/pull/34) Deepgram Nova-3 comparison on the test sessions; final report build for the deadline.
- [#35](https://github.com/Albotiaa/lahja-live/pull/35) Recorder stops stalled recordings; watcher kept awake with caffeinate (I-22).
- [#36](https://github.com/Albotiaa/lahja-live/pull/36) Final deliverables: Colab notebook with Gradio demo and Hugging Face Space app (`demo/`), report Sections 11-13, 4-page final report, submission checklist. Report claims fact-checked against the run logs (PR-05 target ≤ 1, pre-freeze exposure, latency verdicts, Deepgram comparison without a paired test).
- [#37](https://github.com/Albotiaa/lahja-live/pull/37) Demo redesign: blue and white Gradio 6 page with our own icons, live microphone captions through one `LiveSession` path shared with the notebook replay, three live figures, stock-vs-dialect comparison; `make submission` bundle.
- [#38](https://github.com/Albotiaa/lahja-live/pull/38) Submission: notebook word times read from the alignment heads in one extra pass (7.5× faster on Colab's transformers 5.24, same words), executed notebook, final report in `report/`, project page in `site/` (lahja-live.vercel.app), submission table in the README; repository made public.
- [#40](https://github.com/Albotiaa/lahja-live/pull/40) Faster live decoding in the Colab notebook and demo: one encoder run per pass shared with word timing, SDPA attention, a 0.4 s step over at most 8 s of audio, real-time replay that never hides queueing. On the T4 the median caption delay fell from 2.98/3.35/3.67 s to 1.03/1.24/1.21 s (SADA/Egyptian/UAE), rewrites did not rise, streamed CER about +1.8 pts on Casablanca UAE only (`results/tables/speedup_t4.md`). Re-executed notebook; both reports note it as post-freeze. Tags `submission-v1` (before) and `submission-v2` (after).
- [#41](https://github.com/Albotiaa/lahja-live/pull/41) Opening motion video for the presentation (`video/`, Remotion): real @talal_sam LIVE footage with Lahja Live's real captions, report numbers, synthesised sound design.
- [#39](https://github.com/Albotiaa/lahja-live/pull/39) Project page: the hero plays a real TikTok LIVE (@talal_sam, shown with permission) with the captions Lahja Live produced for it, and the demo section shows an annotated recording of the Colab demo on that held-out test stream (63 words, 2.5 s delay, 1.6% rewritten).

## Phase 6: run queues and results tables ([#6](https://github.com/Albotiaa/lahja-live/pull/6))

Tuning queue (development data only) and final-stage queue in protocol order;
results-table builder with cluster and block-bootstrap intervals, paired
deltas, pre-registered verdicts, and an inventory of every run.

## Phase 5: evaluation protocol ([#5](https://github.com/Albotiaa/lahja-live/pull/5))

Protocol frozen before any streaming test run, revised (C1 to C14) after a
plan critic and a statistics critic: decision rules, block bootstrap within
sessions, cluster and paired offline statistics, 3 h non-speech test half
with exact Poisson intervals, split cleaner tuning, room-tone pauses,
Deepgram language modes, run hashes, clean-tree and first-valid-run rules,
text leakage check (no overlap), neutral drafter for own recordings.

## Phase 4: critic gate fixes ([#4](https://github.com/Albotiaa/lahja-live/pull/4))

Three independent reviews (silent failures, correctness, security). Commit
policy no longer deletes repeated words; per-job retry and exposed engine
failures; stream key out of URLs and logs; input limits; errors surfaced to
the dashboard; strict run-integrity counters. ISSUES I-10 to I-15.

## Phase 3: evaluation tooling ([#3](https://github.com/Albotiaa/lahja-live/pull/3))

Streaming evaluation runner and sessions, forced alignment, non-speech set,
phantom-caption test and cleaner tuning, capacity test, Deepgram client,
correction page, recorder wrapper, tests.

## Phase 2: dashboard redesign ([#2](https://github.com/Albotiaa/lahja-live/pull/2))

Minimalist white-and-blue single screen; live 9:16 preview; one primary
action; setup checklist that ticks itself when the overlay connects; Arabic
and English.

## Phase 1: live path ([#1](https://github.com/Albotiaa/lahja-live/pull/1))

Server, decoding worker, cleaner and hub, overlay, first dashboard, replay
harness, offline baseline scorer.

## Phase 0: foundations (initial commit on `main`)

MLX backend with a single-pass decoder (0.40 to 0.62 s per pass on the M4
Pro), LocalAgreement-2, scoring normalisation, latency and stability
metrics, public data preparation, checkpoint conversion with strict checks,
vendored critic skills and agents.
