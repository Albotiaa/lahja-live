"""Error analysis for report Section 9.7 (CPU only, no decoding).

From the offline runs of systems 1 and 2 (same normalisation as scoring):
* CER by SADA speaker dialect (groups with at least 30 utterances), both systems;
* word-level error types (substitution, deletion, insertion) per test set, system 2;
* representative examples: per test set, the utterance of 3 to 15 words whose
  CER is closest to the set's pooled CER (a fixed rule, not hand-picked).

    .venv/bin/python report/error_analysis.py   -> results/tables/error_analysis.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "report"))
from lahja.delivery.normalise import for_scoring  # noqa: E402

import build_sections as B  # noqa: E402

MIN_GROUP = 30


def load(name: str) -> list[dict]:
    d = B.run(name)
    return [json.loads(l) for l in (d / "hyps.jsonl").read_text(encoding="utf-8").splitlines()] if d else []


def cer(rows: list[dict]) -> float:
    return sum(r["char_edits"] for r in rows) / max(1, sum(r["char_ref"] for r in rows))


def main() -> None:
    stock, dialect = load("offline-stock"), load("offline-dialect")
    out: dict = {"source": {"stock": B.run("offline-stock").name, "dialect": B.run("offline-dialect").name}}

    # 1. SADA by speaker dialect
    by = defaultdict(lambda: {"stock": [], "dialect": []})
    for key, rows in (("stock", stock), ("dialect", dialect)):
        for r in rows:
            if r["set"] == "gulf_sada22":
                by[(r.get("meta") or {}).get("speaker_dialect", "Unknown")][key].append(r)
    out["sada_by_dialect"] = sorted(
        [{"dialect": k, "n": len(v["dialect"]), "stock_cer": round(cer(v["stock"]), 4),
          "dialect_cer": round(cer(v["dialect"]), 4)}
         for k, v in by.items() if len(v["dialect"]) >= MIN_GROUP], key=lambda x: -x["n"])

    # 2. word-level error types, system 2
    types = {}
    for s in B.SETS:
        c = {"replace": 0, "delete": 0, "insert": 0, "ref_words": 0}
        for r in dialect:
            if r["set"] != s:
                continue
            ref, hyp = for_scoring(r["ref"]).split(), for_scoring(r["hyp"]).split()
            c["ref_words"] += len(ref)
            for op in Levenshtein.editops(ref, hyp):
                c[op.tag] += 1
        types[s] = c
    out["error_types"] = types

    # 3. representative examples, system 2
    ex = []
    for s in B.SETS:
        rows = [r for r in dialect if r["set"] == s and 3 <= len(for_scoring(r["ref"]).split()) <= 15
                and r["char_ref"] > 0]
        if not rows:
            continue
        target = cer([r for r in dialect if r["set"] == s])
        best = min(rows, key=lambda r: (abs(r["char_edits"] / r["char_ref"] - target), r["id"]))
        so = next((x for x in stock if x["id"] == best["id"]), None)
        ex.append({"set": s, "id": best["id"], "ref": best["ref"], "dialect_hyp": best["hyp"],
                   "stock_hyp": so["hyp"] if so else None,
                   "dialect_cer": round(best["char_edits"] / best["char_ref"], 3), "set_cer": round(target, 3)})
    out["examples"] = ex

    p = ROOT / "results" / "tables" / "error_analysis.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "examples"}, ensure_ascii=False, indent=1))
    for e in ex:
        print(e["set"], e["dialect_cer"], "|", e["ref"], "|", e["dialect_hyp"])


if __name__ == "__main__":
    main()
