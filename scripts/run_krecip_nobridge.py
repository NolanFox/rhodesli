#!/usr/bin/env python3
"""Strict (withheld-exposure-free graph) check of k-reciprocal re-ranking under the age-gap holdout.

In the shared k-reciprocal matrix, same-person photos withheld from the gallery
still sit in the neighbour graph as unlabeled faces and can bridge an age gap.
That is realistic only if such photos exist unlabeled in the archive. Here the
graph is rebuilt per query WITHOUT the withheld rows, on a fixed stratified
sample (<= per_identity queries per person), and compared paired with baseline.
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--photo-years", required=True, type=Path)
    ap.add_argument("--gaps", default="20,30")
    ap.add_argument("--per-identity", type=int, default=8)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    from rhodesli_ml.evaluation.safe_paths import assert_safe_output

    assert_safe_output(args.out, inputs=[args.cache, args.photo_years], protected_dirs=[args.data_dir])

    face_ids, rows, labels, candidate_of, photo_keys, years, births = rb.load_snapshot(args.data_dir)
    for key, rec in json.load(open(args.photo_years)).items():
        years.setdefault(key, int(round(rec["expected_year"])))
    z = np.load(args.cache, allow_pickle=True)
    labels = np.where(z["status"] != "no_detection", labels, "")
    stored = rb.l2n(np.stack([r["mu"] for r in rows]).astype(np.float32))
    anchors = np.where(labels != "")[0]
    groups, _ = rb.snapshot_groups(args.data_dir, face_ids, photo_keys, stored, z)
    closed_q = ib.eligible_closed_set_queries(labels, groups, anchors)
    year_arr = np.array([years.get(k, np.nan) for k in photo_keys], dtype=np.float64)
    d0 = ib.distance_matrix(stored)
    rng = np.random.default_rng(17)
    out = {"per_identity_cap": args.per_identity, "gaps": {}}
    for gap in [int(g) for g in args.gaps.split(",")]:
        plan = {}
        for q in closed_q:
            ex = ib.age_gap_holdout_exclusions(q, labels, groups, anchors, year_arr, gap)
            if ex is not None:
                plan[q] = ex
        by_id: dict[str, list[int]] = {}
        for q in plan:
            by_id.setdefault(labels[q], []).append(q)
        sample = [q for qs in by_id.values() for q in rng.permutation(qs)[: args.per_identity]]
        base_b = ib.Benchmark(emb=stored, labels=labels, groups=groups, gallery_rows=anchors)
        base, shared, strict = [], [], []
        shared_mat = ib.k_reciprocal_matrix(d0, groups)
        t0 = time.time()
        for q in sample:
            # Withheld exposures (all their rows, any identity) and q's own exposure mates are
            # removed from the graph AND from every condition's gallery, so all three conditions
            # score the identical reduced gallery and no copy of a withheld sitting can bridge.
            drop = ib.withheld_exposure_rows(groups, q, plan[q])
            ex = np.union1d(plan[q], drop)
            base.append(base_b.query(q, exclude_rows=ex))
            shared.append(ib.Benchmark(emb=stored, labels=labels, groups=groups, gallery_rows=anchors, dist=shared_mat)
                          .query(q, exclude_rows=ex))
            keep = np.setdiff1d(np.arange(len(labels)), drop)
            sub = ib.k_reciprocal_matrix(d0[np.ix_(keep, keep)], groups[keep])
            full = np.full_like(d0, 9.0)
            full[np.ix_(keep, keep)] = sub
            strict.append(ib.Benchmark(emb=stored, labels=labels, groups=groups, gallery_rows=anchors, dist=full)
                          .query(q, exclude_rows=ex))
        out["gaps"][f"gap>={gap}y"] = {
            "n_sampled_queries": len(sample), "n_identities": len(by_id), "seconds": round(time.time() - t0, 1),
            "rank1_baseline": ib.rank1(base), "rank1_krecip_shared_graph": ib.rank1(shared),
            "rank1_krecip_withheld_exposure_free_graph": ib.rank1(strict),
            "delta_shared": ib.paired_bootstrap_delta(base, shared, ib.rank1, n_boot=1000),
            "delta_withheld_exposure_free_graph": ib.paired_bootstrap_delta(base, strict, ib.rank1, n_boot=1000),
        }
        print(gap, json.dumps(out["gaps"][f"gap>={gap}y"]), flush=True)
    args.out.write_text(json.dumps(out, indent=2, default=float))


if __name__ == "__main__":
    main()
