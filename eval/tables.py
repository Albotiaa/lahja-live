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
from rapidfuzz.distance import Levenshtein

from eval.stats import bootstrap_rate, cluster_key, paired_delta, verdict
from lahja.config import ROOT
from lahja.delivery.normalise import for_scoring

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


def is_valid(d: Path) -> bool:
    m = json.loads((d / "metrics.json").read_text())
    if "valid" in m:
        return bool(m["valid"])
    sets = m.get("sets", {})   # offline runs: no failed utterances
    return all(not v.get("failures") for v in sets.values() if isinstance(v, dict))


def pick(role: str, prefix: str) -> Path | None:
    """The first valid finished run of a configuration (protocol rule R4).
    Several valid runs of one role need an explicit pin with a reason in
    results/tables/pins.yaml ({role: {run: <id>, reason: <text>}})."""
    pins = OUT / "pins.yaml"
    if pins.exists():
        pinned = (yaml.safe_load(pins.read_text()) or {}).get(role)
        if pinned:
            if not pinned.get("reason"):
                raise SystemExit(f"pin for {role} has no reason")
            return RUNS / pinned["run"]
    cands = [d for d in finished_runs() if d.name.split("-", 2)[2].startswith(prefix)]
    valid = [d for d in cands if is_valid(d)]
    if len(valid) > 1:
        raise SystemExit(f"{role}: {len(valid)} valid runs ({', '.join(d.name for d in valid)}); "
                         "pin one with a reason in results/tables/pins.yaml")
    return valid[0] if valid else None


def run_inventory() -> None:
    """Every run, valid or not, for the report appendix."""
    rows = []
    for d in sorted(RUNS.glob("*")):
        meta = json.loads((d / "run.json").read_text()) if (d / "run.json").exists() else {}
        done = (d / "metrics.json").exists() and bool(meta.get("finished"))
        rows.append([d.name, meta.get("started", ""), "yes" if done else "no",
                     ("yes" if is_valid(d) else "no") if done else "", (meta.get("git") or {}).get("commit", "")[:10],
                     "yes" if (meta.get("git") or {}).get("dirty") else "no"])
    write("run_inventory", ["Run", "Started", "Finished", "Valid", "Commit", "Dirty tree"], rows, {},
          "All evaluation runs, including invalid or aborted ones.")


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


def hyps(run: Path | None) -> list[dict]:
    if run is None:
        return []
    out = []
    for l in (run / "hyps.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if "word_edits" not in r:   # older runs: derive word counts from the stored texts
            rw, hw = for_scoring(r["ref"]).split(), for_scoring(r["hyp"]).split()
            r["word_edits"], r["word_ref"] = Levenshtein.distance(rw, hw), len(rw)
        out.append(r)
    return out


def ci_txt(ci) -> str:
    return f"{pc(ci[0])}–{pc(ci[1])}"


def offline_table() -> None:
    dia, sto = pick("offline-dialect", "offline-dialect"), pick("offline-stock", "offline-stock")
    hd, hs = hyps(dia), hyps(sto)
    rows, detail = [], {}
    for s in SETS:
        a = [r for r in hs if r["set"] == s]
        b = [r for r in hd if r["set"] == s]
        if not a or not b:
            continue
        key = cluster_key(s)
        sa, sb = bootstrap_rate(a), bootstrap_rate(b)
        cb = bootstrap_rate(b, key) if key else None
        d = paired_delta(a, b, key)
        dw = paired_delta(a, b, key, e="word_edits", n="word_ref")
        decide_ci = (cb or sb)["ci95"]
        rows.append([SET_LABEL[s], len(b), pc(sa["estimate"]), ci_txt(sa["ci95"]), pc(sb["estimate"]), ci_txt(sb["ci95"]),
                     f"{ci_txt(cb['ci95'])} ({cb['n_units']})" if cb else "n/a",
                     f"{100 * d['delta']:+.1f} [{100 * d['ci95'][0]:+.1f}, {100 * d['ci95'][1]:+.1f}]",
                     f"{d['p_signflip']:.4f}" if d["p_signflip"] >= 0.0001 else "<0.0001",
                     verdict(sb["estimate"], decide_ci, 0.15)])
        detail[s] = {"stock": sa, "dialect": sb, "dialect_cluster": cb, "delta_cer": d, "delta_wer": dw,
                     "stock_wer": bootstrap_rate(a, e="word_edits", n="word_ref"),
                     "dialect_wer": bootstrap_rate(b, e="word_edits", n="word_ref")}
    write("offline_baselines", ["Test set", "Utterances", "Stock CER %", "95% CI", "Dialect CER %", "95% CI (utterances)",
                                "95% CI (clusters, n)", "Δ CER pts [95% CI]", "p (sign-flip)", "PR-03 (≤15%)"], rows,
          {"stock": sto, "dialect": dia},
          "Offline, one pass per utterance, greedy, Arabic forced, no timestamps; CER pooled over the set after scoring "
          "normalisation. Intervals: percentile bootstrap (10,000 resamples) over utterances and, where a grouping exists, "
          "over clusters (FLEURS: same sentence; Casablanca: same source video). Where no speaker or episode ids exist "
          "(SADA, Mixat), utterances that share them are treated as independent, so the intervals understate uncertainty; "
          "they describe this test split, not the variety in general. Δ = dialect − stock on the same utterances: paired "
          "bootstrap over clusters (utterances where none exist) and a two-sided sign-flip randomisation test (10,000 "
          "flips). PR-03 verdict (pre-registered): met if the whole 95% CI (clusters where available) is ≤ 15%, not met "
          "if it is wholly above, otherwise inconclusive.")
    (OUT / "offline_baselines_detail.json").write_text(json.dumps(detail, indent=1, default=float))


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
    run_inventory()
    offline_table()
    stream_table()


if __name__ == "__main__":
    main()
