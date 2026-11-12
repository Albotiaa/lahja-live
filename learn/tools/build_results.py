"""Results tables for the learning app -> learn/data/results.json

Reads (never writes) results/tables/*.json and results/runs/*/metrics.json,
hyps.jsonl, run.json in the main checkout, plus data/manifests/leakage.json.
Standard library only.

    nice -n 15 python3 learn/tools/build_results.py --root "/path/to/Lahja Live"
"""
from __future__ import annotations

import re

from common import REPO, RUNS, load_normaliser, parse_root, r, read_json, read_jsonl, write_json

SETS = ["gulf_sada22", "gulf_casablanca_uae", "egy_casablanca", "msa_fleurs", "cs_mixat_tri"]
LABEL = {
    "gulf_sada22": "Gulf (SADA)", "gulf_casablanca_uae": "Gulf (Casablanca UAE)",
    "egy_casablanca": "Egyptian (Casablanca)", "msa_fleurs": "MSA (FLEURS)", "cs_mixat_tri": "Code-switch (Mixat)",
    "gulf_sada22_dev": "Gulf (SADA) dev", "egy_casablanca_dev": "Egyptian dev", "msa_fleurs_dev": "MSA dev",
}


def cluster_of(set_id: str, row: dict, norm) -> str | None:
    """Same grouping as eval/stats.py cluster_key."""
    if set_id.startswith("msa_fleurs"):
        return "s:" + norm.for_scoring(row["ref"])
    if "casablanca" in set_id:
        return "v:" + re.split(r"[_-]", str(row["meta"]["seg_id"]))[0]
    return None


def offline(root, norm) -> dict:
    tdir = root / "results" / "tables"
    detail = read_json(tdir / "offline_baselines_detail.json")
    md = read_json(root / "results" / "runs" / RUNS["offline_dialect"] / "metrics.json")["sets"]
    ms = read_json(root / "results" / "runs" / RUNS["offline_stock"] / "metrics.json")["sets"]
    hd = {h["id"]: h for h in read_jsonl(root / "results" / "runs" / RUNS["offline_dialect"] / "hyps.jsonl")}
    hs = {h["id"]: h for h in read_jsonl(root / "results" / "runs" / RUNS["offline_stock"] / "hyps.jsonl")}
    rows, per_utt = [], {}
    for s in SETS:
        d = detail[s]
        cl = d["dialect_cluster"]
        ci_verdict = cl["ci95"] if cl else d["dialect"]["ci95"]
        lo, hi = ci_verdict
        verdict = "met" if hi <= 0.15 else ("not met" if lo > 0.15 else "inconclusive")
        ids = sorted(i for i in hd if hd[i]["set"] == s)
        # Share of the dialect checkpoint's character errors that come from looping
        # utterances (compression ratio > 2.4, the run's own loop marker).
        edits = sum(hd[i]["char_edits"] for i in ids)
        loop_edits = sum(hd[i]["char_edits"] for i in ids if (hd[i].get("compression_ratio") or 0) > 2.4)
        s_edits = sum(hs[i]["char_edits"] for i in ids)
        s_loop = sum(hs[i]["char_edits"] for i in ids if (hs[i].get("compression_ratio") or 0) > 2.4)
        rows.append({
            "set": s, "label": LABEL[s], "utterances": md[s]["utterances"], "audio_min": md[s]["audio_min"],
            "stock": {"cer": r(d["stock"]["estimate"]), "ci": [r(x) for x in d["stock"]["ci95"]],
                      "wer": r(d["stock_wer"]["estimate"]), "loops": ms[s]["loops_cr_gt_2.4"],
                      "cer_mean_utt": ms[s]["cer_mean_per_utterance"],
                      "loop_error_share": r(s_loop / s_edits if s_edits else 0)},
            "dialect": {"cer": r(d["dialect"]["estimate"]), "ci_utt": [r(x) for x in d["dialect"]["ci95"]],
                        "ci_cluster": [r(x) for x in cl["ci95"]] if cl else None,
                        "clusters": cl["n_units"] if cl else None,
                        "wer": r(d["dialect_wer"]["estimate"]), "loops": md[s]["loops_cr_gt_2.4"],
                        "cer_mean_utt": md[s]["cer_mean_per_utterance"],
                        "loop_error_share": r(loop_edits / edits if edits else 0)},
            "delta": {"cer": r(d["delta_cer"]["delta"]), "ci": [r(x) for x in d["delta_cer"]["ci95"]],
                      "p": d["delta_cer"]["p_signflip"], "relative": r(d["delta_cer"]["relative"]),
                      "units": d["delta_cer"]["n_units"]},
            "delta_wer": {"wer": r(d["delta_wer"]["delta"]), "ci": [r(x) for x in d["delta_wer"]["ci95"]]},
            "verdict": verdict, "verdict_ci": [r(lo), r(hi)],
        })
        # Per-utterance counts for the bootstrap animations (same units as eval/stats.py).
        cids, cmap, cl_idx = [], {}, []
        for i in ids:
            c = cluster_of(s, hd[i], norm)
            if c is not None:
                cl_idx.append(cmap.setdefault(c, len(cmap)))
        per_utt[s] = {
            "n": [hd[i]["char_ref"] for i in ids],
            "e_dialect": [hd[i]["char_edits"] for i in ids],
            "e_stock": [hs[i]["char_edits"] for i in ids],
            "cluster": cl_idx or None,
        }
        assert all(hd[i]["char_ref"] == hs[i]["char_ref"] for i in ids)
    return {"rows": rows, "per_utt": per_utt,
            "source": {"stock": RUNS["offline_stock"], "dialect": RUNS["offline_dialect"]}}


def offline_dev(root) -> dict:
    rd = root / "results" / "runs" / RUNS["offline_dialect_dev"]
    m = read_json(rd / "metrics.json")["sets"]
    hyps = read_jsonl(rd / "hyps.jsonl")
    out = {}
    for s, v in m.items():
        rows = [x for x in hyps if x["set"] == s]
        edits = sum(x["char_edits"] for x in rows)
        loop = sum(x["char_edits"] for x in rows if (x.get("compression_ratio") or 0) > 2.4)
        out[s] = {"label": LABEL[s], "utterances": v["utterances"], "cer": v["cer"], "wer": v["wer"],
                  "loops": v["loops_cr_gt_2.4"], "loop_error_share": r(loop / edits if edits else 0)}
    return out


def streaming(root) -> dict:
    out = {}
    for key, holdback, min_passes in (("stream_h0", 0.0, 1), ("stream_h03", 0.3, 1), ("stream_h06", 0.6, 1),
                                      ("stream_stable", 0.0, 2)):
        run = RUNS[key]
        if not (root / "results" / "runs" / run / "metrics.json").exists():
            continue   # still running
        m = read_json(root / "results" / "runs" / run / "metrics.json")
        cfg = (root / "results" / "runs" / run / "config.yaml").read_text(encoding="utf-8")
        hb = re.search(r"draft_holdback_s:\s*([0-9.]+)", cfg)
        mp = re.search(r"draft_min_passes:\s*([0-9]+)", cfg)
        assert hb and abs(float(hb.group(1)) - holdback) < 1e-9, f"{run}: holdback {hb and hb.group(1)}"
        # Runs made before the option existed (PR #17) used the default, 1.
        assert (int(mp.group(1)) if mp else 1) == min_passes, f"{run}: draft_min_passes {mp and mp.group(1)}"
        sets = {}
        for s, v in m["sets"].items():
            bb = v["block_bootstrap"]
            sets[s] = {"label": LABEL[s], "sessions": v["sessions"], "audio_min": v["audio_min"],
                       "cer": v["cer"], "wer": v["wer"], "rewrite": v["rewrite_share"], "passes": v["passes"],
                       "rewrite_ci": bb["rewrite_share"]["ci95"], "cer_ci": bb["cer"]["ci95"],
                       "per_session": {k: x["rewrite_share"] for k, x in v["per_session"].items()},
                       "valid": v["valid"]}
        a = m["all"]
        out[key] = {"run": run, "holdback_s": holdback, "draft_min_passes": min_passes, "sets": sets,
                    "all": {"rewrite": a["rewrite_share"], "rewrite_ci": a["block_bootstrap"]["rewrite_share"]["ci95"],
                            "cer": a["cer"], "sessions": a["sessions"], "audio_min": a["audio_min"],
                            "passes": a["passes"], "blocks": a["block_bootstrap"]["blocks"], "valid": a["valid"],
                            "latency_available": a["draft_latency_s"]["n"] > 0}}
    return out


def phantom(root) -> dict:
    m = read_json(root / "results" / "runs" / RUNS["phantom_tune"] / "metrics.json")
    p = m["poisson"]
    tune = read_json(root / "results" / "tables" / "cleaner_tuning.json")
    return {
        "run": RUNS["phantom_tune"], "hours": p["hours"], "events": p["events"], "rate": p["rate"],
        "ci95": p["ci95"], "upper1": p["upper95_one_sided"], "lower1": p["lower95_one_sided"],
        "verdict": m["pr05_verdict"], "by_kind": m["by_kind"], "words_per_hour": m["phantom_words_per_hour"],
        "on_screen_share": m["on_screen_share"], "sources": m["sources_with_phantom"],
        "sessions": [{"session": s["session"], "content_min": round(s["content_s"] / 60, 1), "captions": s["captions"],
                      "words": s["committed_words"], "kinds": s["kinds"]} for s in m["sessions"]],
        "tuning": {"hours": tune["hours"], "mined": tune["mined"], "sweep": tune["sweep"],
                   "recommended": tune["recommended"], "meets": tune["meets_pr05_on_tuning"],
                   "phantom_run": tune["phantom_run"], "speech_run": tune["speech_run"]},
    }


def spike(root) -> dict:
    s = read_json(root / "results" / "spike" / "mlx_turbo-dialectal-v2.json")
    return {"summary": s["summary"], "rows": [{"len": x["len_s"], "s": round(x["seconds"], 4), "words": x["n_words"]}
                                              for x in s["rows"]]}


def main() -> None:
    _, root = parse_root(__doc__)
    norm = load_normaliser()
    leak = read_json(root / "data" / "manifests" / "leakage.json")
    vad = root / "results" / "tables" / "vad_sweep.json"
    final_cfg = REPO / "configs" / "final.yaml"     # tracked in git: read from this checkout
    out = {
        "vad_sweep": read_json(vad) if vad.exists() else None,
        "final_config": final_cfg.read_text(encoding="utf-8") if final_cfg.exists() else None,
        "offline": offline(root, norm),
        "offline_dev": offline_dev(root),
        "streaming": streaming(root),
        "phantom": phantom(root),
        "spike": spike(root),
        "leakage": {"training_rows": leak["training_rows"], "near_threshold": leak["near_threshold"],
                    "sets": {k: {"utterances": v["utterances"], "exact": len(v["exact"]), "near": len(v["near"])}
                             for k, v in leak["sets"].items()}},
    }
    write_json("results.json", out)


if __name__ == "__main__":
    main()
