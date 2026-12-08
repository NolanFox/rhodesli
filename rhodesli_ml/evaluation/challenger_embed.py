"""Embed cached aligned crops with a challenger recognizer (shadow only).

Runs an AdaFace IResNet from a locally downloaded CVLFace checkpoint
(e.g. HF ``minchul/cvlface_adaface_ir101_webface4m``; CVLFace code is MIT, the
weights follow the WebFace4M research-only terms, the same non-commercial class
as InsightFace buffalo_l). Output is a row-aligned (n, 512) float32 array saved
to a shadow file; the canonical embeddings.npy is never touched (AD-002).

The checkpoint's own ``models/iresnet/model.py`` is imported from ``--model-dir``
with its optional ``fvcore`` dependency stubbed (only used for FLOP counting).
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import numpy as np


def load_ir101(model_dir: Path):
    import torch
    from safetensors.torch import load_file

    sys.modules.setdefault("fvcore", types.ModuleType("fvcore"))
    nn_stub = types.ModuleType("fvcore.nn")
    nn_stub.flop_count = lambda *a, **k: None
    sys.modules.setdefault("fvcore.nn", nn_stub)
    spec = importlib.util.spec_from_file_location("cvlface_iresnet", model_dir / "models" / "iresnet" / "model.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    net = mod.IR_101(input_size=(112, 112), output_dim=512)
    state = load_file(str(model_dir / "model.safetensors"))
    prefix = "model.net."
    state = {k[len(prefix):]: v for k, v in state.items() if k.startswith(prefix)}
    net.load_state_dict(state, strict=True)
    net.eval()
    torch.set_grad_enabled(False)
    return net


def embed_crops(net, crops_bgr: np.ndarray, rows: np.ndarray, *, batch: int = 32, flip_tta: bool = True) -> np.ndarray:
    import torch

    out = np.zeros((len(crops_bgr), 512), dtype=np.float32)
    for start in range(0, len(rows), batch):
        idx = rows[start:start + batch]
        rgb = crops_bgr[idx][..., ::-1].astype(np.float32)  # BGR -> RGB (model color_space RGB)
        x = torch.from_numpy(((rgb / 255.0) - 0.5) / 0.5).permute(0, 3, 1, 2).contiguous()
        f = net(x)
        if flip_tta:
            f = f + net(torch.flip(x, dims=[3]))
        f = f.numpy()
        out[idx] = f / np.clip(np.linalg.norm(f, axis=1, keepdims=True), 1e-8, None)
    return out


if __name__ == "__main__":  # pragma: no cover - CLI entry
    import argparse
    import time

    import torch

    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--model-dir", required=True, type=Path)
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-flip", action="store_true")
    ap.add_argument("--threads", type=int, default=8)
    args = ap.parse_args()
    torch.set_num_threads(args.threads)
    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    assert_safe_output(args.out, inputs=[args.cache])  # shadow file only, never embeddings.npy (AD-002)
    z = np.load(args.cache, allow_pickle=True)
    rows = np.where(z["status"] != "no_detection")[0]
    t0 = time.time()
    net = load_ir101(args.model_dir)
    emb = embed_crops(net, z["crops"], rows, flip_tta=not args.no_flip)
    np.save(args.out, emb)
    print(f"embedded {len(rows)} faces in {time.time() - t0:.1f}s -> {args.out}")
