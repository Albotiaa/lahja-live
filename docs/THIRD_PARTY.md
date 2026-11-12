# Third-party material

For template Section 12.2: what Lahja Live reuses, from where, under which
licence, and what is original. Everything not listed here is original to the
project.

## Models

| Item | Source | Licence | Use |
|---|---|---|---|
| Whisper large-v3-turbo | `openai/whisper-large-v3-turbo` | MIT | Stock baseline |
| Dialect checkpoint | `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2` | Per model card | Recogniser; training data not documented (see LIMITATIONS) |
| Silero VAD v5 | `silero-vad` (PyPI) | MIT | Speech detection |

## Datasets (not redistributed; manifests only)

| Set | Source | Licence |
|---|---|---|
| SADA (test, validation) | `MohamedRashad/SADA22` re-upload of SDAIA SADA | CC BY-NC-SA 4.0 |
| Casablanca UAE, Egypt | `UBC-NLP/Casablanca` | CC BY-NC-ND 4.0 |
| FLEURS Arabic | `google/fleurs` config `ar_eg` | CC BY 4.0 |
| Mixat (tri) | `sqrk/mixat-tri` | CC BY-NC-SA 4.0 |

## Critic skills and agents (`.claude/`)

Vendored at pinned commits for reviewing the project; not part of the shipped
system. Each modified file carries a notice stating what changed.

| File | Source and commit | Licence | Changes |
|---|---|---|---|
| `skills/grilling`, `skills/grill-me` | mattpocock/skills @ 5863806dd4e1 | MIT | None |
| `skills/scientific-critical-thinking` | K-Dense-AI/scientific-agent-skills @ 2d2065fb4520 | MIT | Removed figure generation (OpenRouter), self-citation and arXiv fetch; read-only tools; 3 of 8 references |
| `skills/statistical-analysis` | same | MIT | Removed install, Bayesian and self-citation sections and script references; read-only tools; 2 of 5 references |
| `agents/code-reviewer.md`, `agents/pr-test-analyzer.md` | anthropics/claude-plugins-official @ e0ab6e51219e, pr-review-toolkit | Apache-2.0 | None |
| `agents/silent-failure-hunter.md` | same | Apache-2.0 | Description and project-specific section rewritten; Sentry references removed |
| `agents/plan-critic.md` | EveryInc/compound-engineering-plugin @ d8f8e03237bd, ce-doc-review personas (adversarial, feasibility, scope guardian) | MIT | Wrapped in an agent with frontmatter and usage rules; persona text verbatim |
| `agents/asr-eval-critic.md` | Original | — | — |

## Libraries

Pinned in `requirements.lock` (generated from the virtualenv). Main ones:
mlx-whisper, MLX, PyTorch, silero-vad, FastAPI, uvicorn, websockets,
rapidfuzz, jiwer, pyarrow, soundfile, scipy.
