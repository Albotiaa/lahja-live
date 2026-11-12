"""Text-overlap check between the test sets and the dialect checkpoint's
training data (plan critic, finding 12).

The checkpoint `oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2` was
trained on `oddadmix/lahgtna-v3-small` (52,000 train + 2,600 test rows, card
names no sources). Only the transcript column is read (column projection over
HTTP, no audio download). Each test reference is normalised with
`for_scoring` and compared with every training transcript:

* exact: identical after normalisation;
* near: normalised character edit distance below 0.1.

Reused audio with a different transcript would not be caught, so this is a
lower bound on overlap. Output: data/manifests/leakage.json with the flagged
test utterance ids per set, used to recompute the offline comparison without
them.

    python -m eval.leakage
"""
from __future__ import annotations

import json

import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem
from rapidfuzz import process
from rapidfuzz.distance import Levenshtein

from lahja.config import ROOT
from lahja.delivery.normalise import for_scoring

REPO = "datasets/oddadmix/lahgtna-v3-small"
SETS = ["gulf_sada22", "gulf_casablanca_uae", "egy_casablanca", "msa_fleurs", "cs_mixat_tri"]
NEAR = 0.1


def training_texts() -> list[str]:
    fs = HfFileSystem()
    files = sorted(f for f in fs.glob(f"{REPO}/**/*.parquet"))
    if not files:   # fall back to the auto-converted parquet branch
        files = sorted(fs.glob(f"{REPO}@refs%2Fconvert%2Fparquet/**/*.parquet"))
    texts = []
    for f in files:
        texts += pq.read_table(f, columns=["transcript_text"], filesystem=fs).column(0).to_pylist()
    return [for_scoring(t or "") for t in texts]


def main() -> None:
    train = [t for t in training_texts() if len(t) >= 8]
    exact = set(train)
    out = {"training_rows": len(train), "near_threshold": NEAR, "sets": {}}
    for s in SETS:
        items = [json.loads(l) for l in (ROOT / "data" / "manifests" / f"{s}.jsonl").read_text(encoding="utf-8").splitlines()]
        refs = [for_scoring(it["text"]) for it in items]
        ex = [it["id"] for it, r in zip(items, refs) if r in exact]
        near = []
        scores = process.cdist(refs, train, scorer=Levenshtein.normalized_distance, score_cutoff=NEAR,
                               workers=-1, dtype="float32")
        for it, r, row in zip(items, refs, scores):
            if len(r) >= 8 and (row <= NEAR).any() and it["id"] not in ex:
                near.append(it["id"])
        out["sets"][s] = {"utterances": len(items), "exact": ex, "near": near,
                          "flagged_share": round((len(ex) + len(near)) / len(items), 4)}
        print(f"{s}: exact {len(ex)}, near {len(near)} of {len(items)} ({out['sets'][s]['flagged_share']:.1%})", flush=True)
    (ROOT / "data" / "manifests" / "leakage.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
