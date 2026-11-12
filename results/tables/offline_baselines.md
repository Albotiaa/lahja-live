| Test set | Utterances | Stock CER % | 95% CI | Dialect CER % | 95% CI (utterances) | 95% CI (clusters, n) | Δ CER pts [95% CI] | p (sign-flip) | PR-03 (≤15%) |
|---|---|---|---|---|---|---|---|---|---|
| Gulf (SADA) | 639 | 41.5 | 35.4–48.7 | 22.3 | 19.1–26.3 | n/a | -19.2 [-26.6, -12.1] | <0.0001 | not met |
| Gulf (Casablanca UAE) | 813 | 25.0 | 22.4–28.0 | 15.3 | 14.3–16.4 | 14.3–16.5 (702) | -9.7 [-12.6, -7.1] | <0.0001 | inconclusive |
| Egyptian (Casablanca) | 834 | 23.8 | 21.9–25.9 | 21.2 | 19.2–23.6 | 19.1–23.6 (722) | -2.6 [-4.7, -0.5] | 0.0123 | not met |
| MSA (FLEURS) | 327 | 2.9 | 2.5–3.4 | 3.5 | 3.0–4.1 | 2.9–4.2 (239) | +0.6 [+0.3, +0.9] | 0.0002 | met |
| Code-switch (Mixat) | 138 | 13.9 | 11.2–17.2 | 10.4 | 8.9–12.0 | n/a | -3.5 [-6.4, -1.0] | 0.0054 | met |

Offline, one pass per utterance, greedy, Arabic forced, no timestamps; CER pooled over the set after scoring normalisation. Intervals: percentile bootstrap (10,000 resamples) over utterances and, where a grouping exists, over clusters (FLEURS: same sentence; Casablanca: same segment-id prefix, mostly single utterances). Where no speaker or episode ids exist (SADA, Mixat), utterances that share them are treated as independent, so the intervals understate uncertainty; they describe this test split, not the variety in general. Δ = dialect − stock on the same utterances: paired bootstrap over clusters (utterances where none exist) and a two-sided sign-flip randomisation test (10,000 flips). PR-03 verdict (pre-registered): met if the whole 95% CI (clusters where available) is ≤ 15%, not met if it is wholly above, otherwise inconclusive.

Source runs: stock: `20261112-130143-offline-stock-40f0bbe7`; dialect: `20261112-124021-offline-dialect-bbfcd911`
