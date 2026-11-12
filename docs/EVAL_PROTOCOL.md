# Evaluation protocol

Frozen before any streaming run on test data (template Section 8). Changes
after this point are listed at the end with their reason.

## Questions

1. Does the dialect checkpoint transcribe Gulf, Egyptian and MSA speech
   better than stock Whisper large-v3-turbo? (offline, systems 1 vs 2)
2. What does streaming cost in accuracy, and what latency and stability does
   the pipeline reach? (system 2 offline vs system 3 streaming)
3. How does the pipeline compare with a commercial streaming API on the same
   audio? (system 3 vs system 4, Deepgram Nova-3)
4. Does the pipeline keep invented text off the screen on non-speech audio?
   (PR-05)
5. Which design choices matter? (ablations and sweeps)

## Data

| Role | Sets | Use |
|---|---|---|
| Test (frozen) | gulf_sada22, gulf_casablanca_uae, egy_casablanca, msa_fleurs, cs_mixat_tri; nonspeech_test; own recordings when available | Reported numbers only; never used to choose any setting |
| Development | gulf_sada22_dev, egy_casablanca_dev, msa_fleurs_dev; nonspeech_tune | Choosing the cleaner threshold and block-list, draft hold-back and any other setting |

Test manifests are seeded samples (seed 4312) of official test splits;
latency uses forced-aligned reference word times, with words whose alignment
score is below -4 or longer than 2 s excluded from latency only (about 4% of
words; rule fixed before any streaming result).

## Systems

1. Stock large-v3-turbo, offline (one pass per utterance).
2. Dialect checkpoint, offline.
3. Lahja Live streaming pipeline (dialect checkpoint, VAD, LocalAgreement-2,
   loop guard, cleaner), replayed at real time on the MacBook Pro M4 Pro.
4. Deepgram Nova-3 streaming, same sessions, same clock, same scoring.

All systems: same audio, same reference text, same `for_scoring`
normalisation. Systems 3 and 4 run on the same sessions (utterances of a test
set joined with 0.4 to 1.6 s pauses into 5-minute sessions; 10 minutes per
set).

## Metrics

- **CER** (primary accuracy, PR-03 ≤ 15% per variety) and WER, pooled per
  set. Systems 1 and 2: per utterance. Systems 3 and 4: committed captions of
  a session against the joined reference.
- **Draft latency** (PR-01: median ≤ 1.5 s, p95 ≤ 2.5 s) and **commit latency**
  (PR-02: median ≤ 3.0 s) per matched, trusted reference word; the matched
  share is reported next to every latency figure.
- **Rewritten words** (PR-04 ≤ 5%).
- **Phantom captions per hour** of non-speech audio (PR-05 ≤ 1).
- **Concurrent streams** meeting PR-01 (PR-06 ≥ 4; defined on an L4).
- **Style change to overlay** (PR-07 ≤ 1 s), measured in the browser.
- Run integrity: decoding errors, dropped or undecoded utterances, hub drops
  and harness send lag must be zero (send lag < 0.5 s) for a run to count.

## Statistics

- 95% confidence intervals by bootstrap. Offline: resampling utterances.
  Streaming: resampling sessions (utterances inside a session are not
  independent). Where speaker or show ids exist (SADA dialect/gender
  metadata only; Casablanca and FLEURS have none), this is stated as a
  limitation rather than claimed.
- System comparisons on the same utterances or sessions use paired
  differences with a paired bootstrap CI; no p-values without a stated test.
- The number of comparisons is small and pre-listed here; anything else is
  labelled exploratory.

## Tuning (development data only)

1. Streaming run on the three dev sets and a phantom run on the tuning half,
   both keeping raw engine logs.
2. `eval/tune_cleaner.py` mines the Arabic block-list from the tuning half
   (phrases seen at least twice) and sweeps the word-probability threshold;
   the smallest threshold meeting PR-05 on the tuning half with the least
   real-word loss on dev speech is chosen.
3. Draft hold-back is chosen on dev sessions to bring rewritten words to
   ≤ 5% with the least added draft latency.
4. The chosen configuration is written to `configs/final.yaml` and committed
   before the test runs.

## Ablations and sweeps (test sets, reported as such)

Each changes one setting from `configs/final.yaml`: decoding interval (0.3,
0.5, 1.0 s), loop guard off, cleaner off, draft hold-back off, added noise at
10 and 5 dB SNR (MUSAN noise, test half). The vocabulary prompt is evaluated
only on own recordings, where streamer vocabulary exists.

## Hardware

All Mac results are labelled Mac. PR-01, PR-02 and PR-06 are not claimed as
met or missed for the L4 until an L4 run exists.

## Changes after freezing

None yet.
