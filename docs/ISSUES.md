# Issues detected and resolution

Log for template Section 7. One row per problem found while building or
evaluating, including those raised by the critic gates. Columns follow the
template: issue, stage and cause, resolution, verification.

| ID | Issue | Stage / cause | Resolution | Verification |
|---|---|---|---|---|
| I-01 | yt-dlp cannot record TikTok LIVE (`not currently live` on live rooms) | Data acquisition; open yt-dlp issue #11921, fix PR unmerged | Use `tiktok-live-recorder`, with `streamlink` as fallback | Pending: first consented recording |
| I-02 | Converted MLX checkpoint has no alignment heads, so word times come from all heads of the last two layers | Model conversion; the converter sets heads only for OpenAI checkpoints | `tools/convert_mlx.py` writes the six heads from `generation_config.json` into the weights; the backend refuses to start if the loaded heads differ | Heads read back after loading equal `[[2,4],[2,11],[3,3],[3,6],[3,11],[3,14]]` |
| I-03 | One decoding pass took about 2.4 s regardless of buffer length (1 s or 15 s), too slow for a 0.5 s interval | Backend; with word timestamps on, `mlx_whisper.transcribe()` moves its seek pointer to the last word and decodes the leftover tail again, so each buffer cost several 0.37 s encoder runs. Profiling: encoder 0.37 s, greedy decode 0.1 s, alignment forward 0.01 s | Own single-pass decode: one encoder run, greedy decode, alignment reusing the encoder output (`lahja/backends/mlx_backend.py`) | Median pass 0.40 s (1 s buffer) to 0.62 s (15 s buffer) on the M4 Pro, `results/spike/mlx_turbo-dialectal-v2.json`; word times and probabilities match `transcribe()` to within 0.02 s |
| I-04 | Upstream MLX converter loads weights with `strict=False`, so a mis-named layer would silently keep random weights | Model conversion | `tools/convert_mlx.py` checks that every parameter has a weight of the right shape before loading | 586 of 586 tensors matched for both checkpoints |
| I-05 | `from mlx_whisper import transcribe` returns a function, not the module | Implementation; the package re-exports a function with the module's name | Import the module with `importlib.import_module` | Backend loads |
