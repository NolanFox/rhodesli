#!/usr/bin/env python3
"""Offline chronology audit over the local data snapshot (issue #16).

Read-only. Builds lifespans from identity metadata (GEDCOM-derived full dates,
year fields) and gedcom_matches.json, keeping every claim with its source and
flagging records whose own claims disagree. Annotations come from identity
anchors (human) and candidates (model proposals). Embedded-portrait roles and
per-face apparent ages come from stored Gemini face alignments and are labelled
model-inferred. Capture dates come from stored Gemini date labels (estimates);
photo_index ``date_taken`` is a scan/EXIF date and is never used as capture date.

Writes a detailed local report (contains identity ids; keep out of git) and
prints an anonymized summary suitable for a public receipt.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from rhodesli_ml import chronology as ch  # noqa: E402

EMBEDDED_PAT = re.compile(r"framed|picture|portrait|poster|drawing|inset|newspaper|photograph|illustration|reflection|mirror|headstone|profile picture", re.I)


def build_lifespans(identities: dict, gedcom_matches: list[dict]) -> tuple[dict[str, ch.Lifespan], list[dict]]:
    lifespans, disagreements = {}, []
    gm = {m["identity_id"]: m for m in gedcom_matches if m.get("status") == "confirmed"}
    for iid, ident in identities.items():
        if ident.get("merged_into"):
            continue
        meta = ident.get("metadata") or {}
        xref = meta.get("gedcom_xref") or (gm.get(iid) or {}).get("gedcom_xref") or ""
        claims = {"birth": [], "death": []}
        for kind in ("birth", "death"):
            full = ch.parse_year_claim(meta.get(f"{kind}_date_full"), source=f"identity_metadata.{kind}_date_full {xref}".strip())
            yr = ch.parse_year_claim(meta.get(f"{kind}_year"),
                                     source=f"identity_metadata.{kind}_year ({meta.get(f'{kind}_year_source') or 'unsourced'})")
            gmc = ch.parse_year_claim((gm.get(iid) or {}).get(f"gedcom_{kind}_year"), source=f"gedcom_match {xref}".strip())
            claims[kind] = [c for c in (full, gmc, yr) if c]
            years = {c.year for c in claims[kind]}
            if len(years) > 1:
                disagreements.append({"identity_id": iid, "field": kind,
                                      "claims": [{"year": c.year, "precision": c.precision, "source": c.source} for c in claims[kind]]})
        birth = claims["birth"][0] if claims["birth"] else None
        death = claims["death"][0] if claims["death"] else None
        # Disagreeing sources make the claim uncertain for strong flags.
        if birth and len({c.year for c in claims["birth"]}) > 1:
            birth = ch.DateClaim(birth.year, "approximate", birth.source + " [sources disagree]")
        if death and len({c.year for c in claims["death"]}) > 1:
            death = ch.DateClaim(death.year, "approximate", death.source + " [sources disagree]")
        if birth or death:
            lifespans[iid] = ch.Lifespan(iid, birth=birth, death=death)
    return lifespans, disagreements


def build_annotations(identities: dict, face_to_photo: dict, alignments: dict) -> list[ch.FaceAnnotation]:
    face_info = {}
    for photo in alignments.values():
        for f in photo.get("aligned_faces", []) or []:
            if f.get("face_id"):
                face_info[f["face_id"]] = f
    anns = []
    for iid, ident in identities.items():
        if ident.get("merged_into") or ident.get("state") not in ("CONFIRMED", "PROPOSED", "CONTESTED"):
            continue
        sources = [(a if isinstance(a, str) else a.get("face_id"), ch.HUMAN) for a in ident.get("anchor_ids", [])]
        sources += [(c, ch.MODEL) for c in ident.get("candidate_ids", [])]
        for fid, prov in sources:
            pid = face_to_photo.get(fid)
            if not fid or not pid:
                continue
            info = face_info.get(fid, {})
            reason = info.get("not_subject_reason") or ""
            if info.get("is_subject") is False and EMBEDDED_PAT.search(reason):
                role, rsrc = ch.EMBEDDED, f"gemini_face_alignment (model-inferred): {reason[:80]}"
            else:
                role, rsrc = ch.UNKNOWN_ROLE, "gemini says in-scene (model-inferred, unverified)" if info else ""
            age = info.get("estimated_age")
            anns.append(ch.FaceAnnotation(
                face_id=fid, photo_id=pid, identity_id=iid,
                provenance=prov if ident.get("state") == "CONFIRMED" else ch.MODEL,
                role=role, role_source=rsrc,
                apparent_age=float(age) if isinstance(age, (int, float)) else None,
                apparent_age_source="gemini_face_alignment (model estimate)" if age is not None else "",
            ))
    return anns


def build_captures(date_labels: list[dict]) -> dict[str, ch.CaptureEstimate]:
    caps = {}
    for lab in date_labels:
        try:
            y = int(str(lab.get("best_year_estimate"))[:4])
        except ValueError:
            continue
        lo = hi = y
        rng = re.findall(r"\d{4}", str(lab.get("probable_range") or ""))
        if len(rng) >= 2:
            lo, hi = int(rng[0]), int(rng[1])
        caps[lab["photo_id"]] = ch.CaptureEstimate(lab["photo_id"], y, min(lo, y), max(hi, y), source="gemini_date_label (estimate)")
    return caps


def exposure_map_from_cache(cache_path: Path | None, data_dir: Path, face_to_photo: dict) -> dict[str, str]:
    if not cache_path or not cache_path.exists():
        return {}
    from core.embeddings_io import load_face_data
    from rhodesli_ml.evaluation import identity_benchmark as ib

    fd = load_face_data(data_dir / "embeddings.npy")
    fids = list(fd)
    photo_keys = [face_to_photo.get(f) or f"file:{fd[f]['filename']}" for f in fids]
    emb = np.stack([fd[f]["mu"] for f in fids]).astype(np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    z = np.load(cache_path, allow_pickle=True)
    groups, _ = ib.build_exposure_groups(photo_keys, emb, crops_gray=z["crops"].mean(axis=3).astype(np.uint8))
    rep = {}
    for key, g in zip(photo_keys, groups):
        rep.setdefault(int(g), key)
    return {key: rep[int(g)] for key, g in zip(photo_keys, groups)}


def injection_recall(anns, lifespans, exposure_of, n: int, seed: int = 5) -> dict:
    """Plant synthetic lifespans that cannot overlap on real co-present human pairs
    (one pair per exposure) and measure how many the full data path flags."""
    import random

    by_photo: dict[str, list] = {}
    for a in anns:
        if a.provenance == ch.HUMAN:
            by_photo.setdefault(a.photo_id, []).append(a)
    pairs, seen_exposures = [], set()
    for pid, group in sorted(by_photo.items()):
        ids = sorted({a.identity_id for a in group})
        exp = exposure_of.get(pid, pid)
        if len(ids) >= 2 and exp not in seen_exposures:
            seen_exposures.add(exp)
            pairs.append((pid, ids[0], ids[1]))
    rng = random.Random(seed)
    picked = rng.sample(pairs, min(n, len(pairs)))
    hits = 0
    for pid, a, b in picked:
        planted = dict(lifespans)
        planted[a] = ch.Lifespan(a, birth=ch.DateClaim(1850, "year", "synthetic"), death=ch.DateClaim(1900, "year", "synthetic"))
        planted[b] = ch.Lifespan(b, birth=ch.DateClaim(1910, "year", "synthetic"), death=None)
        scope = {p for p in by_photo if exposure_of.get(p, p) == exposure_of.get(pid, pid)}
        flags = ch.audit(anns, planted, {}, exposure_of=exposure_of, scope_photo_ids=scope)
        if any(f.kind == "CO_PRESENCE" and set(f.identity_ids) == {a, b} and f.severity in ("strong", "strong_role_unverified", "explained") for f in flags):
            hits += 1
    return {"planted": len(picked), "recovered": hits, "recall": hits / len(picked) if picked else None,
            "eligible_exposures_with_2plus_human_identities": len(pairs)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--cache", type=Path, help="face_crop_cache npz for duplicate-exposure grouping")
    ap.add_argument("--out", required=True, type=Path, help="detailed LOCAL report (not for git)")
    ap.add_argument("--photo-years", type=Path, help="CORAL photo-year JSON to date photos without a Gemini label")
    ap.add_argument("--inject", type=int, default=0, help="plant N synthetic non-overlapping lifespans on real co-present pairs and report recall")
    args = ap.parse_args()

    d = args.data_dir
    identities = json.load(open(d / "identities.json"))["identities"]
    face_to_photo = json.load(open(d / "photo_index.json")).get("face_to_photo", {})
    alignments = json.load(open(d / "face_alignments.json"))
    lifespans, disagreements = build_lifespans(identities, json.load(open(d / "gedcom_matches.json")).get("matches", []))
    anns = build_annotations(identities, face_to_photo, alignments)
    caps = build_captures(json.load(open(d / "date_labels.json")).get("labels", []))
    exposure_of = exposure_map_from_cache(args.cache, d, face_to_photo)

    flags = ch.audit(anns, lifespans, caps, exposure_of=exposure_of)
    members: dict[str, list[str]] = {}
    for photo, exp in exposure_of.items():
        members.setdefault(exp, []).append(photo)
    coral = {}
    if args.photo_years and args.photo_years.exists():
        for key, rec in json.load(open(args.photo_years)).items():
            y = int(round(rec["expected_year"]))
            coral[key] = ch.CaptureEstimate(key, y, y - 5, y + 5, source="coral_decade_model (estimate)")
    flags += ch.check_duplicate_capture_dates(members, {**coral, **caps})
    n_dup_photos = sum(1 for k, v in exposure_of.items() if k != v)
    report = {
        "inputs": {
            "identities_with_lifespan": len(lifespans),
            "annotations": len(anns),
            "annotations_human": sum(a.provenance == ch.HUMAN for a in anns),
            "annotations_embedded_role": sum(a.role == ch.EMBEDDED for a in anns),
            "annotations_with_apparent_age": sum(a.apparent_age is not None for a in anns),
            "photos_with_capture_estimate": len(caps),
            "photos_collapsed_as_duplicate_exposures": n_dup_photos,
            "multi_photo_exposure_groups": sum(1 for v in members.values() if len(v) > 1),
        },
        "source_disagreements": disagreements,
        "flag_counts": dict(Counter(f"{f.kind}/{f.severity}" for f in flags)),
        "flags": [f.to_dict() for f in flags],
    }
    if args.inject:
        report["injection_test"] = injection_recall(anns, lifespans, exposure_of, args.inject)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2))
    print(json.dumps({"inputs": report["inputs"], "source_disagreements": len(disagreements),
                      "flag_counts": report["flag_counts"], "injection_test": report.get("injection_test")}, indent=1))


if __name__ == "__main__":
    main()
