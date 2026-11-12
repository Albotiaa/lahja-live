"""Whisper tokens for the learning app -> learn/data/tokens.json

Tokenises a few project sentences with Whisper's multilingual BPE vocabulary
(the same tokenizer the backend builds: multilingual, 100 languages, Arabic,
transcribe) and records the special tokens of the decoder prompt. The
tokenizer module of mlx-whisper is loaded by file path, so neither MLX nor any
model is imported.

    nice -n 15 .venv/bin/python learn/tools/build_tokens.py --root "/path/to/Lahja Live"
"""
from __future__ import annotations

import importlib.util

from common import parse_root, write_json

SENTENCES = {
    "msa_hyp": "لم يبدو لي ذلك منطقيا، بالتاكيد لم يكن عادلا.",
    "demo": "والله اليوم بنختم القيم مع الشباب، لا تروحون",
    "latin": "نلعب Call of Duty اليوم",
    "phantom": "شنو؟",
}


def main() -> None:
    _, root = parse_root(__doc__)
    hits = sorted((root / ".venv" / "lib").glob("python*/site-packages/mlx_whisper/tokenizer.py"))
    if not hits:
        raise SystemExit("mlx_whisper/tokenizer.py not found in the project's virtualenv")
    spec = importlib.util.spec_from_file_location("whisper_tokenizer", hits[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tok = mod.get_tokenizer(True, num_languages=100, language="ar", task="transcribe")
    enc = tok.encoding
    out = {"vocab": enc.n_vocab, "eot": tok.eot, "sot_sequence": [], "no_timestamps": tok.no_timestamps,
           "sot_prev": tok.sot_prev, "sentences": {}}
    for t in tok.sot_sequence:
        out["sot_sequence"].append({"id": t, "text": enc.decode([t])})
    out["no_timestamps_text"] = enc.decode([tok.no_timestamps])
    out["sot_prev_text"] = enc.decode([tok.sot_prev])
    out["eot_text"] = enc.decode([tok.eot])
    for k, s in SENTENCES.items():
        ids = tok.encode(" " + s)
        pieces = []
        for i in ids:
            b = enc.decode_single_token_bytes(i)
            pieces.append({"id": i, "bytes": len(b), "text": b.decode("utf-8", errors="replace")})
        words, word_tokens = tok.split_to_word_tokens(ids + [tok.eot])
        # As in MLXBackend._align: drop the end token, and join a punctuation-only
        # "word" to the previous word.
        merged: list[list] = []
        for w, t in zip(words[:-1], word_tokens[:-1]):
            if not w.strip():
                continue
            if merged and not any(ch.isalnum() for ch in w.strip()):
                merged[-1][0] += w.strip()
                merged[-1][1] += len(t)
            else:
                merged.append([w.strip(), len(t)])
        assert sum(n for _, n in merged) == len(ids), (k, merged)
        out["sentences"][k] = {"text": s, "ids": ids, "pieces": pieces, "words": [w for w, _ in merged],
                               "word_token_counts": [n for _, n in merged]}
    write_json("tokens.json", out)
    for k, v in out["sentences"].items():
        print(k, len(v["ids"]), [p["text"] for p in v["pieces"]])
    print(out["sot_sequence"], out["no_timestamps_text"], out["vocab"])


if __name__ == "__main__":
    main()
