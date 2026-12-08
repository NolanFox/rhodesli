#!/usr/bin/env python3
"""Run the exposure-separated identity benchmark (photo-intel campaign 2026-12-08).

Offline only: reads the local data snapshot and an aligned-face cache built by
rhodesli_ml.evaluation.face_crop_cache. Writes a JSON receipt with anonymized
identity ids. Never touches Supabase, R2 or app state.

Usage:
  python scripts/run_identity_benchmark.py --data-dir /path/to/data \
      --cache face_cache.npz --out receipt.json [--extra-emb name=path.npy ...]
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from core.embeddings_io import load_face_data  # noqa: E402
from rhodesli_ml.evaluation import identity_benchmark as ib  # noqa: E402
from rhodesli_ml.evaluation.safe_paths import assert_safe_output  # noqa: E402

CHILD_AGE = 16
AGE_GAP_YEARS = 20


def l2n(x: np.ndarray) -> np.ndarray:
    return x / np.clip(np.linalg.norm(x, axis=1, keepdims=True), 1e-8, None)


def load_snapshot(data_dir: Path):
    fd = load_face_data(data_dir / "embeddings.npy")
    face_ids = list(fd.keys())
    rows = [fd[f] for f in face_ids]
    ids = json.load(open(data_dir / "identities.json"))["identities"]
    photo_index = json.load(open(data_dir / "photo_index.json"))
    f2p = photo_index.get("face_to_photo", {})
    labels = np.array([""] * len(face_ids), dtype=object)
    candidate_of = np.array([""] * len(face_ids), dtype=object)
    pos = {f: i for i, f in enumerate(face_ids)}
    for iid, ident in ids.items():
        if ident.get("state") != "CONFIRMED" or ident.get("merged_into"):
            continue
        for a in ident.get("anchor_ids", []):
            fid = a if isinstance(a, str) else a.get("face_id")
            if fid in pos:
                labels[pos[fid]] = iid
        for c in ident.get("candidate_ids", []):
            if c in pos and not labels[pos[c]]:
                candidate_of[pos[c]] = iid
    photo_keys = [f2p.get(f) or f"file:{rows[i]['filename']}" for i, f in enumerate(face_ids)]

    years: dict[str, int] = {}
    for lab in json.load(open(data_dir / "date_labels.json")).get("labels", []):
        y = lab.get("best_year_estimate")
        try:
            years[lab["photo_id"]] = int(str(y)[:4])
        except (TypeError, ValueError, KeyError):
            pass
    births: dict[str, int] = {}
    for m in json.load(open(data_dir / "gedcom_matches.json")).get("matches", []):
        if m.get("status") == "confirmed" and m.get("gedcom_birth_year"):
            try:
                births[m["identity_id"]] = int(str(m["gedcom_birth_year"])[:4])
            except ValueError:
                pass
    return face_ids, rows, labels, candidate_of, photo_keys, years, births


def validate_cache_rows(cache, face_ids: list[str]) -> None:
    """The crop cache is row-aligned with embeddings.npy; refuse a reordered or stale cache."""
    if "face_ids" not in cache.files:
        raise ValueError("crop cache has no face_ids; rebuild it with face_crop_cache")
    cached = [str(x) for x in cache["face_ids"]]
    if cached != list(face_ids):
        raise ValueError("crop cache rows do not match the embeddings snapshot order")


def exact_duplicate_sets(data_dir: Path, face_ids: list[str], photo_keys: list[str]) -> list[list[str]]:
    """Photos whose files share a SHA-256 (file_hashes.json), as photo-key sets."""
    path = data_dir / "file_hashes.json"
    if not path.exists():
        return []
    key_of = dict(zip(face_ids, photo_keys))
    sets = []
    for rec in json.load(open(path)).get("hashes", {}).values():
        keys = sorted({key_of[f] for f in rec.get("face_ids", []) if f in key_of})
        if len(keys) > 1:
            sets.append(keys)
    return sets


def snapshot_groups(data_dir: Path, face_ids, photo_keys, stored, cache):
    """The single exposure map shared by every runner (validated cache rows)."""
    validate_cache_rows(cache, face_ids)
    crops_gray = cache["crops"].mean(axis=3).astype(np.uint8)
    return ib.build_exposure_groups(photo_keys, stored, crops_gray=crops_gray,
                                    duplicate_photo_sets=exact_duplicate_sets(data_dir, face_ids, photo_keys))


def query_attributes(q, labels, groups, gallery, photo_keys, years, births, rows, raw_norm):
    ident = labels[q]
    y = years.get(photo_keys[q])
    same = gallery[(labels[gallery] == ident) & (groups[gallery] != groups[q])]
    ref_years = [years.get(photo_keys[r]) for r in same if years.get(photo_keys[r]) is not None]
    x1, y1, x2, y2 = rows[q]["bbox"]
    return {
        "year": y,
        "age": (y - births[ident]) if (y is not None and ident in births) else None,
        "min_gap": (min(abs(y - ry) for ry in ref_years) if (y is not None and ref_years) else None),
        "face_px": float(min(x2 - x1, y2 - y1)),
        "raw_norm": float(raw_norm[q]),
        "split": ib.stable_split(ident),
    }


def slice_defs(attrs, low_norm_cut):
    return {
        "all": lambda a: True,
        "child_query(documented_birth+estimated_year,<16)": lambda a: a["age"] is not None and a["age"] < CHILD_AGE,
        "adult_query(documented)": lambda a: a["age"] is not None and a["age"] >= CHILD_AGE,
        f"age_gap>={AGE_GAP_YEARS}(estimated_years)": lambda a: a["min_gap"] is not None and a["min_gap"] >= AGE_GAP_YEARS,
        "age_gap<10(estimated_years)": lambda a: a["min_gap"] is not None and a["min_gap"] < 10,
        "low_quality(norm_bottom_tercile)": lambda a: a["raw_norm"] <= low_norm_cut,
        "small_face(<48px)": lambda a: a["face_px"] < 48,
        "split=dev": lambda a: a["split"] == "dev",
        "split=test": lambda a: a["split"] == "test",
    }


def evaluate_condition(name, emb, labels, groups, gallery, closed_q, open_q, attrs, slices, *, units="euclidean", **bench_kwargs):
    bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=gallery, **bench_kwargs)
    t0 = time.time()
    closed = [bench.query(q) for q in closed_q]
    opened = [bench.query(q, drop_identity=labels[q]) for q in open_q]
    out = {"condition": name, "units": units, "runtime_s": round(time.time() - t0, 2), "slices": {}}
    for sname, fn in slices.items():
        sub = [r for r in closed if fn(attrs[r.query])]
        m = ib.closed_set_metrics(sub)
        if units != "euclidean":  # AD-179 tier thresholds only exist in raw distance units
            for k in ("correct_tier1", "correct_tier2", "wrong_tier1", "wrong_tier2"):
                m.pop(k, None)
        if sub:
            m["rank1_ci95"] = ib.cluster_bootstrap(sub, ib.rank1, n_boot=500)
            per = {}
            for r in sub:
                per.setdefault(r.identity, []).append(r.true_rank == 1)
            m["rank1_identity_macro"] = float(np.mean([np.mean(v) for v in per.values()]))
        out["slices"][sname] = m
    out["open_set"] = ib.open_set_metrics(opened) if units == "euclidean" else {"n_probes": len(opened)}
    out["open_set"]["dir@fpir0.05"] = ib.dir_at_fpir(closed, opened, 0.05)
    out["open_set"]["dir@fpir0.10"] = ib.dir_at_fpir(closed, opened, 0.10)
    i, j, gen = ib.verification_pairs(labels, groups, gallery)
    dist = bench_kwargs.get("dist")
    sims = -dist[i, j] if dist is not None else np.einsum("ij,ij->i", emb[i], emb[j])
    g, imp = sims[gen], sims[~gen]
    out["verification"] = {
        "n_genuine": int(len(g)), "n_impostor": int(len(imp)), "auc": ib.roc_auc(g, imp),
        "tar@far1e-2": ib.tar_at_far(g, imp, 1e-2)[0], "tar@far1e-3": ib.tar_at_far(g, imp, 1e-3)[0],
    }
    return out, closed, opened


def git_commit() -> str | None:
    try:
        return subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--extra-emb", action="append", default=[], help="name=path.npy (n x d, row-aligned)")
    ap.add_argument("--per-query-out", type=Path)
    ap.add_argument("--photo-years", type=Path, help="JSON photo_key -> {expected_year} from the CORAL date model; fills photos without a Gemini label")
    args = ap.parse_args()

    for o in (args.out, args.per_query_out):
        if o:
            assert_safe_output(o, inputs=[args.cache, args.photo_years], protected_dirs=[args.data_dir])
    face_ids, rows, labels, candidate_of, photo_keys, years, births = load_snapshot(args.data_dir)
    year_source = {k: "gemini_label" for k in years}
    if args.photo_years:
        for key, rec in json.load(open(args.photo_years)).items():
            if key not in years:
                years[key] = int(round(rec["expected_year"]))
                year_source[key] = "coral_model"
    cache = np.load(args.cache, allow_pickle=True)
    validate_cache_rows(cache, face_ids)
    status = cache["status"]
    stored = l2n(np.stack([r["mu"] for r in rows]).astype(np.float32))
    raw_norm = np.array([float(r.get("quality") or 0) for r in rows])
    crops_gray = cache["crops"].mean(axis=3).astype(np.uint8)

    # Every condition must score the SAME faces in ONE embedding space, so anchors
    # the production detector cannot re-find are excluded for all conditions.
    redetected = status != "no_detection"
    n_anchor_total = int((labels != "").sum())
    labels = np.where(redetected, labels, "")
    anchors = np.where(labels != "")[0]
    # One reviewed exposure map for every condition: exact-file duplicates plus
    # near-duplicate faces searched over ALL faces (anchors, candidates, inbox).
    groups, links = snapshot_groups(args.data_dir, face_ids, photo_keys, stored, cache)
    closed_q = ib.eligible_closed_set_queries(labels, groups, anchors)
    open_q = ib.open_set_probes(labels, groups, anchors)
    attrs = {q: query_attributes(q, labels, groups, anchors, photo_keys, years, births, rows, raw_norm)
             for q in set(closed_q) | set(open_q)}
    low_cut = float(np.quantile([attrs[q]["raw_norm"] for q in closed_q], 1 / 3))
    slices = slice_defs(attrs, low_cut)

    conditions = {"C0_production_stored": (stored, {})}
    if "emb_r50" in cache.files:
        ok = status != "no_detection"
        tta = stored.copy()
        tta[ok] = l2n(cache["emb_r50"][ok] + cache["emb_r50_flip"][ok])
        conditions["C1_flip_tta"] = (tta, {})
    t_feat = time.time()
    d0 = ib.distance_matrix(stored)
    cohort = np.where((labels == "") & (candidate_of == "") & redetected)[0]
    conditions["C2_snorm"] = (stored, {"dist": ib.snorm_matrix(d0, cohort, groups), "units": "z"})
    weights = np.clip(raw_norm, 1e-3, None)
    conditions["C3_quality_weighted_prototype"] = (stored, {"prototype": True, "weights": weights, "units": "euclidean_proto"})
    conditions["C4_k_reciprocal"] = (stored, {"dist": ib.k_reciprocal_matrix(d0, groups), "units": "jaccard_mix"})
    transform_seconds = round(time.time() - t_feat, 1)
    for spec in args.extra_emb:
        name, path = spec.split("=", 1)
        extra = l2n(np.load(path).astype(np.float32))
        conditions[name] = (extra, {})
        # Pre-registered combination (no tuning): challenger + the same S-norm cohort.
        conditions[f"{name}+snorm"] = (extra, {"dist": ib.snorm_matrix(ib.distance_matrix(extra), cohort, groups), "units": "z"})

    receipt = {
        "campaign": "photo-intel-2026-12-08",
        "git_commit": git_commit(),
        "python": platform.python_version(),
        "data_snapshot": {
            "embeddings_mtime": time.ctime((args.data_dir / "embeddings.npy").stat().st_mtime),
            "identities_mtime": time.ctime((args.data_dir / "identities.json").stat().st_mtime),
            "n_faces": len(face_ids),
            "n_anchor_faces_total": n_anchor_total,
            "n_anchor_faces_redetected_used": int(len(anchors)),
            "n_confirmed_identities_with_anchors": int(len(set(labels[anchors]))),
            "n_model_candidate_faces": int((candidate_of != "").sum()),
            "n_exposure_groups_over_anchors": int(len(set(groups[anchors]))),
            "n_near_duplicate_links": len(links),
            "near_duplicate_link_reasons": [r for _i, _j, r in links][:50],
            "n_closed_set_queries": len(closed_q),
            "n_open_set_probes": len(open_q),
            "n_photos_with_estimated_year": len(years),
            "year_sources": dict(__import__("collections").Counter(year_source.values())),
            "n_identities_with_documented_birth": len(births),
            "cache_detection_status": {s: int((status == s).sum()) for s in np.unique(status)},
            "low_quality_norm_cut": low_cut,
        },
        "slice_counts": {s: int(sum(1 for q in closed_q if fn(attrs[q]))) for s, fn in slices.items()},
        "conditions": {},
        "paired_vs_C0": {},
    }

    per_query = {}
    base_closed = None
    receipt["transform_precompute_seconds"] = transform_seconds
    for name, (emb, kw) in conditions.items():
        out, closed, opened = evaluate_condition(name, emb, labels, groups, anchors, closed_q, open_q, attrs, slices, **kw)
        receipt["conditions"][name] = out
        per_query[name] = closed
        if base_closed is None:
            base_closed = closed
        else:
            receipt["paired_vs_C0"][name] = {
                s: ib.paired_bootstrap_delta(
                    [r for r in base_closed if fn(attrs[r.query])], [r for r in closed if fn(attrs[r.query])], ib.rank1, n_boot=500
                )
                for s, fn in slices.items()
                if any(fn(attrs[r.query]) for r in closed)
            }
        print(f"{name}: rank1={out['slices']['all']['rank1']:.4f} n={out['slices']['all']['n_queries']} "
              f"dir@fpir.10={out['open_set']['dir@fpir0.10']['dir']:.3f} auc={out['verification']['auc']:.4f}")

    # Easy-case-bias controls: reproduce the legacy protocol's inflation sources.
    no_dedup_groups = np.arange(len(face_ids))  # every face its own group (old behaviour)
    legacy_closed_q = ib.eligible_closed_set_queries(labels, no_dedup_groups, anchors)
    bench = ib.Benchmark(emb=stored, labels=labels, groups=no_dedup_groups, gallery_rows=anchors)
    legacy = [bench.query(q) for q in legacy_closed_q]
    in_top5 = [r for r in legacy if r.true_rank is not None and r.true_rank <= 5]
    receipt["controls"] = {
        "_note": "Controls deliberately relax the protocol: no_exposure_dedup and legacy_shortlist_filter "
                 "allow same-exposure matches (legacy behaviour); gallery_with_model_candidates scores "
                 "model-labelled faces (production behaviour). They are not results.",
        "no_exposure_dedup_rank1": ib.rank1(legacy),
        "no_exposure_dedup_n": len(legacy),
        "legacy_shortlist_filter_rank1": ib.rank1(in_top5),
        "legacy_shortlist_filter_n_kept": len(in_top5),
        "dedup_rank1": receipt["conditions"]["C0_production_stored"]["slices"]["all"]["rank1"],
    }
    rng = np.random.default_rng(3)
    shuffled = labels.copy()
    shuffled[anchors] = rng.permutation(labels[anchors])
    sb = ib.Benchmark(emb=stored, labels=shuffled, groups=groups, gallery_rows=anchors)
    sq = ib.eligible_closed_set_queries(shuffled, groups, anchors)
    receipt["controls"]["label_shuffle_rank1"] = ib.rank1([sb.query(q) for q in sq])
    # Production also scores against model-proposed candidate faces (extract_face_ids
    # includes candidate_ids). Same anchor queries, gallery widened with candidates.
    prod_labels = labels.copy()
    cand_rows = np.where((candidate_of != "") & redetected)[0]
    prod_labels[cand_rows] = candidate_of[cand_rows]
    prod_gallery = np.where(prod_labels != "")[0]
    pb = ib.Benchmark(emb=stored, labels=prod_labels, groups=groups, gallery_rows=prod_gallery)
    prod_res = [pb.query(q) for q in closed_q]
    receipt["controls"]["gallery_with_model_candidates"] = {
        "rank1": ib.rank1(prod_res), "n_candidate_faces_added": int(len(cand_rows)),
        "delta_vs_anchor_only": ib.paired_bootstrap_delta(per_query["C0_production_stored"], prod_res, ib.rank1, n_boot=500),
    }

    # Age-gap holdout: same-identity gallery restricted to photos >= N estimated years away.
    year_arr = np.array([years.get(k, np.nan) for k in photo_keys], dtype=np.float64)
    birth_arr = np.array([births.get(l, np.nan) if l else np.nan for l in labels], dtype=np.float64)
    age_arr = year_arr - birth_arr
    receipt["age_gap_holdout"] = {}
    holdouts = {f"gap>={g}y": ("gap", g) for g in (10, 20, 30)}
    holdouts["child(<16)_vs_adult(>=20)_gallery"] = ("child", None)
    for hname, (kind, gap) in holdouts.items():
        plan = {}
        for q in closed_q:
            if kind == "gap":
                ex = ib.age_gap_holdout_exclusions(q, labels, groups, anchors, year_arr, gap)
            else:
                if not (age_arr[q] < 16):
                    continue
                same = anchors[(labels[anchors] == labels[q]) & (groups[anchors] != groups[q])]
                adult = same[age_arr[same] >= 20]
                ex = np.setdiff1d(same, adult) if len(adult) else None
            if ex is not None:
                plan[q] = ex
        block = {"n_queries": len(plan), "n_identities": len({labels[q] for q in plan}), "conditions": {}}
        base = None
        for name, (emb, kw) in conditions.items():
            if kw.get("prototype"):
                continue
            bench = ib.Benchmark(emb=emb, labels=labels, groups=groups, gallery_rows=anchors,
                                 **{k: v for k, v in kw.items() if k != "units"})
            res = [bench.query(q, exclude_rows=ex) for q, ex in plan.items()]
            errs = {}
            for r in res:
                if r.true_rank != 1:
                    key = tuple(sorted((r.identity, str(r.best_identity))))
                    errs[key] = errs.get(key, 0) + 1
            n_err = sum(errs.values())
            m_conf = {"n_errors": n_err, "top_confused_pair_share": (max(errs.values()) / n_err) if n_err else None}
            m = {"rank1": ib.rank1(res), "confusions": m_conf, "rank5": float(np.mean([(r.true_rank or 99) <= 5 for r in res])) if res else None}
            if res:
                m["rank1_ci95"] = ib.cluster_bootstrap(res, ib.rank1, n_boot=500)
                if base is None:
                    base = res
                else:
                    m["paired_delta_vs_C0"] = ib.paired_bootstrap_delta(base, res, ib.rank1, n_boot=1000)
            block["conditions"][name] = m
        receipt["age_gap_holdout"][hname] = block
        print(hname, block["n_queries"], {k: round(v["rank1"], 3) for k, v in block["conditions"].items() if v["rank1"] is not None})

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, indent=2, default=float))
    if args.per_query_out:
        dump = {
            name: [
                {"q": r.query, "person": ib.anonymize(r.identity), "rank": r.true_rank, "best_d": r.best_distance,
                 "true_d": r.true_distance, **{k: v for k, v in attrs[r.query].items()}}
                for r in res
            ]
            for name, res in per_query.items()
        }
        args.per_query_out.write_text(json.dumps(dump, default=float))
    print(json.dumps(receipt["controls"], indent=1))


if __name__ == "__main__":
    main()
