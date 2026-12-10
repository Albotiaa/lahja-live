# Caption delay on the Colab T4: submitted vs fast decoding

Post-freeze engineering measurement, Colab T4, branch `speedup-t4` (notebook path only; not part of
the pre-registered evaluation in docs/EVAL_PROTOCOL.md). Audio: the 20 utterances per set that
Section 5 of the notebook loads, back to back with 0.5 s pauses, replayed in real time (a pass slower
than the step delays the next one). Delay = median time from the end of a word to its first display,
including the pass that found it. CER = committed words against the joined references, one stream per set.

| Set | Version | Audio s | Delay s | p90 delay s | Decode s | CER % | Rewritten % |
|---|---|---|---|---|---|---|---|
| Gulf (SADA) | submitted (1.0 s step, 15 s window) | 122 | 2.95 | 5.50 | 0.83 | 31.8 | 2.3 |
| Gulf (SADA) | fast, 0.4 s step, 8 s window | 122 | 1.20 | 3.12 | 0.35 | 29.1 | 0.6 |
| Gulf (SADA) | fast, 0.5 s step, 8 s window | 122 | 1.36 | 2.63 | 0.35 | 30.2 | 1.7 |
| Egyptian (Casablanca) | submitted | 63 | 3.61 | 9.50 | 1.19 | 31.6 | 0.0 |
| Egyptian (Casablanca) | fast, 0.4 s, 8 s | 63 | 1.61 | 3.28 | 0.45 | 26.5 | 2.0 |
| Egyptian (Casablanca) | fast, 0.5 s, 8 s | 63 | 1.57 | 3.37 | 0.49 | 26.5 | 0.7 |
| Gulf (Casablanca UAE) | submitted | 100 | 3.74 | 7.53 | 1.05 | 18.2 | 3.3 |
| Gulf (Casablanca UAE) | fast, 0.4 s, 8 s | 100 | 1.26 | 2.05 | 0.41 | 20.0 | 1.5 |
| Gulf (Casablanca UAE) | fast, 0.5 s, 8 s | 100 | 1.38 | 2.37 | 0.42 | 20.3 | 0.5 |

Rewritten words pooled over the three sets: submitted 2.19%, fast 0.4 s 1.31%, fast 0.5 s 0.94%.

Offline accuracy check (Section 5, 20 utterances per set) with the fast decoder: dialect CER
31.7 / 29.6 / 18.3 vs 31.2 / 29.6 / 18.5 submitted (SADA / Egyptian / UAE); stock unchanged.

First, smaller run (5 utterances per set, notebook Section 6): delay 2.96 -> 1.17, 4.43 -> 1.52,
4.26 -> 1.57 s (SADA / Egyptian / UAE).

## Run 2: clean Run all of the final notebook (commit bed5894), saved as the executed notebook

| Set | Version | Audio s | Delay s | Decode s | CER % | Rewritten % |
|---|---|---|---|---|---|---|
| Gulf (SADA) | submitted | 122 | 2.98 | 0.83 | 30.6 | 1.7 |
| Gulf (SADA) | fast (0.4 s, 8 s) | 122 | 1.03 | 0.33 | 31.7 | 1.7 |
| Egyptian (Casablanca) | submitted | 63 | 3.35 | 0.99 | 23.7 | 0.7 |
| Egyptian (Casablanca) | fast | 63 | 1.24 | 0.40 | 29.2 | 0.7 |
| Gulf (Casablanca UAE) | submitted | 100 | 3.67 | 0.96 | 17.3 | 2.9 |
| Gulf (Casablanca UAE) | fast | 100 | 1.21 | 0.38 | 19.1 | 2.4 |

Delay ratio submitted / fast: 2.89 (SADA), 2.70 (Egyptian), 3.03 (UAE).

## Reading the two runs

- Caption delay: 2.2-3.0x lower in both runs, on every set. Robust.
- Streamed CER on a single 1-2 minute stream is noisy between runs, because real-time replay sizes each
  chunk by the measured GPU time, so buffer boundaries differ run to run. The unchanged submitted version
  itself gave 31.6% and 23.7% on the Egyptian stream in the two runs. Averaged over both runs:
  SADA 31.2 -> 30.4, Egyptian 27.7 -> 27.9 (no change within the noise), UAE 17.8 -> 19.6 (+1.8 in both
  runs: the one consistent cost).
- Offline decoding (Section 5, one pass per utterance) is unchanged by the fast decoder, so the UAE cost
  comes from the shorter step and window, not from the attention or encoder changes.
- A 12 s window with the 0.4 s step (run 1 session) did not recover UAE CER (20.0) and was slower
  (delay 1.45 / 2.27 / 1.55 s), so the 8 s window was kept.
