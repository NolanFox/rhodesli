#!/usr/bin/env python3
"""Controlled-degradation robustness benchmark (photo-intel campaign 2026-12-08).

Same exposure-separated protocol as run_identity_benchmark.py, but each closed-set
query crop is degraded before embedding; the gallery stays clean. Compares the
production recognizer (w600k_r50, flip-TTA) with a challenger embedding file.
Offline, read-only; writes an anonymized JSON receipt.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import run_identity_benchmark as rb  # noqa: E402
from rhodesli_ml.evaluation import identity_benchmark as ib  # noqa: E402
from rhodesli_ml.evaluation.degradation import KINDS, degrade  # noqa: E402


def r50_embedder():
    from insightface.model_zoo import get_model

    m = get_model(str(Path.home() / ".insightface/models/buffalo_l/w600k_r50.onnx"), providers=["CPUExecutionProvider"])
    m.prepare(ctx_id=-1)

    def embed(crops):
        out = []
        for s in range(0, len(crops), 64):
            b = list(crops[s:s + 64])
            f = m.get_feat(b) + m.get_feat([c[:, ::-1, :].copy() for c in b])
            out.append(f)
        return rb.l2n(np.concatenate(out).astype(np.float32))

    return embed


def adaface_embedder(model_dir: Path):
    from rhodesli_ml.evaluation.challenger_embed import embed_crops, load_ir101

    net = load_ir101(model_dir)

    def embed(crops):
        arr = np.stack(crops)
        return embed_crops(net, arr, np.arange(len(arr)), flip_tta=True)

    return embed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--challenger-emb", required=True, type=Path)
    ap.add_argument("--challenger-model-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--threads", type=int, default=10)
    args = ap.parse_args()
    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    assert_safe_output(args.out, inputs=[args.cache, args.challenger_emb], protected_dirs=[args.data_dir])

    import torch

    torch.set_num_threads(args.threads)
    face_ids, rows, labels, candidate_of, photo_keys, years, births = rb.load_snapshot(args.data_dir)
    z = np.load(args.cache, allow_pickle=True)
    status = z["status"]
    labels = np.where(status != "no_detection", labels, "")
    stored = rb.l2n(np.stack([r["mu"] for r in rows]).astype(np.float32))
    crops = z["crops"]
    anchors = np.where(labels != "")[0]
    groups, _ = rb.snapshot_groups(args.data_dir, face_ids, photo_keys, stored, z)
    closed_q = ib.eligible_closed_set_queries(labels, groups, anchors)
    raw_norm = np.array([float(r.get("quality") or 0) for r in rows])
    low_cut = float(np.quantile(raw_norm[closed_q], 1 / 3))

    ok = status != "no_detection"
    r50_gallery = stored.copy()
    r50_gallery[ok] = rb.l2n(z["emb_r50"][ok] + z["emb_r50_flip"][ok])
    galleries = {"w600k_r50_fliptta": r50_gallery, "adaface_ir101_wf4m_fliptta": rb.l2n(np.load(args.challenger_emb).astype(np.float32))}
    embedders = {"w600k_r50_fliptta": r50_embedder(), "adaface_ir101_wf4m_fliptta": adaface_embedder(args.challenger_model_dir)}

    receipt = {"campaign": "photo-intel-2026-12-08", "git_commit": rb.git_commit(), "n_queries": len(closed_q),
               "low_quality_norm_cut": low_cut, "degradations": list(KINDS), "results": {}, "paired_challenger_minus_production": {}}
    per = {}
    for model, gal in galleries.items():
        bench = ib.Benchmark(emb=gal, labels=labels, groups=groups, gallery_rows=anchors)
        per[model] = {"clean": [bench.query(q) for q in closed_q]}
        for kind in KINDS:
            t0 = time.time()
            deg = [degrade(crops[q], kind, seed=int(q)) for q in closed_q]
            vecs = embedders[model](deg)
            per[model][kind] = [bench.query(q, vector=v) for q, v in zip(closed_q, vecs)]
            print(f"{model} {kind}: rank1={ib.rank1(per[model][kind]):.4f} ({time.time() - t0:.0f}s)", flush=True)
        receipt["results"][model] = {}
        for kind, res in per[model].items():
            low = [r for r in res if raw_norm[r.query] <= low_cut]
            receipt["results"][model][kind] = {
                "rank1": ib.rank1(res), "rank1_ci95": ib.cluster_bootstrap(res, ib.rank1, n_boot=500),
                "rank5": float(np.mean([(r.true_rank or 99) <= 5 for r in res])),
                "rank1_low_quality_tercile": ib.rank1(low),
            }
    a, b = list(galleries)
    for kind in ["clean", *KINDS]:
        receipt["paired_challenger_minus_production"][kind] = ib.paired_bootstrap_delta(per[a][kind], per[b][kind], ib.rank1, n_boot=1000)
    args.out.write_text(json.dumps(receipt, indent=2, default=float))
    print(json.dumps(receipt["paired_challenger_minus_production"], indent=1))


if __name__ == "__main__":
    main()
