"""Build the results tables from results/runs/ (template Sections 9 and 10).

Each table is written as Markdown and CSV to results/tables/. Every table
names the run directory each number came from, so it can be traced
(template Section 12.4). By default the latest finished run of each kind is
used; results/tables/pins.yaml can pin a specific run id per role:

    offline-dialect: 20261112-124021-offline-dialect-bbfcd911
    stream-baseline: ...

    python -m eval.tables
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import yaml

from lahja.config import ROOT

RUNS = ROOT / "results" / "runs"
OUT = ROOT / "results" / "tables"
SETS = ["gulf_sada22", "gulf_casablanca_uae", "egy_casablanca", "msa_fleurs", "cs_mixat_tri"]
SET_LABEL = {"gulf_sada22": "Gulf (SADA)", "gulf_casablanca_uae": "Gulf (Casablanca UAE)",
             "egy_casablanca": "Egyptian (Casablanca)", "msa_fleurs": "MSA (FLEURS)", "cs_mixat_tri": "Code-switch (Mixat)"}


def finished_runs() -> list[Path]:
    out = []
    for d in sorted(RUNS.glob("*")):
        if (d / "metrics.json").exists() and json.loads((d / "run.json").read_text()).get("finished"):
            out.append(d)
    return out


def pick(role: str, prefix: str) -> Path | None:
    pins = OUT / "pins.yaml"
    if pins.exists():
        pinned = (yaml.safe_load(pins.read_text()) or {}).get(role)
        if pinned:
            return RUNS / pinned
    cands = [d for d in finished_runs() if d.name.split("-", 2)[2].startswith(prefix)]
    return cands[-1] if cands else None


def metrics(d: Path | None) -> dict:
    return json.loads((d / "metrics.json").read_text()) if d else {}


def pc(x) -> str:
    return "" if x is None else f"{100 * x:.1f}"


def write(name: str, header: list[str], rows: list[list], sources: dict[str, Path | None], note: str = "") -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    src = "; ".join(f"{k}: `{v.name}`" for k, v in sources.items() if v)
    md = "\n".join(lines) + (f"\n\n{note}" if note else "") + f"\n\nSource runs: {src}\n"
    (OUT / f"{name}.md").write_text(md, encoding="utf-8")
    print(f"--- {name}\n{md}")


def offline_table() -> None:
    dia, sto = pick("offline-dialect", "offline-dialect"), pick("offline-stock", "offline-stock")
    md, ms = metrics(dia).get("sets", {}), metrics(sto).get("sets", {})
    rows = []
    for s in SETS:
        a, b = ms.get(s, {}), md.get(s, {})
        ci = lambda m: f"{pc(m['cer_ci95_utterance_bootstrap'][0])}–{pc(m['cer_ci95_utterance_bootstrap'][1])}" if m.get("cer_ci95_utterance_bootstrap") else ""
        rows.append([SET_LABEL[s], b.get("scored", ""), pc(a.get("cer")), ci(a), pc(a.get("wer")),
                     pc(b.get("cer")), ci(b), pc(b.get("wer")),
                     pc(b["cer"] - a["cer"]) if a.get("cer") is not None and b.get("cer") is not None else ""])
    write("offline_baselines", ["Test set", "Utterances", "Stock CER %", "95% CI", "Stock WER %",
                                "Dialect CER %", "95% CI", "Dialect WER %", "Δ CER (pts)"], rows,
          {"stock": sto, "dialect": dia},
          "Offline, one pass per utterance, greedy decoding, Arabic forced, no timestamps. CER/WER pooled over the set "
          "after scoring normalisation (report Section 4.5). CI: percentile bootstrap over utterances (2,000 resamples).")


def stream_table() -> None:
    run = pick("stream-baseline", "stream-baseline")
    m = metrics(run).get("sets", {})
    rows = []
    for s in SETS:
        v = m.get(s)
        if not v:
            continue
        rows.append([SET_LABEL[s], v["audio_min"], pc(v["cer"]), v["draft_latency_s"]["median"], v["draft_latency_s"]["p95"],
                     v["commit_latency_s"]["median"], v["commit_latency_s"]["p95"], pc(v["rewrite_share"]), pc(v["matched_share"])])
    write("streaming_mac", ["Test set", "Audio (min)", "CER %", "Draft median (s)", "Draft p95 (s)",
                            "Commit median (s)", "Commit p95 (s)", "Rewritten words %", "Ref words matched %"],
          rows, {"stream": run},
          "Streaming pipeline replayed at real time on the MacBook Pro M4 Pro (MLX). Latency is per matched reference "
          "word, from its forced-aligned end time to its first stable appearance (draft) or commit, on the capture clock.")


def main() -> None:
    offline_table()
    stream_table()


if __name__ == "__main__":
    main()
