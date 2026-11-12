| Test set | Sessions / min | CER % [95% CI] | Draft median s [CI] | Draft p95 s [CI] | Commit median s [CI] | Rewritten % [CI] | Ref words matched % | Valid run |
|---|---|---|---|---|---|---|---|---|
| Gulf (SADA) | 4 / 12.2 | 21.6 [18.0, 25.5] | 1.48 [1.42, 1.53] | 3.57 [2.86, 4.63] | 1.48 [1.44, 1.54] | 0.6 [0.2, 1.0] | 93.2 | yes |
| Gulf (Casablanca UAE) | 5 / 12.9 | 18.9 [17.1, 20.6] | 1.50 [1.45, 1.53] | 3.01 [2.81, 3.17] | 1.50 [1.45, 1.54] | 0.3 [0.0, 0.6] | 90.2 | yes |
| Egyptian (Casablanca) | 5 / 12.7 | 20.4 [18.1, 22.6] | 1.58 [1.53, 1.64] | 3.35 [3.03, 3.78] | 1.58 [1.53, 1.65] | 1.1 [0.4, 1.8] | 91.8 | yes |
| MSA (FLEURS) | 4 / 11.1 | 5.4 [4.2, 6.8] | 1.31 [1.29, 1.34] | 2.36 [2.05, 2.74] | 1.31 [1.29, 1.34] | 0.0 [0.0, 0.0] | 99.2 | yes |
| Code-switch (Mixat) | 4 / 11.0 | 13.8 [9.4, 18.3] | 1.34 [1.32, 1.36] | 2.08 [1.99, 2.22] | 1.35 [1.32, 1.37] | 1.0 [0.5, 1.4] | 97.5 | yes |

System 3, streaming pipeline replayed at real time on the MacBook Pro M4 Pro (MLX), configs/final.yaml. Proxy (public data). CER: committed words attributed to utterances by audio time. Latency per matched trusted reference word (forced-aligned end time to first stable appearance or commit, capture clock). Intervals: block bootstrap of ~30 s utterance blocks within sessions; run-to-run variation not included (see replays).

Source runs: final: `20261112-164906-stream-final-2724cf6c`
