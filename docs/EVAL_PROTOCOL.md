# Evaluation protocol

Frozen before any streaming run on test data (template Section 8), then
revised once, still before any streaming test run, after review by a plan
critic and a statistics critic (changes C1 to C14 at the end).

## Questions

1. Does the dialect checkpoint transcribe Gulf, Egyptian and MSA speech
   better than stock Whisper large-v3-turbo? (offline, systems 1 vs 2)
2. What does streaming cost in accuracy, and what latency and stability does
   the pipeline reach? (system 2 offline vs system 3 streaming, same units)
3. How does the pipeline compare with a commercial streaming API on the same
   audio? (system 3 vs system 4)
4. Does the pipeline keep invented text off the screen on non-speech audio?
   (PR-05)
5. Which design choices matter? (ablations, descriptive)

## Data

| Role | Sets | Use |
|---|---|---|
| Test (frozen) | gulf_sada22, gulf_casablanca_uae, egy_casablanca, msa_fleurs, cs_mixat_tri; nonspeech_test (3 h: 1 h noise, 1 h instrumental music, 1 h room tone) | Reported numbers only |
| Development | gulf_sada22_dev, egy_casablanca_dev, msa_fleurs_dev; nonspeech_tune (1 h) | Every setting is chosen here |
| Own recordings | Consented TikTok LIVE recordings, corrected by the student | See "Own recordings" |

All verdicts from public sets are labelled **proxy (public data)**: they are
TV, varied recorded, read and podcast speech, not live streams. The text of
every test reference was compared with the checkpoint's 54,600 training
transcripts: no exact or near (CER < 0.1) match on any set
(`data/manifests/leakage.json`; audio reused under another transcript would
not be detected).

Latency uses forced-aligned reference word times; words with alignment score
below -4 or longer than 2 s are excluded from latency only (rule fixed before
any streaming result; the excluded share is reported per set).

## Systems

1. Stock large-v3-turbo, offline (one pass per utterance).
2. Dialect checkpoint, offline.
3. Lahja Live streaming pipeline (dialect checkpoint, Silero VAD,
   LocalAgreement-2, loop guard, cleaner), replayed at real time on the
   MacBook Pro M4 Pro, configuration `configs/final.yaml`.
4. Deepgram Nova-3 streaming, same sessions, same clock, same scoring;
   language mode chosen on development sets between one generic `ar` code
   (the same information Lahja Live has) and per-set dialect codes; both are
   reported if both are run. Interim results on, endpointing 300 ms, no
   keyterms (neither system gets vocabulary on public sets). Network round
   trip from the test machine is measured and reported with its latency.

All systems: same audio, same reference text, same `for_scoring`
normalisation. Streaming sessions: utterances of a set joined with 0.4 to
1.6 s pauses filled with room tone at about -55 dBFS, 3-minute sessions,
30 minutes of speech per set for systems 3 and 4 (10 sessions), 10 minutes
for ablations.

## Metrics

- **CER** (primary; PR-03 ≤ 15%) and WER (secondary), pooled. Streaming
  systems: committed words attributed to utterances by audio time and scored
  per utterance; the joined-session CER is reported alongside with the gap.
- **Draft latency** (PR-01: median ≤ 1.5 s, p95 ≤ 2.5 s) and **commit
  latency** (PR-02: median ≤ 3.0 s) per matched trusted reference word, with
  matched share, words, utterances and sessions. Exceedance shares P(draft >
  1.5 s), P(draft > 2.5 s), P(commit > 3.0 s) are the decision quantities
  (targets ≤ 50%, ≤ 5%, ≤ 50%).
- **Rewritten words** (PR-04 ≤ 5%).
- **Phantom captions per hour** of non-speech content (PR-05 ≤ 1), with
  phantom words per hour, on-screen share, and counts by kind and source.
- **Concurrent streams** meeting PR-01 (PR-06 ≥ 4; defined on an L4).
- **Style change to overlay** (PR-07 ≤ 1 s), measured in the browser.
- **Run integrity**: decoding errors, dropped or undecoded utterances, hub
  drops must be zero and harness send lag < 0.5 s for a run to be valid.

## Statistics

- Offline: percentile bootstrap (10,000) over utterances and, where a
  grouping exists, over clusters (FLEURS: same sentence; Casablanca: same
  source video). SADA and Mixat have no speaker or episode ids; their
  intervals are labelled as understating uncertainty.
- Offline paired comparison (Q1): paired bootstrap of the pooled-CER
  difference over clusters, and a two-sided sign-flip randomisation test.
  Decode failures count as empty hypotheses.
- Streaming (Q2, Q3, PR-01 to PR-04): block bootstrap of ~30 s blocks of
  utterances within each session, stratified by session; per-session values
  shown next to pooled ones. With 10 sessions per set a session-level
  bootstrap is reported as a check. Q2 pairs system 3 with system 2 scored on
  exactly the session utterances.
- Run-to-run variation: the final configuration is replayed three times on
  gulf_sada22 and egy_casablanca; the spread is the noise floor for
  ablations.
- PR-05: exact Poisson interval (Garwood).

## Decision rules

- Every target is judged **per test set** (Gulf is reported as SADA and as
  Casablanca UAE, never pooled). The point estimate is always shown.
- **met**: the whole 95% interval is on the passing side of the target;
  **not met**: the whole interval is on the failing side; otherwise
  **inconclusive**. Intervals: cluster bootstrap where clusters exist
  (offline), block bootstrap (streaming), exact Poisson (PR-05, using the
  one-sided 95% bound).
- "Met for every variety" requires each set to pass on its own (no
  adjustment needed). Claims like "met in 3 of 5" use Holm adjustment within
  the family of five sets. Families: Q1 ΔCER, Q2 streaming cost, Q3 ΔCER and
  Δlatency. All other intervals are estimates.
- CER is primary, WER secondary; this is not switched after seeing results.
- PR-01, PR-02, PR-06 measured on the Mac are labelled Mac and are not
  verdicts on the L4.

## Run rules

- R1 Settings are chosen on development data only. A change prompted by a
  test result is listed under "Changes after freezing" and re-validated on
  development data before it can be reported as the system.
- R2 Ablations on test sets are descriptive: paired differences with
  intervals, no p-values; differences smaller than the replay spread are
  "not distinguishable from replay noise".
- R3 Reported runs come from committed code (the evaluation scripts refuse a
  dirty tree) and record hashes of the scoring code, config and manifests.
- R4 The reported run is the first valid run of each configuration; every
  run, valid or not, is listed (`results/tables/run_inventory.md`).
- R5 Run order: final configuration first, ablations after, a replay of the
  final configuration at the end to expose drift.

## Tuning (development data only)

1. Streaming run on the three dev sets (final session format) and a phantom
   run on nonspeech_tune, both keeping raw engine logs.
2. `eval/tune_cleaner.py`: the Arabic block-list is mined on even tuning
   sessions (phrases seen at least twice); the word-probability threshold is
   chosen on odd tuning sessions as the smallest meeting PR-05 with the least
   real-word loss on dev speech.
3. Draft hold-back (0, 0.3, 0.6 s) is chosen on dev sessions as the smallest
   value bringing rewritten words to ≤ 5%, or the best available.
4. The chosen configuration is written to `configs/final.yaml` and committed
   before any test run.

## Ablations (test sets, 10 minutes per set, descriptive)

Each changes one setting from `configs/final.yaml`: decoding interval 1.0 s
and back-to-back (interval 0: on the Mac a pass takes 0.40 to 0.62 s, so
0.3 s is not achievable; passes per second are reported for every run);
loop guard off; draft hold-back off. Cleaner off is computed from the raw
engine logs of the final speech and phantom test runs (no new run).
Exploratory if time allows: added MUSAN noise at 10 and 5 dB SNR.

## Own recordings

Minimum: 30 minutes per variety from at least 3 creators, recorded and
corrected before the final report deadline; otherwise their omission is
recorded here and every verdict stays "proxy". Drafts for correction come
from a system outside the comparison (Whisper large-v3, not turbo), with a
permissive VAD (threshold 0.3, 300 ms padding) for segmentation; non-speech
segments are confirmed by listening. Streamer vocabulary comes from each
creator's own list before transcription. Results are reported per creator.

## Pre-freeze exposure

Before this protocol, systems 1 and 2 were run offline on all five test sets
(`results/runs/*offline-stock*`, `*offline-dialect*`). They motivated the loop
guard (repetition loops caused 17% of SADA and 12% of Egyptian character
errors; docs/ISSUES.md I-06). Its threshold (more than 3 repeats) was fixed a
priori. On the dev sets (`results/runs/20261112-134424-offline-dialect-dev-a7b6fa80`)
the motivation holds only partly: Egyptian dev has 3 looping utterances of
303, causing 13% of its character errors, while the SADA dev sample (233
utterances) and MSA dev have none.

## Descoped

- Attention-guided commit policy (report FR-03, Section 3.1.6): its reference
  implementation (SimulStreaming) runs on CUDA or CPU only and loads only
  OpenAI checkpoints; on Apple Silicon the only route (WhisperLiveKit) has its
  MLX path disabled by default. Deferred to an L4 session; until then only
  LocalAgreement-2 is evaluated.

## Changes after freezing (all before any streaming test run)

- C1 Decision rules section added (point estimate plus interval verdicts, per set).
- C2 Session pauses filled with room tone instead of digital silence.
- C3 Streaming sample raised to 30 minutes per set in 3-minute sessions for systems 3 and 4.
- C4 Streaming CIs by block bootstrap within sessions; Q2 scored on identical utterances.
- C5 nonspeech_test grown from 1 h to 3 h with sources disjoint from tuning.
- C6 Exact Poisson CIs and on-screen share for PR-05; hours count non-speech content only.
- C7 Cleaner tuning split into a mining part and a threshold-choice part.
- C8 Offline intervals over clusters where groupings exist; paired bootstrap and sign-flip test for Q1.
- C9 Deepgram language mode chosen on dev; round-trip time reported; timeouts fail a run.
- C10 Replays of the final configuration for a noise floor; first-valid-run rule; clean-tree rule.
- C11 0.3 s interval replaced by back-to-back; noise ablation made exploratory; cleaner-off computed offline.
- C12 Own-recording drafting and segmentation changed to avoid favouring the tested system.
- C13 Text-overlap leakage check run (none found).
- C14 Attention-guided policy formally descoped on the Mac.
- C15 Draft display candidates extended on development data after a dev
  analysis (`stream-dev-h0`: 38% of displayed drafts rewritten; 97% of
  rewritten words had been seen in only one pass, 62% were the last draft
  word): besides hold-back 0, 0.3 and 0.6 s, "stable drafts" (a draft shown
  only after two consecutive passes agree on it, `draft_min_passes: 2`), the
  same with 0.3 s hold-back, and "drafts off" (committed words only). Choice
  rule unchanged: the option meeting PR-04 on dev with the smallest draft
  latency, otherwise the best trade-off, stated as such.
- C16 Configuration frozen in `configs/final.yaml` from development data only.
  Draft display: stable drafts (`draft_min_passes: 2`, hold-back 0). It was
  the only candidate run that met PR-04 on dev (rewrites 1.2% SADA dev, 1.3%
  Egyptian dev, `stream-dev-stable`; hold-back 0/0.3/0.6 s: 38%/22%/15%).
  "Stable drafts + 0.3 s" and "drafts off" were not run: each can only delay
  drafts further, so neither can have a smaller draft latency, and the choice
  rule picks the smallest latency among options meeting PR-04. Cleaner: no
  word-probability threshold met PR-05 on the tuning half (best 6.1/h at 0.7,
  removing 18% of real dev words). The rule in Tuning step 2 had no fallback;
  the fallback adopted here, before any test run, caps real-word loss at 2%.
  Within the cap every threshold gives the same phantom rate (14.2/h with the
  block-list), so the threshold is 0. Block-list: "شنو", whole-utterance match
  (mined on the even part, seen 3 times). VAD threshold stays 0.5
  (`results/tables/vad_sweep.json`: no threshold up to 0.8 removes music
  detections, and speech kept falls).
- C17 Report deadline (issue #21). Before the course deadline a shortened set
  of test runs is made with `configs/final.yaml` (`scripts/queue_deadline.sh`):
  `stream-final` with the first 10 minutes per test set (sessions are built in
  seeded order, so it is the opening of the 30-minute sample),
  `phantom-test` on the first 60 minutes of `nonspeech_test`, the loop-guard
  ablation (10 minutes per set, as specified), and capacity with 1 and 2
  streams. These are the first valid runs of those names and are reported as
  such, labelled as the deadline subset. The full runs follow under new names
  (`stream-final-full`, 30 minutes per set; `phantom-test-full`, all 3 hours)
  and are reported alongside, not instead. The hold-back ablation is replaced
  by a stable-drafts ablation (`draft_min_passes: 1`), since the final
  configuration has no hold-back. Run selection matches run names exactly
  (a prefix match would mix `stream-final` with `stream-final-full`).
- C18 After the deadline runs, the cleaner drops words made only of
  punctuation (I-20: two bare full stops counted as phantom captions). The
  full runs (`*-full`, replays, ablations in `scripts/queue_final.sh`) use
  this cleaner; the deadline runs (C17) did not. Report both, labelled. H3
  keeps its original wording ("at a small latency cost"); a rewording made
  while `stream-final` was running was reverted. The latency cost of stable
  drafts is measured by `stream-abl-nostable` in the full queue.
