| Test set | Requirement (decision quantity) | Estimate % [95% CI] | Verdict |
|---|---|---|---|
| Gulf (SADA) | PR-03 CER ≤ 15% | 21.6 [18.0, 25.5] | not met |
| Gulf (SADA) | PR-01 draft median ≤ 1.5 s (Mac) | 46.9 [41.5, 52.9] | inconclusive |
| Gulf (SADA) | PR-01 draft p95 ≤ 2.5 s (Mac) | 12.6 [8.0, 18.5] | not met |
| Gulf (SADA) | PR-02 commit median ≤ 3.0 s (Mac) | 8.2 [4.4, 13.5] | met |
| Gulf (SADA) | PR-04 rewritten ≤ 5% | 0.6 [0.2, 1.0] | met |
| Gulf (Casablanca UAE) | PR-03 CER ≤ 15% | 18.9 [17.1, 20.6] | not met |
| Gulf (Casablanca UAE) | PR-01 draft median ≤ 1.5 s (Mac) | 49.4 [45.5, 53.4] | inconclusive |
| Gulf (Casablanca UAE) | PR-01 draft p95 ≤ 2.5 s (Mac) | 10.7 [8.1, 13.6] | not met |
| Gulf (Casablanca UAE) | PR-02 commit median ≤ 3.0 s (Mac) | 5.2 [3.4, 7.1] | met |
| Gulf (Casablanca UAE) | PR-04 rewritten ≤ 5% | 0.3 [0.0, 0.6] | met |
| Egyptian (Casablanca) | PR-03 CER ≤ 15% | 20.4 [18.1, 22.6] | not met |
| Egyptian (Casablanca) | PR-01 draft median ≤ 1.5 s (Mac) | 58.2 [53.0, 62.9] | not met |
| Egyptian (Casablanca) | PR-01 draft p95 ≤ 2.5 s (Mac) | 12.3 [9.7, 15.1] | not met |
| Egyptian (Casablanca) | PR-02 commit median ≤ 3.0 s (Mac) | 7.8 [5.4, 10.3] | met |
| Egyptian (Casablanca) | PR-04 rewritten ≤ 5% | 1.1 [0.4, 1.8] | met |
| MSA (FLEURS) | PR-03 CER ≤ 15% | 5.4 [4.2, 6.8] | met |
| MSA (FLEURS) | PR-01 draft median ≤ 1.5 s (Mac) | 29.5 [25.3, 33.8] | met |
| MSA (FLEURS) | PR-01 draft p95 ≤ 2.5 s (Mac) | 4.0 [2.4, 6.2] | inconclusive |
| MSA (FLEURS) | PR-02 commit median ≤ 3.0 s (Mac) | 2.1 [1.0, 3.5] | met |
| MSA (FLEURS) | PR-04 rewritten ≤ 5% | 0.0 [0.0, 0.0] | met |
| Code-switch (Mixat) | PR-03 CER ≤ 15% | 13.8 [9.4, 18.3] | inconclusive |
| Code-switch (Mixat) | PR-01 draft median ≤ 1.5 s (Mac) | 29.8 [26.3, 32.8] | met |
| Code-switch (Mixat) | PR-01 draft p95 ≤ 2.5 s (Mac) | 2.0 [1.1, 3.0] | met |
| Code-switch (Mixat) | PR-02 commit median ≤ 3.0 s (Mac) | 0.9 [0.5, 1.3] | met |
| Code-switch (Mixat) | PR-04 rewritten ≤ 5% | 1.0 [0.5, 1.4] | met |

Verdicts by the pre-registered rule (docs/EVAL_PROTOCOL.md). Latency requirements are judged through exceedance shares: draft median ≤ 1.5 s ⇔ P(draft > 1.5 s) ≤ 50%; draft p95 ≤ 2.5 s ⇔ P(draft > 2.5 s) ≤ 5%; commit median ≤ 3 s ⇔ P(commit > 3 s) ≤ 50%. Mac verdicts are not verdicts on the NVIDIA L4 named in the report.

Source runs: final: `20261112-164906-stream-final-2724cf6c`
