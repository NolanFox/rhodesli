#!/usr/bin/env python3
"""Replay scored identity shortlists for a review-only open-set evaluation."""

import argparse
import hashlib
import json
import math
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


SCHEMA = "rhodesli-review-retrieval/1"
SPLITS = ("calibration", "holdout")
SLICES = (
    "old_scan", "blur", "tiny", "damaged", "age_gap_20_plus", "different_decades",
    "dense_group", "similar_relative", "tail",
)
# Compare the display envelope of the existing AD-179 threshold. This offline
# script has no write path and does not emulate canonical upload actions.
DISPLAY_DISTANCE = 1.30
MARGINS = (0.0, 0.05, 0.10, 0.15, 0.20)
DISTANCE_BINS = (0.85, 1.05, DISPLAY_DISTANCE)


@dataclass(frozen=True)
class Probe:
    mated: bool
    rank: int | None
    best_distance: float | None
    margin: float | None
    same_family_error: bool
    slices: tuple[str, ...]

    @property
    def correct(self) -> bool:
        return self.rank == 1


def _token(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError("Expected a nonempty provenance or grouping token.")
    return value


def _claim(owners, key, owner, error):
    if owners.setdefault(key, owner) != owner:
        raise ValueError(error)


def _validate(packet, human_verified):
    if packet.get("schema") != SCHEMA or packet.get("score_space") != "best-linkage-euclidean":
        raise ValueError("Unsupported review-retrieval schema or score space.")
    if human_verified:
        if packet.get("approval_scope") != "local-offline-retrieval":
            raise ValueError("The packet lacks local offline retrieval approval scope.")
        _token(packet["approval_ref"])
        _token(packet["scorer_version"])
    if set(packet["splits"]) != set(SPLITS):
        raise ValueError("Provide a distinct calibration and holdout split.")

    identities, families, captures, digests = {}, {}, {}, {}
    for split in SPLITS:
        block = packet["splits"][split]
        gallery = {}
        seen = set()
        for role in ("gallery", "probes"):
            if not isinstance(block[role], list) or not block[role]:
                raise ValueError("Each split must contain gallery sources and probes.")
            for row in block[role]:
                if human_verified and row.get("review_status") != "human_verified":
                    raise ValueError("Every scored source and probe needs independent human verification.")
                if human_verified:
                    _token(row["review_ref"])
                subject, family = _token(row["subject"]), _token(row["family_group"])
                capture, digest = _token(row["capture_group"]), row["sha256"]
                if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                    raise ValueError("Each source needs a SHA-256 digest.")
                _claim(identities, subject, (split, family), "Identity leaked between splits or changed family.")
                _claim(families, family, split, "Family group leaked between splits.")
                _claim(captures, capture, (split, role), "Capture group leaked between splits or gallery and probes.")
                _claim(digests, digest, capture, "Exact duplicate bytes appeared in multiple capture groups.")
                key = (subject, capture)
                if key in seen:
                    raise ValueError("A subject can appear only once per capture group.")
                seen.add(key)
                if role == "gallery":
                    gallery[subject] = family

        probes = [_parse_probe(row, gallery) for row in block["probes"]]
        if {probe.mated for probe in probes} != {True, False}:
            raise ValueError("Each split must include known mated and mate-absent probes.")
        yield probes


def _parse_probe(row, gallery):
    subject = row["subject"]
    mated = subject in gallery
    if row["truth"] != ("mated" if mated else "mate_absent"):
        raise ValueError("The human-reviewed match status contradicts gallery membership.")
    flags = row["slices"]
    if not isinstance(flags, list) or not set(flags) <= set(SLICES) or len(set(flags)) != len(flags):
        raise ValueError("Invalid probe slices.")
    ranked = row["ranked"]
    if not isinstance(ranked, list):
        raise ValueError("Each probe needs an explicit scored shortlist, which may be empty.")
    best_distance = margin = rank = None
    same_family_error = False
    seen = set()
    last_distance = -1
    for position, (candidate, distance) in enumerate(ranked, start=1):
        if candidate not in gallery or candidate in seen:
            raise ValueError("Shortlist candidates must be distinct identities in the scoped gallery.")
        if type(distance) not in (float, int) or not 0 <= distance <= 2 or not math.isfinite(distance):
            raise ValueError("Distances must be finite L2 distances between normalized vectors.")
        if distance < last_distance:
            raise ValueError("Shortlist order must match the frozen scorer's best-first export.")
        seen.add(candidate)
        last_distance = distance
        if candidate == subject:
            rank = position
        if position == 1:
            best_distance = distance
            same_family_error = candidate != subject and gallery[candidate] == row["family_group"]
        if position == 2:
            margin = round(distance - best_distance, 8)
    return Probe(mated, rank, best_distance, margin, same_family_error, tuple(flags))


def _shown(probe, minimum_margin):
    if probe.best_distance is None or probe.best_distance >= DISPLAY_DISTANCE:
        return False
    if minimum_margin is None:
        return True
    return probe.margin is not None and probe.margin >= minimum_margin


def _operating_counts(probes, minimum_margin):
    shown = [probe for probe in probes if _shown(probe, minimum_margin)]
    return Counter(
        shown=len(shown), correct=sum(probe.correct for probe in shown),
        wrong=sum(not probe.correct for probe in shown),
        mate_absent=sum(not probe.mated for probe in shown),
        wrong_mated=sum(probe.mated and not probe.correct for probe in shown),
        same_family_error=sum(probe.same_family_error for probe in shown),
    )


def _select_margin(calibration):
    """Prefer fewer wrong cards, allowing at most 5% fewer correct cards in calibration."""
    baseline = _operating_counts(calibration, None)
    options = []
    for margin in MARGINS:
        counts = _operating_counts(calibration, margin)
        if counts["wrong"] < baseline["wrong"] and counts["correct"] * 100 >= baseline["correct"] * 95:
            options.append((counts["wrong"], -counts["correct"], margin))
    return min(options)[-1] if options else None


def _fraction(numerator, denominator):
    return numerator / denominator if denominator else None


def _bucket(probe, minimum_margin):
    distance_bin = bisect_right(DISTANCE_BINS, probe.best_distance)
    return distance_bin, minimum_margin is not None and not _shown(probe, minimum_margin)


def _calibration_metrics(calibration, probes, minimum_margin):
    """Estimate top-candidate correctness, then evaluate only on returned top candidates."""
    count, correct = Counter(), Counter()
    for probe in calibration:
        if probe.best_distance is not None:
            key = _bucket(probe, minimum_margin)
            count[key] += 1
            correct[key] += probe.correct
    total = sum(count.values())
    returned = [probe for probe in probes if probe.best_distance is not None]
    without_candidate = len(probes) - len(returned)
    if not total:
        return {
            "scored": 0, "without_candidate": without_candidate, "without_calibration": len(returned),
            "brier": None, "ece_10_bins": None,
        }
    prior = (sum(correct.values()) + 1) / (total + 2)
    confidence, observed, bins = Counter(), Counter(), Counter()
    squared = 0.0
    for probe in returned:
        key = _bucket(probe, minimum_margin)
        probability = (correct[key] + 2 * prior) / (count[key] + 2)
        squared += (probability - probe.correct) ** 2
        bin_index = min(9, int(probability * 10))
        bins[bin_index] += 1
        confidence[bin_index] += probability
        observed[bin_index] += probe.correct
    scored = sum(bins.values())
    return {
        "scored": scored, "without_candidate": without_candidate, "without_calibration": 0,
        "brier": _fraction(squared, scored),
        "ece_10_bins": _fraction(sum(abs(confidence[i] - observed[i]) for i in bins), scored),
    }


def _evaluate_slice(probes, margin):
    mated = sum(probe.mated for probe in probes)
    ranked_mates = sum(probe.rank is not None for probe in probes)
    retrieval = {
        "probes": len(probes), "mated": mated, "mate_absent": len(probes) - mated,
        "empty_shortlists": sum(probe.best_distance is None for probe in probes),
        "mated_missing_from_shortlist": mated - ranked_mates,
        "rank1_conditioned_on_returning_mate": _fraction(sum(probe.correct for probe in probes), ranked_mates),
        "mrr": _fraction(sum(1 / probe.rank for probe in probes if probe.rank is not None), mated),
    }
    for k in (1, 3, 5):
        retrieval[f"recall_at_{k}"] = _fraction(sum(probe.rank is not None and probe.rank <= k for probe in probes), mated)

    policies = {"distance_only": None, "distance_and_margin": margin}
    for name, cutoff in policies.items():
        counts = _operating_counts(probes, cutoff)
        retrieval[name] = {
            **counts,
            "fallback": len(probes) - counts["shown"],
            "precision": _fraction(counts["correct"], counts["shown"]),
            "correct_show_rate_mated": _fraction(counts["correct"], mated),
            "false_show_rate_mate_absent": _fraction(counts["mate_absent"], len(probes) - mated),
        }
    return retrieval


def evaluate_fixed_policy(rows, gallery):
    """Score a frozen small panel at the existing display threshold without tuning."""
    probes = [_parse_probe(row, gallery) for row in rows]
    def summarize(items):
        scores = _evaluate_slice(items, None)
        del scores["distance_and_margin"]
        return scores
    return {
        "distance_threshold_exclusive": DISPLAY_DISTANCE,
        "overall": summarize(probes),
        "slices": {label: summarize([p for p in probes if label in p.slices])
                   for label in SLICES if any(label in p.slices for p in probes)},
    }


def evaluate(packet, human_verified=False):
    calibration, holdout = _validate(packet, human_verified)
    margin = _select_margin(calibration)
    return {
        "schema": SCHEMA,
        "evidence": "approved_offline_scores" if human_verified else "synthetic_scores_only",
        "distance_threshold_exclusive": DISPLAY_DISTANCE,
        "margin_fit_calibration_probes": len(calibration),
        "margin_threshold_inclusive": margin,
        "candidate_policy_enabled_in_replay": margin is not None,
        "holdout": _evaluate_slice(holdout, margin),
        "correctness_calibration_on_holdout": {
            "distance_only": _calibration_metrics(calibration, holdout, None),
            "distance_and_margin": _calibration_metrics(calibration, holdout, margin),
        },
        "slices": {flag: _evaluate_slice([probe for probe in holdout if flag in probe.slices], margin) for flag in SLICES},
    }


def synthetic_packet():
    """Build independently specified scenarios for tuning and measurement."""
    calibration_gallery = {
        "a": "branch-1", "b": "branch-1", "c": "branch-2", "d": "branch-3",
        "e": "branch-3", "f": "branch-4", "g": "branch-5",
    }
    holdout_gallery = {
        "h": "branch-6", "i": "branch-7", "j": "branch-8", "k": "branch-7",
        "l": "branch-8", "m": "branch-9", "n": "branch-10",
    }
    # New cases have different score geometry, candidate counts and failure patterns.
    # In particular, ties, empty/one-result searches and the rank-six mate are held out.
    calibration_cases = [
        ("a", "branch-1", ("old_scan",), [("a", .69), ("f", 1.18)]),
        ("d", "branch-3", ("blur",), [("d", 1.01), ("b", 1.13), ("e", 1.31)]),
        ("c", "branch-2", ("tiny",), [("c", .82), ("g", 1.03)]),
        ("f", "branch-4", ("tail",), [("f", 1.19), ("c", 1.37)]),
        ("b", "branch-1", ("similar_relative",), [("a", .79), ("b", .86), ("f", 1.22)]),
        ("e", "branch-3", ("dense_group",), [("c", .68), ("g", .96), ("e", 1.06)]),
        ("g", "branch-5", ("damaged",), [("d", 1.22), ("e", 1.24), ("f", 1.27), ("g", 1.38)]),
        ("u", "branch-3", ("similar_relative",), [("e", .89), ("d", .96)]),
        ("v", "branch-11", ("old_scan",), [("d", 1.34), ("f", 1.50)]),
        ("w", "branch-12", ("different_decades",), [("g", 1.24), ("c", 1.32), ("d", 1.51)]),
        ("c", "branch-2", ("age_gap_20_plus", "different_decades"), [("c", .91), ("b", 1.09)]),
    ]
    holdout_cases = [
        ("h", "branch-6", ("old_scan",), [("h", .735), ("m", 1.185), ("k", 1.425)]),
        ("i", "branch-7", ("similar_relative", "dense_group"), [("k", .875), ("i", .875), ("h", 1.225)]),
        ("j", "branch-8", ("blur", "damaged"), [("j", .945), ("h", .995), ("n", 1.205), ("m", 1.445)]),
        ("k", "branch-7", ("age_gap_20_plus", "different_decades"), [("m", .895), ("j", 1.155), ("k", 1.235)]),
        ("l", "branch-8", ("tiny", "different_decades"), [("l", 1.315), ("j", 1.605), ("n", 1.735)]),
        ("m", "branch-9", ("damaged", "tail"), [("k", 1.095), ("h", 1.145), ("n", 1.415), ("i", 1.545), ("j", 1.695)]),
        ("i", "branch-7", ("tiny", "dense_group"), []),
        ("n", "branch-10", ("age_gap_20_plus", "tail"),
         [("l", 1.175), ("m", 1.355), ("k", 1.485), ("i", 1.515), ("h", 1.615), ("n", 1.635)]),
        ("j", "branch-8", ("old_scan", "dense_group"), [("j", .785), ("i", 1.025), ("h", 1.305)]),
        ("m", "branch-9", ("age_gap_20_plus",), [("m", 1.205), ("l", 1.405)]),
        ("l", "branch-8", ("blur",), [("l", 1.075)]),
        ("x", "branch-7", ("similar_relative",), [("i", .835), ("k", .905)]),
        ("y", "branch-13", ("old_scan",), [("l", .765), ("m", 1.085)]),
        ("z", "branch-14", ("different_decades",), [("h", 1.30), ("j", 1.335)]),
        ("y", "branch-13", ("blur",), [("m", 1.365), ("k", 1.465)]),
        ("z", "branch-14", ("damaged", "tiny"), []),
        ("s", "branch-15", ("dense_group",), [("h", .915), ("k", .925), ("l", 1.115)]),
    ]

    def block(split, gallery, cases):
        def subject(label):
            return f"{split}-{label}"

        def source(label, family, capture):
            capture = f"{split}-{capture}"
            return {
                "subject": subject(label), "family_group": family, "capture_group": capture,
                "sha256": hashlib.sha256(capture.encode()).hexdigest(),
            }

        return {
            "gallery": [source(label, family, f"gallery-{label}") for label, family in gallery.items()],
            "probes": [
                {**source(label, family, f"probe-{index}"), "truth": "mated" if label in gallery else "mate_absent",
                 "slices": list(slices), "ranked": [[subject(candidate), distance] for candidate, distance in ranked]}
                for index, (label, family, slices, ranked) in enumerate(cases)
            ],
        }

    return {
        "schema": SCHEMA, "score_space": "best-linkage-euclidean",
        "splits": {"calibration": block("calibration", calibration_gallery, calibration_cases),
                   "holdout": block("holdout", holdout_gallery, holdout_cases)},
    }


def _load_approved_scores(path, approved_sha256):
    if not approved_sha256 or not re.fullmatch(r"[0-9a-f]{64}", approved_sha256):
        raise ValueError("Approved scores require their independently approved SHA-256.")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != approved_sha256:
        raise ValueError("Score bytes differ from the approved SHA-256.")
    return json.loads(payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-scores", type=Path, help="Independent, local human-verified score packet")
    parser.add_argument("--approved-sha256", help="Score packet hash recorded in its external approval")
    args = parser.parse_args(argv)
    if bool(args.approved_scores) != bool(args.approved_sha256):
        parser.error("Provide both the approved score packet and its approved SHA-256.")
    try:
        human_verified = args.approved_scores is not None
        packet = (
            _load_approved_scores(args.approved_scores, args.approved_sha256)
            if human_verified else synthetic_packet()
        )
        report = evaluate(packet, human_verified=human_verified)
    except (OSError, json.JSONDecodeError, UnicodeError, KeyError, TypeError, AttributeError):
        parser.error("Could not read a valid review-retrieval score packet.")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
