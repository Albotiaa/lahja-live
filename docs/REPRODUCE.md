# Reproducing the results

For template Section 12. Everything below runs on a Mac with Apple Silicon
(developed on a MacBook Pro M4 Pro, 24 GB, macOS 26). L4 runs are listed
separately once made.

## 1. Environment

```bash
make setup
```

- Python 3.13.5, dependencies pinned in `requirements.lock`.
- Models: `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2` and
  `openai/whisper-large-v3-turbo`, converted to MLX float16 by
  `tools/convert_mlx.py`, which checks that all 586 tensors load and writes
  the alignment heads into the weights.
- Forced aligner: `ctc-forced-aligner` from
  `git+https://github.com/MahmoudAshraf97/ctc-forced-aligner` (0.3.0) with
  `MahmoudAshraf/mms-300m-1130-forced-aligner`.

## 2. Data

```bash
make data
```

- Public sets: seeded (seed 4312) samples of official splits, about 60 min
  per test set and 20 min per dev set. Manifests in `data/manifests/` list
  every utterance with its source row and licence; audio is not
  redistributed.
- Non-speech set: 60 min tuning half and 3 h test half (equal parts noise,
  instrumental music, synthetic room tone), split by source file; no source
  is in both halves.
- Own recordings: consented creators only (`data/consent/creators.jsonl`,
  not in git), via `tools/record_live.py`, segmented and drafted by
  `tools/segment_recordings.py`, corrected in `tools/correct/`.

## 3. Runs

Follow `docs/EVAL_PROTOCOL.md`. In order:

```bash
make align baselines                     # reference word times; offline systems 1 and 2
python -m eval.prepare_nonspeech --extend-test 60    # non-speech test half to 3 h
python -m eval.leakage                   # text overlap with the checkpoint's training data
./scripts/queue_tuning.sh                # development data only: dev streaming, hold-back, phantom tuning
python -m eval.tune_cleaner --phantom-run <tune run> --speech-run <dev-h0 run> --write
# write configs/final.yaml, commit, then:
./scripts/queue_final.sh                 # test sets: final config, replays, phantom test, ablations, capacity
```

Each run directory holds `config.yaml` (fully resolved), `run.json` (git
commit, dirty flag, machine, start and finish), `metrics.json`, and the raw
material the metrics were computed from (`hyps.jsonl`, caption events, raw
engine logs). The cleaner threshold and block-list are tuned with
`eval/tune_cleaner.py` on the non-speech tuning half and speech dev sets only.

## 4. Tables

```bash
make tables
```

Rebuilds every table in `results/tables/` from the run directories. Each
table cell names the run it came from.

## Seeds and determinism

- Sampling of test sets, session construction and the non-speech split use
  seed 4312.
- Decoding is greedy (temperature 0), so results are deterministic up to GPU
  floating-point differences; streaming results additionally depend on
  timing (when each decoding pass happens), which is why latency is reported
  as medians over many words.
