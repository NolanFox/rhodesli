"""Rank a frozen Owner review A panel using previously exported, purpose-approved local vectors."""

import argparse
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path

import numpy as np

from core.identity_scoring import score_identity_distances
from scripts.evaluate_owner_review import SCANS, SHA, digest, plan, read_manifest, reviewed_rows


def file_hash(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def rank(panel, extracted, arrays):
    """Use only reviewed region/source links. A missing gallery feature still counts in the truth gallery."""
    expected = {r["id"]: r for r in [*panel["gallery"], *panel["probes"]]}
    if not panel["gallery"] or not panel["probes"]:
        raise ValueError("No independently eligible gallery and probes to rank.")
    if extracted.get("schema") != "rhodesli-region-vectors/1" or extracted.get("panel_sha256") != digest(panel):
        raise ValueError("The feature map is not tied to the current reviewed panel.")
    if not (
        extracted.get("scorer_version")
        and isinstance(extracted.get("model_sha256"), str)
        and SHA.fullmatch(extracted["model_sha256"])
        and extracted.get("training_exposure")
    ):
        raise ValueError("Record the frozen scorer, model checksum and prior exposure.")
    regions = extracted["regions"]
    if set(regions) != set(expected):
        raise ValueError("Every eligible gallery region and probe needs an explicit feature status.")
    vector_keys = {k for k, v in regions.items() if v.get("status") == "available"}
    if set(arrays) != vector_keys:
        raise ValueError("Unexpected or missing vector members in the restricted export.")
    vectors = {}
    for key, row in regions.items():
        source = expected[key]
        if (
            row.get("source_sha256") != source["sha256"]
            or row.get("box_xyxy") != source["box_xyxy"]
            or row.get("status") not in ("available", "no_detection", "no_crop")
        ):
            raise ValueError("A feature has different source geometry, digest or status.")
        if key in vector_keys:
            array = arrays[key]
            if (
                array.dtype.kind != "f"
                or array.shape != (512,)
                or not np.isfinite(array).all()
                or abs(float(np.linalg.norm(array)) - 1) > 0.001
            ):
                raise ValueError(
                    "The incumbent scorer expects one finite normalized 512-dimensional vector per region."
                )
            vectors[key] = array
    gallery = {r["id"]: {"embeddings": vectors[r["id"]][None, :]} for r in panel["gallery"] if r["id"] in vectors}
    results = {}
    for probe in panel["probes"]:
        key = probe["id"]
        status = regions[key]["status"]
        ranked = []
        if status == "available":
            ranked = [
                [candidate["identity_id"], candidate["distance"]]
                for candidate in score_identity_distances(vectors[key], gallery)
            ]
            status = "returned" if ranked else "no_candidate"
        results[key] = {"status": status, "ranked": ranked}
    return {
        "schema": "rhodesli-owner-ranks/1",
        "score_space": "best-linkage-euclidean",
        "scorer_version": extracted["scorer_version"],
        "model_sha256": extracted["model_sha256"],
        "training_exposure": extracted["training_exposure"],
        "panel_sha256": digest(panel),
        "gallery_without_feature": len(panel["gallery"]) - len(gallery),
        "probes": results,
    }


def approved_rank(panel, approval, feature_map_path, vectors_path, manifest_sha, review_sha):
    if not panel["gallery"] or not panel["probes"]:
        raise ValueError("No eligible panel; feature files were not opened.")
    if (
        approval.get("scope") != "local-offline-retrieval"
        or sorted(approval.get("source_ids", [])) != list(SCANS)
        or not approval.get("approval_ref")
        or not approval.get("rights_ref")
        or approval.get("manifest_sha256") != manifest_sha
        or approval.get("review_sha256") != review_sha
        or approval.get("panel_sha256") != digest(panel)
    ):
        raise ValueError("This local vector panel lacks source-specific retrieval and rights authorization.")
    feature_bytes = feature_map_path.read_bytes()
    vector_bytes = vectors_path.read_bytes()
    if sha256(feature_bytes).hexdigest() != approval.get("feature_map_sha256") or sha256(
        vector_bytes
    ).hexdigest() != approval.get("vectors_sha256"):
        raise ValueError("A frozen authorized feature file changed.")
    extracted = json.loads(feature_bytes)
    with np.load(BytesIO(vector_bytes), allow_pickle=False) as arrays:
        scores = rank(panel, extracted, arrays)
    scores.update(manifest_sha256=manifest_sha, review_sha256=review_sha)
    return scores


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("manifest", "review", "feature-map", "vectors", "approval", "scores-out"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--distinct-print-evidence", default="")
    args = cli.parse_args()
    cases = read_manifest(args.manifest)
    panel = plan(cases, reviewed_rows(args.review, cases), distinct_print_evidence=args.distinct_print_evidence)
    scores = approved_rank(
        panel,
        json.loads(args.approval.read_text()),
        args.feature_map,
        args.vectors,
        file_hash(args.manifest),
        file_hash(args.review),
    )
    with os.fdopen(os.open(args.scores_out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as output:
        json.dump(scores, output, indent=2)
        output.write("\n")
    print(
        json.dumps(
            {
                "scores_sha256": digest(scores),
                "probes": len(scores["probes"]),
                "gallery_without_feature": scores["gallery_without_feature"],
            }
        )
    )


if __name__ == "__main__":
    main()
