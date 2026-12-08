#!/usr/bin/env python3
"""Measure shadow suggestions on the AD-253 benchmark, then summarize INBOX faces.

Production view = best identity only, shown whenever distance < 1.30.
Shadow view = rhodesli_ml.shadow_suggestions (runner-up when close, bands).
Offline, read-only; prints anonymized counts and writes a JSON receipt.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import run_identity_benchmark as rb  # noqa: E402
from rhodesli_ml import shadow_suggestions as ss  # noqa: E402
from rhodesli_ml.evaluation import identity_benchmark as ib  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    assert_safe_output(args.out, inputs=[args.cache], protected_dirs=[args.data_dir])

    face_ids, rows, labels, candidate_of, photo_keys, years, births = rb.load_snapshot(args.data_dir)
    z = np.load(args.cache, allow_pickle=True)
    labels = np.where(z["status"] != "no_detection", labels, "")
    emb = rb.l2n(np.stack([r["mu"] for r in rows]).astype(np.float32))
    anchors = np.where(labels != "")[0]
    groups, _ = rb.snapshot_groups(args.data_dir, face_ids, photo_keys, emb, z)
    closed_q = ib.eligible_closed_set_queries(labels, groups, anchors)
    open_q = ib.open_set_probes(labels, groups, anchors)

    def run(q, drop=None):
        ex = anchors[groups[anchors] == groups[q]]
        if drop is not None:
            ex = np.union1d(ex, anchors[labels[anchors] == drop])
        return ss.suggest(emb[q], emb, labels, anchors, exclude_rows=ex)

    closed = [(q, run(q)) for q in closed_q]
    opened = [run(q, drop=labels[q]) for q in open_q]
    prod_hit = np.mean([r["all_ranked"][0]["identity_id"] == labels[q] and r["all_ranked"][0]["distance"] < 1.30 for q, r in closed])
    shadow_hit = np.mean([any(p["identity_id"] == labels[q] for p in r["proposals"]) for q, r in closed])
    burden = np.mean([len(r["proposals"]) for _q, r in closed])
    kept_after_collapse = np.mean([any(p["identity_id"] == labels[q] and p["band"] in ("strong", "plausible")
                                       for p in r["proposals"]) for q, r in closed])
    receipt = {
        "closed_set": {
            "n": len(closed),
            "production_correct_shown": float(prod_hit),
            "shadow_correct_among_shown": float(shadow_hit),
            "shadow_mean_proposals_shown": float(burden),
            "shadow_ambiguous_fraction": float(np.mean([r["ambiguous"] for _q, r in closed])),
            "shadow_correct_shown_if_weak_collapsed": float(kept_after_collapse),
            "band_of_correct_best": {b: int(sum(1 for q, r in closed if r["all_ranked"][0]["identity_id"] == labels[q] and r["best_band"] == b))
                                     for b in ("strong", "plausible", "weak", "none")},
        },
        "open_set_unknown_probes": {
            "n": len(opened),
            "production_given_suggestion": float(np.mean([r["all_ranked"][0]["distance"] < 1.30 for r in opened])),
            "shadow_strong_or_plausible": float(np.mean([r["best_band"] in ("strong", "plausible") for r in opened])),
            "shadow_weak_only": float(np.mean([r["best_band"] == "weak" for r in opened])),
        },
    }
    # Faces whose identity is in INBOX state (the real unassigned review population).
    ids = json.load(open(args.data_dir / "identities.json"))["identities"]
    pos = {f: i for i, f in enumerate(face_ids)}
    inbox_rows = sorted({pos[f if isinstance(f, str) else f.get("face_id")]
                         for v in ids.values() if v.get("state") == "INBOX" and not v.get("merged_into")
                         for f in v.get("anchor_ids", []) + v.get("candidate_ids", [])
                         if (f if isinstance(f, str) else f.get("face_id")) in pos})
    inbox = np.array([i for i in inbox_rows if z["status"][i] != "no_detection"], dtype=int)
    inbox_res = [ss.suggest(emb[i], emb, labels, anchors, exclude_rows=anchors[groups[anchors] == groups[i]]) for i in inbox]
    receipt["inbox_faces"] = ss.summarize(inbox_res)
    args.out.write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=1))


if __name__ == "__main__":
    main()
