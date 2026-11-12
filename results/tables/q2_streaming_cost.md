| Test set | Utterances | Offline CER % (system 2) | Streaming CER % (system 3) | Cost of streaming, pts [95% CI] |
|---|---|---|---|---|
| Gulf (SADA) | 109 | 20.4 | 21.6 | +1.2 [-0.7, +3.7] |
| Gulf (Casablanca UAE) | 160 | 16.8 | 18.9 | +2.2 [+0.8, +3.5] |
| Egyptian (Casablanca) | 147 | 21.3 | 20.4 | -0.9 [-5.6, +2.4] |
| MSA (FLEURS) | 56 | 4.5 | 5.4 | +0.9 [+0.5, +1.2] |
| Code-switch (Mixat) | 46 | 9.8 | 13.8 | +4.0 [+1.1, +7.0] |

Same utterances, same reference, same normalisation: system 2 scored per utterance offline; system 3's committed words attributed to utterances by audio time. CI: paired block bootstrap within sessions.

Source runs: final: `20261112-164906-stream-final-2724cf6c`; offline: `20261112-124021-offline-dialect-bbfcd911`
