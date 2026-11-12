# Lahja Live

Real-time Arabic captions for TikTok LIVE, for viewers who watch on mute.
The streamer adds one overlay link to TikTok LIVE Studio or OBS; their
microphone goes to a Whisper large-v3-turbo model adapted to Gulf, Egyptian
and MSA Arabic, behind a streaming layer that turns it into word-by-word
captions; a cleaner keeps invented text off the screen; the overlay draws at
most two right-to-left lines in a safe band of the 9:16 frame.

AIN4312 course project. The design and requirements are in the project
report (Sections 1 to 4); this repository is the implementation and the
evaluation behind its results.

## Run it

```bash
make setup      # once: environment, model download and conversion (~5 GB)
make serve      # then open http://127.0.0.1:8765
```

Turn on captions in the dashboard, copy the overlay link, and add it as a
Link source in LIVE Studio or a Browser source in OBS (1080 × 1920). The setup
guide is at `/guide`.

## How it works

```
mic (browser) ─PCM 16 kHz, 100 ms─▶ gateway ─▶ Silero VAD ─▶ per-stream buffer
                                                              │ every interval
                 overlay pages ◀─ hub ◀─ cleaner ◀─ LocalAgreement-2 ◀─ Whisper (MLX / CTranslate2)
```

| Piece | Code |
|---|---|
| Recogniser backends | `lahja/backends/` (MLX on Apple Silicon; CTranslate2 for an NVIDIA L4) |
| VAD, buffers, commit policy, worker | `lahja/engine/` |
| Cleaner, normalisation, hub | `lahja/delivery/` |
| Server (FastAPI, WebSockets) | `lahja/server.py` |
| Overlay, dashboard, setup guide | `web/` |
| Evaluation | `eval/` |
| Recording and correction tools | `tools/` |

## Evaluate it

```bash
make data align         # public test sets, non-speech set, reference word times
make baselines          # offline: stock turbo vs dialect checkpoint
make stream             # streaming pipeline replayed at real time
make phantom            # phantom captions on non-speech audio
make tables             # results tables from results/runs/
```

Every run writes its config, git commit, machine and raw logs to
`results/runs/<run_id>/`. See `docs/REPRODUCE.md`.

## Documents

- `docs/ISSUES.md`: problems found and how they were resolved
- `docs/LIMITATIONS.md`: what the results do and do not show
- `docs/THIRD_PARTY.md`: models, datasets, code and critics reused, with licences
- `docs/REPRODUCE.md`: step-by-step reproduction
