# Limitations

Kept current during the build so the report's results and conclusion can
state them plainly. Each entry says what is limited, why, and what it affects.

## Hardware

- PR-01, PR-02 and PR-06 are defined on an NVIDIA L4. Until an L4 run is
  made, latency and capacity are reported for the MacBook Pro M4 Pro only
  and are not claims about the L4.
- The L4 backend (`lahja/backends/faster_whisper_backend.py`) is written but
  untested: it cannot run on Apple Silicon.
- The Mac backend decodes streams one after another (MLX has no batched
  decode with per-stream prompts), so Mac capacity understates what batching
  on a GPU would allow.
- Offline baseline speed (real-time factor) is not reported: the baselines
  shared the GPU with the forced aligner while they ran.

## Data

- **Possible test-set leakage.** The dialect checkpoint
  (`oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2`) was trained on
  `oddadmix/lahgtna-v3-small`, whose card names no sources or licence; the
  author's v1 notes admit train/test leakage. A text check found no exact or
  near (CER < 0.1) match between any test reference and the 54,600 training
  transcripts (nearest matches at normalised distance 0.55 to 0.63;
  `data/manifests/leakage.json`), but the same audio transcribed differently
  would not be detected, so this is a lower bound. Only own recordings made
  after July 2026 are known clean.
- **Proxy data.** All verdicts from public sets are proxies: the report
  defines its targets on recorded TikTok LIVE streams.
- **Statistical independence.** SADA and Mixat have no speaker or episode
  ids, so their intervals treat utterances that share a speaker as
  independent and understate uncertainty. Streaming intervals cover sampling
  of utterances within the sessions of one run; run-to-run variation is
  shown separately by replays.
- **Domain.** Public sets are TV (SADA), varied recorded speech (Casablanca),
  read Wikipedia sentences (FLEURS, MSA) and podcasts (Mixat), not live
  streams.
- **Licences.** SADA, Casablanca and Mixat are non-commercial; results are
  for research use only. MasriSpeech-Test and MIXAT (MBZUAI) were dropped
  because their cards state no usable licence; MGB-3 needs the official
  research licence and is not used unless it is obtained.
- **MSA set.** The report names Common Voice; FLEURS `ar_eg` (CC BY 4.0) is
  used as the MSA test set because Common Voice 27.0 is distributed only
  through Mozilla Data Collective under a personal account.

- **Reference artifacts.** SADA references keep the annotation token
  غيرواضح ("unclear") in 11 of 639 test utterances (13 tokens, about 0.2% of
  reference words); it was not removed, so Gulf (SADA) CER is very slightly
  pessimistic for every system alike.

## Method

- **Vocabulary prompt.** The dialect checkpoint was fine-tuned without
  previous-text prompts, so the effect of the vocabulary prompt (FR-05) has
  to be measured, not assumed.
