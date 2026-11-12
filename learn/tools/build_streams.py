"""Caption timelines for the learning app -> learn/data/streams.json

Reads (never writes) the events-*.jsonl (what an overlay received) and
raw-*.jsonl (engine output before the cleaner) files of the dev streaming runs
and the phantom tuning run, and the session descriptions in data/sessions/.
Standard library only.

What it extracts:
* example utterances (MSA, Gulf, Egyptian) pass by pass, with the reference;
* the phantom captions on the non-speech tuning half, with word probabilities;
* word-probability histograms (real speech vs phantom words);
* decode time per pass on the M4 Pro during the dev runs;
* rewrite share re-computed with the same algorithm as eval/metrics.py
  (replay_timeline), checked against the runs' metrics.json, and applied to
  the stable-drafts run, which was still running when the app was built;
* an engine-timed latency proxy (NOT the protocol's latency, which needs
  forced-aligned reference word times; the dev sets had none).

    nice -n 15 python3 learn/tools/build_streams.py --root "/path/to/Lahja Live"
"""
from __future__ import annotations

import statistics
from difflib import SequenceMatcher

from common import RUNS, load_normaliser, parse_root, r, read_json, read_jsonl, write_json

NORM = load_normaliser()
fs = NORM.for_scoring

EXAMPLES = [
    # (key, run, session, first seq, last seq, reference utterance id, note)
    ("msa", "stream_h0", "msa_fleurs_dev-s00", 53, 62, "msa_fleurs_dev-00000277"),
    ("msa2", "stream_h0", "msa_fleurs_dev-s00", 63, 79, "msa_fleurs_dev-00000282"),
    ("gulf", "stream_h0", "gulf_sada22_dev-s00", 242, 247, "gulf_sada22_dev-01001394"),
    ("gulf_unclear", "stream_h0", "gulf_sada22_dev-s00", 230, 241, "gulf_sada22_dev-00001311"),
    ("gulf_onset", "stream_h0", "gulf_sada22_dev-s00", 223, 229, "gulf_sada22_dev-01000702"),
    ("egy", "stream_h0", "egy_casablanca_dev-s00", 47, 53, "egy_casablanca_dev-00000218"),
]


def words(lst, nd=3):
    return [{"text": w["text"], "start": r(w["start"], nd), "end": r(w["end"], nd), "prob": r(w["prob"], 3)}
            for w in lst]


def timeline(updates):
    """Same algorithm as eval/metrics.replay_timeline, keeping word objects so
    the engine's own word times can be read back for the latency proxy."""
    appeared = retracted = 0
    tail = []          # (word dict, first shown)
    committed = []     # (word dict, first shown, committed at)
    for u in sorted(updates, key=lambda u: u["t"]):
        new = list(u["commit"]) + list(u["drafts"])
        sm = SequenceMatcher(a=[fs(w["text"]) for w, _ in tail], b=[fs(w["text"]) for w in new], autojunk=False)
        shown = [u["t"]] * len(new)
        matched = 0
        for b in sm.get_matching_blocks():
            for i in range(b.size):
                shown[b.b + i] = tail[b.a + i][1]
            matched += b.size
        retracted += len(tail) - matched
        appeared += len(new) - matched
        k = len(u["commit"])
        committed += [(new[i], shown[i], u["t"]) for i in range(k)]
        tail = list(zip(new[k:], shown[k:]))
    return appeared, retracted, committed


def load_updates(path):
    return [e for e in read_jsonl(path) if e.get("type") == "update"]


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def hist(xs, lo, hi, bins):
    h = [0] * bins
    for x in xs:
        k = min(bins - 1, max(0, int((x - lo) / (hi - lo) * bins)))
        h[k] += 1
    return h


def main() -> None:
    _, root = parse_root(__doc__)
    runs = root / "results" / "runs"
    out: dict = {}

    # ---------------------------------------------------------------- examples
    ex = {}
    for key, run, sess, a, b, ref_id in EXAMPLES:
        rd = runs / RUNS[run]
        ups = load_updates(rd / f"events-{sess}.jsonl")
        raw = {x["seq"]: x for x in read_jsonl(rd / f"raw-{sess}.jsonl")}
        set_id = sess.rsplit("-", 1)[0]
        sj = read_json(root / "data" / "sessions" / set_id / f"{sess}.json")
        utt = next(u for u in sj["utterances"] if u["id"] == ref_id)
        passes = []
        for u in ups:
            if a <= u["seq"] <= b:
                passes.append({"seq": u["seq"], "kind": u["kind"], "t": r(u["t"], 3), "audio_end": u["audio_end_s"],
                               "decode_s": raw[u["seq"]]["decode_s"],
                               "commit": words(u["commit"]), "drafts": words(u["drafts"])})
        hyp = " ".join(w["text"] for p in passes for w in p["commit"])
        ex[key] = {"run": RUNS[run], "session": sess, "utt_id": ref_id, "ref": utt["text"], "offset": utt["offset"],
                   "duration": utt["duration"], "meta": utt.get("meta"), "hyp": hyp, "passes": passes}
    out["examples"] = ex

    # Every message an overlay received between 29 s and 51 s of the MSA session
    # (passes, utterance finals and clears), plus the utterances' true spans.
    rd = runs / RUNS["stream_h0"]
    tl = []
    for e in read_jsonl(rd / "events-msa_fleurs_dev-s00.jsonl"):
        t = e.get("t")
        if t is None or not 29 <= t <= 51:
            continue
        if e["type"] == "update":
            tl.append({"t": r(t, 3), "type": "update", "kind": e["kind"], "seq": e["seq"], "audio_end": e["audio_end_s"],
                       "commit": [w["text"] for w in e["commit"]], "drafts": [w["text"] for w in e["drafts"]]})
        elif e["type"] == "clear":
            tl.append({"t": r(t, 3), "type": "clear"})
    sj = read_json(root / "data" / "sessions" / "msa_fleurs_dev" / "msa_fleurs_dev-s00.json")
    spans = [{"id": u["id"], "start": u["offset"], "end": round(u["offset"] + u["duration"], 3)}
             for u in sj["utterances"] if u["offset"] < 51 and u["offset"] + u["duration"] > 29]
    out["timeline_msa"] = {"session": "msa_fleurs_dev-s00", "run": RUNS["stream_h0"], "events": tl, "clips": spans,
                           "clear_after_s": 3.0}

    # ------------------------------------------------- rewrite share re-check
    check = {}
    for key in ("stream_h0", "stream_h03", "stream_h06", "stream_stable"):
        rd = runs / RUNS[key]
        per = {}
        for p in sorted(rd.glob("events-*.jsonl")):
            sess = p.stem[len("events-"):]
            app, ret, _ = timeline(load_updates(p))
            per[sess] = {"appeared": app, "retracted": ret, "rewrite": r(ret / app if app else 0)}
        m = rd / "metrics.json"
        if m.exists():   # verify the re-implementation against the run's own numbers
            mm = read_json(m)
            for s, v in mm["sets"].items():
                for sess, x in v["per_session"].items():
                    assert abs(per[sess]["rewrite"] - x["rewrite_share"]) < 1e-3, (key, sess, per[sess], x)
        app = sum(v["appeared"] for v in per.values())
        ret = sum(v["retracted"] for v in per.values())
        check[key] = {"run": RUNS[key], "complete": m.exists(), "sessions": per,
                      "pooled": r(ret / app if app else 0), "appeared": app, "retracted": ret}
    out["rewrite_recomputed"] = check

    # ------------------------------------------------ decode time per pass
    dec = {"partial": [], "final": []}
    probs_speech = []
    for p in sorted((runs / RUNS["stream_h0"]).glob("raw-*.jsonl")):
        for x in read_jsonl(p):
            if x.get("decode_s") is not None and (x["commit"] or x["drafts"] or x["kind"] == "final"):
                dec[x["kind"]].append(x["decode_s"])
            probs_speech += [w["prob"] for w in x["commit"]]
    alld = dec["partial"] + dec["final"]
    out["decode"] = {
        "run": RUNS["stream_h0"], "n": len(alld), "median": r(statistics.median(alld)), "p90": r(pct(alld, 0.9)),
        "p95": r(pct(alld, 0.95)), "max": r(max(alld)),
        "median_partial": r(statistics.median(dec["partial"])), "median_final": r(statistics.median(dec["final"])),
        "hist": {"lo": 0.3, "hi": 1.3, "bins": 20, "counts": hist(alld, 0.3, 1.3, 20)},
    }

    # ---------------------------------------- latency proxy (engine word times)
    dl, cl = [], []
    for p in sorted((runs / RUNS["stream_h0"]).glob("events-*.jsonl")):
        _, _, committed = timeline(load_updates(p))
        for w, first, at in committed:
            dl.append(first - w["end"])
            cl.append(at - w["end"])
    out["latency_proxy"] = {
        "note": "engine-timed proxy: caption time minus the engine's own word end time; not PR-01/PR-02",
        "n": len(dl), "draft_median": r(statistics.median(dl)), "draft_p95": r(pct(dl, 0.95)),
        "commit_median": r(statistics.median(cl)), "commit_p95": r(pct(cl, 0.95)),
        "draft_hist": {"lo": 0, "hi": 3, "bins": 30, "counts": hist(dl, 0, 3, 30)},
        "commit_hist": {"lo": 0, "hi": 3, "bins": 30, "counts": hist(cl, 0, 3, 30)},
    }

    # ------------------------------------------------ phantom captions
    ph_updates, probs_phantom = [], []
    shno = total = 0
    for p in sorted((runs / RUNS["phantom_tune"]).glob("events-*.jsonl")):
        sess = p.stem[len("events-"):]
        cur, shown = [], False
        for u in load_updates(p):
            ws = u["commit"] + u["drafts"]
            if ws:
                shown = True
                ph_updates.append({"session": sess, "t": r(u["t"], 2), "kind": u["kind"],
                                   "commit": words(u["commit"], 2), "drafts": words(u["drafts"], 2)})
            cur += [w["text"] for w in u["commit"]]
            if u["kind"] == "final":
                if shown:
                    total += 1
                    shno += int(all(fs(t).startswith("ش") for t in cur) and len(cur) == 1)
                cur, shown = [], False
        if shown:
            total += 1
    for p in sorted((runs / RUNS["phantom_tune"]).glob("raw-*.jsonl")):
        for x in read_jsonl(p):
            probs_phantom += [w["prob"] for w in x["commit"]]
    out["phantom_updates"] = ph_updates
    out["phantom_single_shin_word"] = {"captions": total, "single_word_shno_family": shno}

    # ------------------------------------------------ probability histograms
    out["probs"] = {
        "bins": 20,
        "speech": hist(probs_speech, 0, 1, 20), "speech_n": len(probs_speech),
        "phantom": hist(probs_phantom, 0, 1, 20), "phantom_n": len(probs_phantom),
        "phantom_values": sorted(r(x, 3) for x in probs_phantom),
        "speech_share_below": {str(t): r(sum(x < t for x in probs_speech) / len(probs_speech))
                               for t in (0.3, 0.5, 0.6, 0.7, 0.75)},
        "speech_run": RUNS["stream_h0"], "phantom_run": RUNS["phantom_tune"],
    }
    write_json("streams.json", out)
    for k, v in check.items():
        print(k, "pooled rewrite", v["pooled"], {s: x["rewrite"] for s, x in v["sessions"].items()} if k == "stream_stable" else "")
    print("decode", out["decode"]["median"], out["decode"]["p95"], "latency proxy", out["latency_proxy"]["draft_median"],
          out["latency_proxy"]["commit_median"], "phantom", out["phantom_single_shin_word"])


if __name__ == "__main__":
    main()
