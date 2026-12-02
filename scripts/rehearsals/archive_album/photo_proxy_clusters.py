"""Replay the published Fig. 8 photographic proxy panel through Rhodesli's AD-179 backfill."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from core.auto_cluster import TIER_1_THRESHOLD, TIER_2_THRESHOLD, run_backfill

# The published reference row is fixed before ranking; every entry is a different exposure.
PANEL = {
    "townsend-gallery": ("person-1", "gallery", "loc:2018667326"),
    "townsend-probe": ("person-1", "probe", "loc:2017894259"),
    "ruffin-gallery": ("person-2", "gallery", "loc:2017894020"),
    "ruffin-probe": ("person-2", "probe", "nara:530493"),
}


def coordinates(packet):
    """Recover distance-equivalent coordinates, avoiding another read/inference of biometric features."""
    counts = packet["detected_face_counts"]
    if set(counts) != set(PANEL) or any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("Expected a nonnegative detection count for each fixed source.")
    keys = [k for k in PANEL if counts[k] == 1]
    supplied = packet["distances"]
    if set(supplied) != set(keys) or any(set(supplied[k]) != set(keys) for k in keys):
        raise ValueError("Every eligible capture needs its whole pairwise distance row.")
    if not keys:
        return {}, 0.0
    matrix = np.array([[supplied[x][y] for y in keys] for x in keys], dtype=np.float64)
    if (
        not np.isfinite(matrix).all()
        or np.any(matrix < 0)
        or np.any(matrix > 2.000001)
        or not np.allclose(matrix, matrix.T, atol=1e-8, rtol=0)
        or not np.allclose(matrix.diagonal(), 0, atol=1e-8)
    ):
        raise ValueError("Malformed normalized Euclidean distance matrix.")
    # Double-center squared distances, then factor the Gram matrix. Only L2 distance
    # enters the existing scorer; these are not the trained model's coordinates.
    center = np.eye(len(keys)) - np.ones((len(keys), len(keys))) / len(keys)
    gram = -0.5 * center @ (matrix**2) @ center
    values, basis = np.linalg.eigh(gram)
    if min(values) < -1e-6:
        raise ValueError("Input distances are not Euclidean.")
    coords = (basis * np.sqrt(np.clip(values, 0, None))).astype(np.float32)
    recovered = np.linalg.norm(coords[:, None, :] - coords[None, :, :], axis=-1)
    error = float(np.max(np.abs(matrix - recovered)))
    if error > 1e-6:
        raise ValueError("The accepted coordinates do not preserve the frozen distances.")
    return {k: {"mu": coords[i]} for i, k in enumerate(keys)}, error


def panel_backfill(gallery, probes, vectors, matrix, workdir):
    records = {}
    for key in gallery + probes:
        subject, role, _ = PANEL[key]
        group = subject if role == "gallery" else key
        records[group] = {"state": "CONFIRMED" if role == "gallery" else "INBOX", "anchor_ids": [key], "name": group}
    result = run_backfill(
        {"identities": records},
        vectors,
        log_path=workdir / "discovery.json",
        dry_run=True,
        face_to_photo={k: row[2] for k, row in PANEL.items()},
    )
    actions = {k: ("no_feature", None) if k not in vectors else ("no_match", None) for k in probes}
    for tier in ("tier_1", "tier_2"):
        for r in result[tier + "_results"]:
            actions[r["face_id"]] = (tier, r["target_identity_id"])
    if result["total_processed"] != sum(k in vectors for k in probes):
        raise ValueError("The backfill omitted a query that had exactly one indexed face.")
    # Independently check the *original* numbers and source order, including threshold/tie outcomes.
    for k in probes:
        if k not in vectors:
            continue
        candidates = sorted((matrix[k][g], i, g) for i, g in enumerate(gallery) if g in vectors)
        expected = ("no_match", None)
        if candidates:
            distance, _, g = candidates[0]
            if distance < TIER_2_THRESHOLD:
                expected = ("tier_1" if distance < TIER_1_THRESHOLD else "tier_2", PANEL[g][0])
        if actions[k] != expected:
            raise ValueError("Backfill disagrees with the original frozen score order or threshold.")
    return actions


def partition(actions, tiers):
    cluster = {}
    truth = {k: s for k, (s, _, _) in PANEL.items()}
    for key, (subject, role, _) in PANEL.items():
        if role == "gallery":
            cluster[key] = subject
        else:
            tier, match = actions[key]
            cluster[key] = match if tier in tiers else key
    pairs = Counter()
    for a, b in combinations(PANEL, 2):
        actual = truth[a] == truth[b]
        linked = cluster[a] == cluster[b]
        pairs[
            {
                (True, True): "true_links",
                (False, True): "false_links",
                (True, False): "false_splits",
                (False, False): "true_separations",
            }[actual, linked]
        ] += 1
    tp, fp, fn = pairs["true_links"], pairs["false_links"], pairs["false_splits"]
    purity = sum(
        max(Counter(truth[k] for k in PANEL if cluster[k] == group).values()) for group in set(cluster.values())
    )
    return {
        "clusters": len(set(cluster.values())),
        "pairs": len(list(combinations(PANEL, 2))),
        "true_links": tp,
        "false_links": fp,
        "false_splits": fn,
        "true_separations": pairs["true_separations"],
        "pairwise_precision": tp / (tp + fp) if tp + fp else None,
        "pairwise_recall": tp / (tp + fn),
        "size_weighted_purity": purity / len(PANEL),
    }


def outcomes(actions):
    counts = {
        key: 0
        for key in (
            "correct_candidate",
            "false_candidate",
            "correct_suggestion",
            "false_suggestion",
            "no_match",
            "no_feature",
        )
    }
    for k, (tier, target) in actions.items():
        if tier in ("no_match", "no_feature"):
            counts[tier] += 1
        else:
            which = "correct" if target == PANEL[k][0] else "false"
            counts[which + ("_candidate" if tier == "tier_1" else "_suggestion")] += 1
    return {"all_probes": len(actions), **counts}


def evaluate(packet):
    if (TIER_1_THRESHOLD, TIER_2_THRESHOLD) != (0.85, 1.30):
        raise ValueError("Thresholds differ from the frozen protocol.")
    vectors, error = coordinates(packet)
    gallery = [k for k, (_, r, _) in PANEL.items() if r == "gallery"]
    probes = [k for k, (_, r, _) in PANEL.items() if r == "probe"]
    if len({r[2] for r in PANEL.values()}) != len(PANEL):
        raise ValueError("Capture leakage.")
    with TemporaryDirectory(prefix="rhodesli-proxy-clusters-") as tmp:
        matrix = packet["distances"]

        def run(g, p):
            return panel_backfill(g, p, vectors, matrix, Path(tmp))

        mated = run(gallery, probes)
        absent = {}
        for probe in probes:
            other = [g for g in gallery if PANEL[g][0] != PANEL[probe][0]]
            absent.update(run(other, [probe]))
    return {
        "schema": "rhodesli-public-photo-cluster-replay/1",
        "subjects": 2,
        "source_exposures": 4,
        "exactly_one_face": len(vectors),
        "mated": outcomes(mated),
        "mate_withheld": outcomes(absent),
        "all_singletons": partition(mated, set()),
        "candidate_tier": partition(mated, {"tier_1"}),
        "if_all_suggestions_accepted": partition(mated, {"tier_1", "tier_2"}),
        "max_pairwise_reconstruction_error": error,
        "normal_code_path": "core.auto_cluster.run_backfill(dry_run=True)",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distance_matrix", type=Path)
    args = parser.parse_args()
    data = args.distance_matrix.read_bytes()
    print(json.dumps(dict(evaluate(json.loads(data)), distance_artifact_sha256=sha256(data).hexdigest()), indent=2))
