"""Convert a Hugging Face Whisper checkpoint to MLX, with checks.

Wraps the upstream converter (tools/third_party/mlx_whisper_convert.py) and
adds two things it does not do for fine-tuned HF checkpoints:

1. A strict check that every parameter of the MLX model receives a weight
   (upstream loads with strict=False, which would silently leave a mis-named
   layer at its random initialisation).
2. The cross-attention alignment heads from the checkpoint's
   generation_config.json, saved to alignment_heads.json next to the weights
   (upstream sets heads only for OpenAI's own checkpoints; without them word
   timestamps use all heads of the last two layers).

    python -m tools.convert_mlx models/hf/<repo> models/mlx/<name> [--dtype float16]
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx.utils import tree_flatten
from mlx_whisper.whisper import ModelDimensions, Whisper

from tools.third_party import mlx_whisper_convert as upstream


def convert(src: Path, dst: Path, dtype_name: str = "float16") -> None:
    dtype = getattr(mx, dtype_name)
    weights, config, _ = upstream.load_torch_weights_and_config(str(src))
    weights.pop("encoder.positional_embedding", None)

    def remap(key, value):
        key = key.replace("mlp.0", "mlp1").replace("mlp.2", "mlp2")
        if "conv" in key and value.ndim == 3:
            value = value.swapaxes(1, 2)   # PyTorch (out, in, k) -> MLX (out, k, in)
        return key, value.astype(dtype)

    weights = dict(remap(k, v) for k, v in weights.items())
    model = Whisper(ModelDimensions(**config), dtype)
    # `alignment_heads` is an array attribute of the model, not a trained weight.
    expected = {k: v.shape for k, v in tree_flatten(model.parameters()) if k != "alignment_heads"}
    missing = sorted(set(expected) - set(weights))
    unused = sorted(set(weights) - set(expected))
    bad_shape = sorted(k for k in set(expected) & set(weights) if tuple(expected[k]) != tuple(weights[k].shape))
    if missing or unused or bad_shape:
        raise SystemExit(f"conversion mismatch: missing={missing[:10]} unused={unused[:10]} shape={bad_shape[:10]}")
    model.load_weights(list(weights.items()), strict=False)  # completeness checked above

    gen_cfg = json.loads((src / "generation_config.json").read_text())
    heads = gen_cfg.get("alignment_heads")
    if not heads:
        raise SystemExit("generation_config.json has no alignment_heads")
    # Saved inside weights.safetensors too, so mlx_whisper.load_model restores them.
    model.set_alignment_heads(np.array(heads, dtype=np.int32))

    dst.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(dst / "weights.safetensors"), dict(tree_flatten(model.parameters())))
    cfg = asdict(model.dims)
    cfg["model_type"] = "whisper"
    (dst / "config.json").write_text(json.dumps(cfg, indent=2))
    (dst / "alignment_heads.json").write_text(json.dumps(heads))
    (dst / "SOURCE.json").write_text(json.dumps({
        "source": str(src), "dtype": dtype_name, "n_params": len(expected),
        "converter": "tools/third_party/mlx_whisper_convert.py @ mlx-examples c1af8c46bd4c",
    }, indent=2))
    print(f"converted {src.name}: {len(expected)} tensors, {dtype_name}, heads={heads} -> {dst}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--dtype", default="float16")
    a = ap.parse_args()
    convert(a.src, a.dst, a.dtype)


if __name__ == "__main__":
    main()
