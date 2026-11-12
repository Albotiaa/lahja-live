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

from eval.stats import block_bootstrap, bootstrap_rate, cluster_key, make_blocks, paired_delta, verdict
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
    # exact run name: a prefix match would let "stream-final" also pick up
    # "stream-final-full" or "offline-dialect" pick up "offline-dialect-dev"
    cands = [d for d in finished_runs() if d.name.split("-", 2)[2].rsplit("-", 1)[0] == prefix]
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
          "over clusters (FLEURS: same sentence; Casablanca: same segment-id prefix, mostly single utterances). Where no speaker or episode ids exist "
          "(SADA, Mixat), utterances that share them are treated as independent, so the intervals understate uncertainty; "
          "they describe this test split, not the variety in general. Δ = dialect − stock on the same utterances: paired "
          "bootstrap over clusters (utterances where none exist) and a two-sided sign-flip randomisation test (10,000 "
          "flips). PR-03 verdict (pre-registered): met if the whole 95% CI (clusters where available) is ≤ 15%, not met "
          "if it is wholly above, otherwise inconclusive.")
    (OUT / "offline_baselines_detail.json").write_text(json.dumps(detail, indent=1, default=float))


def _bb(v: dict, name: str):
    return (v.get("block_bootstrap") or {}).get(name)


def _ci_s(x) -> str:
    return f"{x['estimate']:.2f} [{x['ci95'][0]:.2f}, {x['ci95'][1]:.2f}]" if x else ""


def _ci_pc(x) -> str:
    return f"{100 * x['estimate']:.1f} [{100 * x['ci95'][0]:.1f}, {100 * x['ci95'][1]:.1f}]" if x else ""


def stream_table() -> None:
    run = pick("stream-final", "stream-final")
    m = metrics(run).get("sets", {})
    rows, acc = [], {}
    for s in SETS:
        v = m.get(s)
        if not v:
            continue
        cer, dmed, dp95, cmed, rw = (_bb(v, k) for k in ("cer", "draft_median", "draft_p95", "commit_median", "rewrite_share"))
        e15, e25, c30 = (_bb(v, k) for k in ("share_draft_gt_1_5", "share_draft_gt_2_5", "share_commit_gt_3_0"))
        rows.append([SET_LABEL[s], f"{v['sessions']} / {v['audio_min']}", _ci_pc(cer), _ci_s(dmed), _ci_s(dp95), _ci_s(cmed),
                     _ci_pc(rw), pc(v["matched_share"]), "yes" if v.get("valid") else "NO"])
        acc[s] = {
            "PR-03 CER ≤ 15%": (cer, verdict(cer["estimate"], cer["ci95"], 0.15) if cer else ""),
            "PR-01 draft median ≤ 1.5 s (Mac)": (e15, verdict(e15["estimate"], e15["ci95"], 0.5) if e15 else ""),
            "PR-01 draft p95 ≤ 2.5 s (Mac)": (e25, verdict(e25["estimate"], e25["ci95"], 0.05) if e25 else ""),
            "PR-02 commit median ≤ 3.0 s (Mac)": (c30, verdict(c30["estimate"], c30["ci95"], 0.5) if c30 else ""),
            "PR-04 rewritten ≤ 5%": (rw, verdict(rw["estimate"], rw["ci95"], 0.05) if rw else ""),
        }
    write("streaming_mac", ["Test set", "Sessions / min", "CER % [95% CI]", "Draft median s [CI]", "Draft p95 s [CI]",
                            "Commit median s [CI]", "Rewritten % [CI]", "Ref words matched %", "Valid run"],
          rows, {"final": run},
          "System 3, streaming pipeline replayed at real time on the MacBook Pro M4 Pro (MLX), configs/final.yaml. "
          "Proxy (public data). CER: committed words attributed to utterances by audio time. Latency per matched trusted "
          "reference word (forced-aligned end time to first stable appearance or commit, capture clock). Intervals: block "
          "bootstrap of ~30 s utterance blocks within sessions; run-to-run variation not included (see replays).")
    rows2 = []
    for s, items in acc.items():
        for req, (x, vd) in items.items():
            rows2.append([SET_LABEL[s], req, _ci_pc(x) if x else "", vd])
    write("acceptance_streaming", ["Test set", "Requirement (decision quantity)", "Estimate % [95% CI]", "Verdict"], rows2,
          {"final": run},
          "Verdicts by the pre-registered rule (docs/EVAL_PROTOCOL.md). Latency requirements are judged through exceedance "
          "shares: draft median ≤ 1.5 s ⇔ P(draft > 1.5 s) ≤ 50%; draft p95 ≤ 2.5 s ⇔ P(draft > 2.5 s) ≤ 5%; commit "
          "median ≤ 3 s ⇔ P(commit > 3 s) ≤ 50%. Mac verdicts are not verdicts on the NVIDIA L4 named in the report.")


def offline_on_sessions(run: Path | None, sets: list[str]) -> dict:
    """System 2 offline, scored on exactly the utterances of the streaming
    sessions (protocol Q2), for a paired comparison."""
    hd = {r["id"]: r for r in hyps(pick("offline-dialect", "offline-dialect"))}
    out = {}
    for s in sets:
        ids = []
        for sp in sorted((ROOT / "data" / "sessions" / s).glob(f"{s}-s*.json")):
            ids += [u["id"] for u in json.loads(sp.read_text())["utterances"]]
        rows = [hd[i] for i in ids if i in hd]
        out[s] = {"ids": ids, "rows": rows}
    return out


def q2_table() -> None:
    run = pick("stream-final", "stream-final")
    if run is None:
        return
    sess_rows = [json.loads(l) for l in (run / "sessions.jsonl").read_text(encoding="utf-8").splitlines()]
    hd = {r["id"]: r for r in hyps(pick("offline-dialect", "offline-dialect"))}
    rows = []
    for s in SETS:
        srows = [r for r in sess_rows if r["set"] == s]
        if not srows:
            continue
        sess_defs = {json.loads(p.read_text())["session"]: json.loads(p.read_text())
                     for p in (ROOT / "data" / "sessions" / s).glob(f"{s}-s*.json")}
        units = []   # one unit per utterance: streaming and offline edits on the same reference
        blocks = []
        excluded = 0
        for r in srows:
            sd = sess_defs[r["session"]]
            # Match by position in the session, not by list order: a later run (e.g. capacity) may have
            # rebuilt the session file with other settings. Any utterance of the run that the current file
            # does not describe is an error, never a silent drop.
            by_off = {(round(u["offset"], 2), round(u["duration"], 2)): u for u in sd["utterances"]}
            utts = []
            for u in r["utts"]:
                u_def = by_off.get((round(u["offset"], 2), round(u["duration"], 2)))
                if u_def is None:
                    raise SystemExit(f"q2: {r['session']} no longer matches run {run.name}; rebuild the sessions "
                                     f"with eval.sessions.build_sessions('{s}', <minutes of that run>) first")
                off = hd.get(u_def["id"])
                if off is None or off["char_ref"] != u["cr"]:
                    excluded += 1
                    continue
                utts.append({**u, "off_ce": off["char_edits"]})
            units += utts
            blocks.append(make_blocks(utts))
        if excluded:
            print(f"q2 {s}: {excluded} utterances excluded (no offline row or reference length differs)")
        stream = lambda us: sum(u["ce"] for u in us) / max(1, sum(u["cr"] for u in us))
        offl = lambda us: sum(u["off_ce"] for u in us) / max(1, sum(u["cr"] for u in us))
        delta = lambda us: stream(us) - offl(us)
        ci = block_bootstrap(blocks, delta)
        rows.append([SET_LABEL[s], len(units), pc(offl(units)), pc(stream(units)),
                     f"{100 * delta(units):+.1f} [{100 * ci[0]:+.1f}, {100 * ci[1]:+.1f}]"])
    write("q2_streaming_cost", ["Test set", "Utterances", "Offline CER % (system 2)", "Streaming CER % (system 3)",
                                "Cost of streaming, pts [95% CI]"], rows,
          {"final": run, "offline": pick("offline-dialect", "offline-dialect")},
          "Same utterances, same reference, same normalisation: system 2 scored per utterance offline; system 3's committed "
          "words attributed to utterances by audio time. CI: paired block bootstrap within sessions.")


def phantom_table() -> None:
    run = pick("phantom-test", "phantom-test")
    m = metrics(run)
    if not m:
        return
    p = m["poisson"]
    rows = [["All (test half)", f"{m['hours']:.2f}", p["events"], f"{p['rate']:.2f}",
             f"{p['ci95'][0]:.2f}–{p['ci95'][1]:.2f}", f"{p['upper95_one_sided']:.2f}", m["phantom_words_per_hour"],
             f"{100 * m['on_screen_share']:.2f}", m["pr05_verdict"]]]
    for kind, n in sorted(m.get("by_kind", {}).items()):
        rows.append([kind, "", n, "", "", "", "", "", ""])
    write("phantom_pr05", ["Audio", "Hours", "Phantom captions", "Per hour", "95% CI", "One-sided 95% upper",
                           "Phantom words / h", "On-screen %", "PR-05 verdict"], rows, {"phantom": run},
          "Non-speech test half (noise, instrumental music, room tone; sources disjoint from tuning). Exact Poisson "
          "intervals; hours count non-speech content only. Verdict: met if the one-sided 95% upper bound ≤ 1 per hour.")


def deepgram_table() -> None:
    final = pick("stream-final", "stream-final")
    for mode in ("ar", "dialect"):
        dg = pick(f"deepgram-{mode}", f"deepgram-{mode}")
        if dg is None or final is None:
            continue
        mf, md = metrics(final)["sets"], metrics(dg)["sets"]
        rows = []
        for s in SETS:
            if s not in mf or s not in md:
                continue
            a, b = mf[s], md[s]
            rows.append([SET_LABEL[s], _ci_pc(_bb(a, "cer")), _ci_pc(_bb(b, "cer")),
                         _ci_s(_bb(a, "draft_median")), _ci_s(_bb(b, "draft_median")),
                         _ci_pc(_bb(a, "rewrite_share")), _ci_pc(_bb(b, "rewrite_share"))])
        write(f"q3_deepgram_{mode}", ["Test set", "Lahja CER %", "Deepgram CER %", "Lahja draft median s",
                                      "Deepgram draft median s", "Lahja rewritten %", "Deepgram rewritten %"], rows,
              {"lahja": final, "deepgram": dg},
              f"Same sessions and scoring. Deepgram Nova-3, language mode '{mode}'. Deepgram latency includes the network "
              "round trip from the test machine (reported in its run). Intervals: block bootstrap within sessions.")


def ablation_table() -> None:
    final = pick("stream-final", "stream-final")
    if final is None:
        return
    rows = []
    for name, label in [("abl-interval1", "Interval 1.0 s"), ("abl-backtoback", "Back-to-back passes"),
                        ("abl-noloopguard", "Loop guard off"), ("abl-noholdback", "Draft hold-back off")]:
        r = pick(f"stream-{name}", f"stream-{name}")
        if r is None:
            continue
        m = metrics(r)["sets"]
        for s in SETS:
            if s in m:
                v = m[s]
                rows.append([label, SET_LABEL[s], _ci_pc(_bb(v, "cer")), _ci_s(_bb(v, "draft_median")),
                             _ci_pc(_bb(v, "rewrite_share")), v["passes"]])
    write("ablations", ["Variant", "Test set", "CER %", "Draft median s", "Rewritten %", "Passes"], rows, {"final": final},
          "Descriptive (protocol R2): 10 minutes per set, one setting changed from configs/final.yaml. Compare with the "
          "final run and with the replay spread before reading a difference as an effect.")


def main() -> None:
    run_inventory()
    offline_table()
    stream_table()
    q2_table()
    phantom_table()
    deepgram_table()
    ablation_table()


if __name__ == "__main__":
    main()
