"""Forced alignment of reference transcripts: word start and end times.

Latency (PR-01, PR-02) is measured from the end of each spoken word, which
comes from aligning the reference transcript to the audio, never from the
system's own output. Aligner: ctc-forced-aligner (MahmoudAshraf97 fork) with
the MMS-300m forced-alignment model and uroman romanisation, which also covers
Latin-script code-switched words. The MMS model is CC BY-NC 4.0 (research use).

Output per set: data/manifests/<set>.align.jsonl, one line per utterance:
{"id", "words": [{"text", "start", "end", "score"}], "n_ref_words"}. Words
are the aligner's normalised tokens; latency matching aligns caption words to
them by edit distance, so small normalisation differences do not matter.

    python -m eval.align egy_casablanca msa_fleurs ...
"""
from __future__ import annotations

import argparse
import json
import time

import torch

from lahja.config import ROOT

MODEL = "MahmoudAshraf/mms-300m-1130-forced-aligner"


def main() -> None:
    from ctc_forced_aligner import (generate_emissions, get_alignments, get_spans,
                                    load_alignment_model, load_audio, postprocess_results,
                                    preprocess_text)

    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="+")
    ap.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    a = ap.parse_args()

    dtype = torch.float32
    model, tokenizer = load_alignment_model(a.device, MODEL, dtype=dtype)
    for set_id in a.sets:
        items = [json.loads(l) for l in (ROOT / "data" / "manifests" / f"{set_id}.jsonl").read_text(encoding="utf-8").splitlines()]
        out_path = ROOT / "data" / "manifests" / f"{set_id}.align.jsonl"
        t0, failures, low = time.time(), [], 0
        with open(out_path, "w", encoding="utf-8") as out:
            for it in items:
                try:
                    wav = load_audio(str(ROOT / it["audio"]), model.dtype, model.device)
                    emissions, stride = generate_emissions(model, wav, batch_size=4)
                    tokens_starred, text_starred = preprocess_text(it["text"], romanize=True, language="ara")
                    segments, scores, blank = get_alignments(emissions, tokens_starred, tokenizer)
                    spans = get_spans(tokens_starred, segments, blank)
                    words = postprocess_results(text_starred, spans, stride, scores)
                except Exception as exc:  # counted and reported, never dropped silently
                    failures.append({"id": it["id"], "error": repr(exc)})
                    out.write(json.dumps({"id": it["id"], "words": None, "error": repr(exc)}, ensure_ascii=False) + "\n")
                    continue
                words = [{"text": w["text"], "start": round(w["start"], 3), "end": round(w["end"], 3),
                          "score": round(w["score"], 3)} for w in words]
                if words and sum(w["score"] for w in words) / len(words) < -2.0:
                    low += 1
                out.write(json.dumps({"id": it["id"], "words": words, "n_ref_words": len(it["text"].split())},
                                     ensure_ascii=False) + "\n")
        print(f"{set_id}: aligned {len(items) - len(failures)}/{len(items)} in {time.time() - t0:.0f}s, "
              f"low-score utterances {low}, failures {len(failures)} -> {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
