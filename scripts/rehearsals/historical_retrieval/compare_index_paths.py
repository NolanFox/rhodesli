"""Compare the desk's fresh and delayed index on seven named federal period captures."""

import argparse
import csv
import hashlib
import itertools
import json
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from core.embeddings_io import load_embeddings
from core.identity_scoring import compute_min_distance
from core.ingest_inbox import extract_faces
from scripts.curator_face_comparisons import _vectors, index_fresh_intake, local_model_profile
from scripts.curator_workspace import CuratorWorkspace
from scripts.evaluate_review_retrieval import DISPLAY_DISTANCE
from scripts.rehearsals.archive_album.compare_regions import iou
from scripts.rehearsals.historical_retrieval.run import MODEL_HASHES, verify


def read_panel(name):
    with Path(__file__).with_name(name + ".tsv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def source_region(faces, box):
    candidates = [face for face in faces if iou(face["bbox"], box) >= 0.5]
    return candidates[0]["mu"] if len(candidates) == 1 else None


def distance(first, second):
    return compute_min_distance(first, [second])


def prepare_input(originals, rows, temporary):
    folder = temporary / "inputs"
    folder.mkdir()
    manifest = {
        "schema": "private-photo-intake/1", "collection_ref": "federal-photographs",
        "batch_ref": "published-index-path-replay", "collection": "Federal photographs",
        "source": "Mohanty et al. Figure 8 and section 6.3", "custodian": "Public research replay",
        "rights": "Catalog records referenced in the Civil War panels",
        "review_approved_by": "Published historical retrieval rehearsal",
        "approved_at": "2026-12-02T00:00:00+00:00", "assets": [],
    }
    for key, row in rows.items():
        path = originals / row["file"]
        verify(path, row["sha256"])
        png = folder / (key + ".png")
        with Image.open(path) as image:
            image.convert("RGB").save(png)
        manifest["assets"].append({
            "asset_ref": key, "path": png.name, "sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
        })
    dest = folder / "manifest.json"
    dest.write_text(json.dumps(manifest))
    return dest


def stored_vectors(bundle):
    with _vectors(bundle) as db:
        return {row["region"]: np.frombuffer(row["value"], dtype="<f4").copy()
                for row in db.execute("SELECT region, value FROM vector")}


def compare_paths(originals, rows, temporary):
    manifest = prepare_input(originals, rows, temporary)
    desk = CuratorWorkspace(temporary / "desk")
    batch, fresh = desk.import_manifest(manifest, detector=extract_faces)
    if not fresh:
        raise ValueError("Expected an isolated new intake")
    bundle = desk.batches / batch / "bundle"
    clone = temporary / "independent-fresh-index"
    shutil.copytree(bundle, clone)
    profile = local_model_profile()
    index_fresh_intake(clone, batch, profile)
    by_crop = {}

    def count_detections(path, **kwargs):
        faces, width, height = extract_faces(path, **kwargs)
        by_crop[hashlib.sha256(path.read_bytes()).hexdigest()] = len(faces)
        return faces, width, height

    replay, created = desk.import_manifest(manifest, detector=count_detections, comparison_model=profile)
    if replay != batch or created:
        raise ValueError("Expected the normal existing-batch index path")
    fresh_vectors, crop_vectors = stored_vectors(clone), stored_vectors(bundle)
    stored = {face["face_id"]: face for face in load_embeddings(bundle / "data" / "embeddings.npy")}
    result, vectors = {}, {"original": {}, "crop": {}, "source_box": {}}
    for item in desk.items():
        key = item.primary["asset_ref"]
        faces = item.regions[1:]
        result[key] = {"intake_face_count": len(faces)}
        if len(faces) != 1:
            continue
        region = faces[0]
        crop = item.crop(region)
        digest = hashlib.sha256(crop.read_bytes()).hexdigest()
        with Image.open(crop) as display:
            crop_size = display.size
        result[key].update(crop_sha256=digest, crop_size=crop_size, crop_face_count=by_crop[digest])
        for kind, table in (("original", fresh_vectors), ("crop", crop_vectors)):
            if region in table:
                vectors[kind][key] = table[region]

        # A separate detection pass on the whole source; no saved intake embedding is consulted.
        original = item.image()  # All seven source transports are PNG originals.
        verify(original, item.primary["sha256"])
        found, width, height = extract_faces(original, prefer_hybrid=False)
        box = np.asarray(stored[region]["bbox"], dtype=float)
        delta = (box[2:] - box[:2]) * 0.1
        shifted = np.clip(box + np.tile(delta, 2), 0, [width, height, width, height])
        corners = [[x, y, x + 8, y + 8] for x in (0, width - 8) for y in (0, height - 8)]
        background = next(corner for corner in corners if not iou(box, corner))
        result[key]["source_detection_count"] = len(found)
        for variant, bounds in (("saved", box), ("shifted", shifted), ("background", background)):
            vector = source_region(found, bounds)
            result[key][variant + "_matches"] = vector is not None
            if vector is not None and key in vectors["original"]:
                result[key][variant + "_original_distance"] = distance(vector, vectors["original"][key])
            if variant == "saved" and vector is not None:
                vectors["source_box"][key] = vector
        if key in vectors["crop"] and key in vectors["original"]:
            result[key]["crop_original_distance"] = distance(vectors["crop"][key], vectors["original"][key])
    return result, vectors, profile


def score(panel, vectors):
    gallery = [row for row in panel if row["role"] == "gallery"]
    results = []
    for probe in (row for row in panel if row["role"] == "probe"):
        modes = itertools.product(("original", "crop"), repeat=len(gallery) + 1)
        for combination in itertools.chain(modes, [("source_box",) * (len(gallery) + 1)]):
            q_mode, *g_modes = combination
            query = vectors[q_mode].get(probe["capture"])
            mated = any(g["person"] == probe["person"] for g in gallery)
            for withhold in ((False, True) if mated else (False,)):
                present = [(g, mode) for g, mode in zip(gallery, g_modes)
                           if not withhold or g["person"] != probe["person"]]
                candidates = sorted(
                    (distance(query, vectors[mode][g["capture"]]), g["person"])
                    for g, mode in present if query is not None and g["capture"] in vectors[mode]
                )
                true_dist = next((d for d, person in candidates if person == probe["person"]), None)
                rank = sum(d <= true_dist for d, _ in candidates) if true_dist is not None else None
                results.append({
                    "probe": probe["capture"], "query_path": q_mode, "gallery_paths": g_modes,
                    "gallery_order": [g["capture"] for g in gallery], "hold_mate_out": withhold,
                    "gallery_slots": len(present), "scoreable_slots": len(candidates),
                    "mate_expected": mated and not withhold, "true_rank": rank,
                    "nearest": candidates[0] if candidates else None,
                    "shown": bool(candidates and candidates[0][0] < DISPLAY_DISTANCE),
                })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("federal_sources", type=Path)
    parser.add_argument("fresh_output", type=Path)
    args = parser.parse_args()
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    for name, digest in MODEL_HASHES.items():
        verify(Path.home() / ".insightface/models/buffalo_l" / name, digest)
    panels = {name: read_panel(name) for name in ("civil_war", "civil_war_extension")}
    rows = {r["capture"]: r for panel in panels.values() for r in panel}
    with tempfile.TemporaryDirectory() as temporary:
        counts, vectors, profile = compare_paths(args.federal_sources, rows, Path(temporary))
    findings = {
        "model_profile": profile, "display_distance_exclusive": DISPLAY_DISTANCE,
        "counts_and_drift": counts, "policies": {name: score(panel, vectors) for name, panel in panels.items()},
    }
    with args.fresh_output.open("x", encoding="utf-8") as handle:
        json.dump(findings, handle, allow_nan=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
