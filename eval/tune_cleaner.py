"""Tune the caption cleaner offline from raw engine logs (FR-06, PR-05).

Inputs: one phantom run on the *tuning* half of the non-speech set and one
streaming run on the speech *dev* sets (never test sets). Both keep raw engine
updates (words with probabilities, before the cleaner), so the cleaner can be
re-applied here with any threshold and block-list without decoding again.

1. Mine the Arabic block-list: phrases the engine committed on non-speech
   audio, normalised; those seen at least `--min-count` times are proposed.
2. Sweep the word-probability threshold tau: for each value, phantom captions
   per hour on the *other* part of the tuning half (mining uses even sessions,
   choosing uses odd sessions) and the share of real words removed on the dev
   speech.
3. Recommend the smallest tau that meets PR-05 (at most 1 phantom caption per
   hour) on the tuning half, or the best available if none does.

    python -m eval.tune_cleaner --phantom-run <run_dir> --speech-run <run_dir> [--write]

--write appends mined phrases to lahja/delivery/blocklist_ar.txt and records
the recommendation in results/tables/cleaner_tuning.json. The test half is
scored afterwards, once, with the chosen settings.
"""
from __future__ import annotations

import argparse
import copy
import json
from collections import Counter
from pathlib import Path

from lahja import config as C
from lahja.delivery.cleaner import Cleaner
from lahja.delivery.normalise import for_scoring
from lahja.words import Word

TAUS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]


def raw_updates(run_dir: Path) -> list[list[dict]]:
    """One list of raw updates per session."""
    out = []
    for p in sorted(run_dir.glob("raw-*.jsonl")):
        out.append([json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()])
    if not out:
        raise SystemExit(f"no raw logs in {run_dir}")
    return out


def words(lst: list[dict]) -> list[Word]:
    return [Word(w["text"], w["start"], w["end"], w["prob"]) for w in lst]


def phantom_rate(sessions: list[list[dict]], cleaner: Cleaner, hours: float) -> float:
    captions = 0
    for ups in sessions:
        shown = False
        for u in ups:
            c, d = cleaner.clean_update(words(u["commit"]), words(u["drafts"]), final=u["kind"] == "final")
            if c or d:
                shown = True
            if u["kind"] == "final":
                captions += int(shown)
                shown = False
        captions += int(shown)
    return captions / hours if hours else float("nan")


def words_removed(sessions: list[list[dict]], cleaner: Cleaner) -> float:
    total = kept = 0
    for ups in sessions:
        for u in ups:
            ws = words(u["commit"])
            total += len(ws)
            kept += len(cleaner.clean_update(ws, words(u["drafts"]), final=u["kind"] == "final")[0])
    return 1 - kept / total if total else 0.0


def mine(sessions: list[list[dict]], min_count: int) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for ups in sessions:
        phrase: list[str] = []
        for u in ups:
            phrase += [w["text"] for w in u["commit"]]
            if u["kind"] == "final":
                key = for_scoring(" ".join(phrase))
                if key:
                    counts[key] += 1
                phrase = []
    return [(p, n) for p, n in counts.most_common() if n >= min_count]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phantom-run", type=Path, required=True)
    ap.add_argument("--speech-run", type=Path, required=True)
    ap.add_argument("--min-count", type=int, default=2)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()

    ph_meta = json.loads((a.phantom_run / "run.json").read_text())
    if ph_meta.get("split") != "nonspeech_tune":
        raise SystemExit("phantom run must be on the tuning half (nonspeech_tune)")
    sp_meta = json.loads((a.speech_run / "run.json").read_text())
    if any(not s.endswith("_dev") for s in sp_meta.get("sets", [])):
        raise SystemExit("speech run must use *_dev sets only")
    ph_all, sp = raw_updates(a.phantom_run), raw_updates(a.speech_run)
    # Split the tuning half: mine phrases on one part, choose the threshold on the
    # other, so the chosen setting is not checked on the data it was fitted to.
    mine_part, choose_part = ph_all[0::2], ph_all[1::2]
    sess = json.loads((a.phantom_run / "metrics.json").read_text())["sessions"]
    hours = sum(s["content_s"] for s in sess[1::2]) / 3600
    ph = choose_part
    mined = mine(mine_part, a.min_count)
    base_cfg = copy.deepcopy(C.load())
    tmp_bl = C.ROOT / "results" / "tables" / "_mined_blocklist.txt"
    tmp_bl.parent.mkdir(parents=True, exist_ok=True)
    existing = (C.ROOT / base_cfg["cleaner"]["blocklist"]).read_text(encoding="utf-8")
    tmp_bl.write_text(existing + "\n" + "\n".join(p for p, _ in mined) + "\n", encoding="utf-8")

    rows = []
    for use_bl in (False, True):
        for tau in TAUS:
            cfg = copy.deepcopy(base_cfg)
            cfg["cleaner"]["min_word_prob"] = tau
            cfg["cleaner"]["blocklist"] = str(tmp_bl) if use_bl else base_cfg["cleaner"]["blocklist"]
            rows.append({"blocklist": use_bl, "tau": tau,
                         "phantom_per_hour": round(phantom_rate(ph, Cleaner(cfg), hours), 2),
                         "speech_words_removed": round(words_removed(sp, Cleaner(cfg)), 4)})
    ok = [r for r in rows if r["blocklist"] and r["phantom_per_hour"] <= 1.0]
    pick = min(ok, key=lambda r: r["speech_words_removed"]) if ok else min(
        (r for r in rows if r["blocklist"]), key=lambda r: (r["phantom_per_hour"], r["speech_words_removed"]))
    print("mined phrases:", mined[:20])
    print(f"{'blocklist':>9} {'tau':>4} {'phantom/h':>9} {'words removed':>13}")
    for r in rows:
        print(f"{str(r['blocklist']):>9} {r['tau']:>4} {r['phantom_per_hour']:>9} {r['speech_words_removed']:>13}")
    print("recommended:", pick, "(meets PR-05 on tuning half)" if ok else "(PR-05 NOT met on tuning half)")
    result = {"phantom_run": a.phantom_run.name, "speech_run": a.speech_run.name, "hours": hours,
              "mined": mined, "sweep": rows, "recommended": pick, "meets_pr05_on_tuning": bool(ok)}
    (C.ROOT / "results" / "tables" / "cleaner_tuning.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    if a.write and mined:
        with open(C.ROOT / base_cfg["cleaner"]["blocklist"], "a", encoding="utf-8") as f:
            for p, n in mined:
                f.write(f"{p}    # seen {n}x on nonspeech_tune ({a.phantom_run.name})\n")
        print(f"appended {len(mined)} phrases to {base_cfg['cleaner']['blocklist']}")
    tmp_bl.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
