"""Compare two fixed review lists with simple random review.

Run with Python and NumPy: python score_budget.py trial.json armA.json armB.json
The report contains only aggregates. No images or external services are used.
"""

from __future__ import annotations

import json
import math
import os
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np


PHOTOS = 180
BUDGET = 36
REPEATS = 12
REPLICATES = 10_000
SEED = 20261213
CODES = tuple(f"Z{i:03d}" for i in range(1, PHOTOS + REPEATS + 1))
TAGS = frozenset({
    "blur", "low-resolution", "grain/halftone", "damage over face",
    "exposure", "occlusion", "profile",
})


class InvalidInput(ValueError):
    """A validation failure with a fixed, non-identifying message."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidInput(message)


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def _number(value: object) -> float:
    _require(type(value) in (int, float), "Expected a number")
    try:
        number = float(value)
    except OverflowError:
        raise InvalidInput("Number out of range") from None
    _require(math.isfinite(number), "Nonfinite number")
    return number


def _read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as source:
        return json.load(
            source,
            object_pairs_hook=_unique_object,
            parse_float=lambda token: _number(float(token)),
            parse_constant=lambda token: _number(float(token)),
        )


@dataclass(frozen=True)
class Deck:
    laplacian: np.ndarray
    size: np.ndarray
    first: tuple[str, ...]  # In original photo order, independent of presentation.
    repeats: tuple[tuple[str, str], ...]


def _deck(trial: dict) -> Deck:
    _require(isinstance(trial, dict) and trial.keys() == {"rows", "codes", "counts"},
             "Invalid trial fields")
    counts = trial["counts"]
    _require(isinstance(counts, dict)
             and all(type(n) is int and n >= 0 for n in counts.values())
             and counts.get("eligible", 0) >= PHOTOS, "Invalid sampling counts")

    rows = trial["rows"]
    _require(isinstance(rows, list) and len(rows) == PHOTOS, "Invalid photo count")
    files = set()
    laplacian, sizes = [], []
    for row in rows:
        _require(isinstance(row, dict) and {"file", "bbox", "size", "L"} <= row.keys(),
                 "Missing photo fields")
        name = row["file"]
        _require(isinstance(name, str) and name.strip() and name not in {".", ".."}
                 and not any(c in name for c in ("/", "\\", "\0")), "Invalid photo key")
        _require(name not in files, "Duplicate photo key")
        files.add(name)

        box = row["bbox"]
        _require(isinstance(box, list) and len(box) == 4, "Invalid bounding box")
        left, top, right, bottom = map(_number, box)
        _require(right > left and bottom > top, "Nonpositive box dimensions")
        size = _number(row["size"])
        _require(size > 0 and size == math.sqrt((right - left) * (bottom - top)),
                 "Inconsistent native box size")
        score = _number(row["L"])
        _require(score >= 0, "Invalid Laplacian")
        sizes.append(size)
        laplacian.append(score)

    codes = trial["codes"]
    _require(isinstance(codes, dict) and codes.keys() == set(CODES), "Invalid deck codes")
    views = [[] for _ in rows]
    for code in CODES:
        index = codes[code]
        _require(type(index) is int and 0 <= index < PHOTOS, "Invalid photo index")
        views[index].append(code)
    _require(Counter(map(len, views)) == {1: PHOTOS - REPEATS, 2: REPEATS},
             "Invalid photo coverage or repeats")
    return Deck(np.array(laplacian), np.array(sizes),
                tuple(v[0] for v in views), tuple((v[0], v[1]) for v in views if len(v) == 2))


@dataclass(frozen=True)
class Reader:
    grades: np.ndarray
    grain: np.ndarray
    damage: np.ndarray
    within_one: int


def _reader(arm: dict, deck: Deck) -> Reader:
    _require(isinstance(arm, dict) and "ratings" in arm
             and arm.keys() <= {"ratings", "comments"}
             and isinstance(arm.get("comments", ""), str), "Invalid reader fields")
    ratings = arm["ratings"]
    _require(isinstance(ratings, dict) and ratings.keys() == set(CODES),
             "Incomplete or unexpected ratings")
    for entry in ratings.values():
        _require(isinstance(entry, dict) and entry.keys() == {"r", "tags"},
                 "Invalid rating fields")
        grade, tags = entry["r"], entry["tags"]
        _require(type(grade) is int and 1 <= grade <= 5, "Invalid grade")
        _require(isinstance(tags, list)
                 and all(isinstance(t, str) and t in TAGS for t in tags)
                 and len(set(tags)) == len(tags), "Invalid degradation tags")

    within_one = sum(abs(ratings[x]["r"] - ratings[y]["r"]) <= 1 for x, y in deck.repeats)
    first = [ratings[code] for code in deck.first]
    return Reader(
        np.array([item["r"] for item in first], dtype=np.int64),
        np.array(["grain/halftone" in item["tags"] for item in first]),
        np.array(["damage over face" in item["tags"] for item in first]),
        within_one,
    )


def _spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    """Pearson correlation of average ranks, with exact integer cross-products."""
    def centered_ranks(x):
        counts = np.bincount(x)
        # Twice the mean rank of each tied block, centered at twice the grand mean.
        return (2 * counts.cumsum() - counts - len(x))[x]

    x, y = centered_ranks(a), centered_ranks(b)
    denom = int(x @ x) * int(y @ y)
    return int(x @ y) / math.sqrt(denom) if denom else None


def _select(values: np.ndarray, draws: np.ndarray) -> np.ndarray:
    """Take the lowest scores in each draw, keeping every sampled copy eligible."""
    # The final lexsort key is primary. Ties use the original photo index even
    # when that photo is late in the resample or was presented late to a reader.
    positions = np.lexsort((draws, values[draws]), axis=1)[:, :BUDGET]
    return np.take_along_axis(draws, positions, axis=1)


def _random_chance(hard: int, hits: int) -> dict:
    """Hypergeometric equality and upper tail, conditional on the observed deck."""
    def ways(k):
        return math.comb(hard, k) * math.comb(PHOTOS - hard, BUDGET - k)

    total = math.comb(PHOTOS, BUDGET)
    tail = sum(ways(k) for k in range(hits, min(BUDGET, hard) + 1))
    return {"equal_l": ways(hits) / total, "at_least_l": tail / total}


def _counts(hard: np.ndarray, l_mask: np.ndarray, size_mask: np.ndarray) -> dict:
    n = int(hard.sum())
    l_hits = int((hard & l_mask).sum())
    size_hits = int((hard & size_mask).sum())
    return {
        "hard": n,
        "l_hits": l_hits,
        "l_misses": n - l_hits,
        "size_hits": size_hits,
        "size_misses": n - size_hits,
        "missed_by_both": int((hard & ~l_mask & ~size_mask).sum()),
        "l_misses_found_by_size": int((hard & ~l_mask & size_mask).sum()),
    }


def _contrast(differences: np.ndarray) -> dict:
    # Row zero is the estimate. Only the simulated draws enter the percentiles.
    bounds = np.percentile(differences[1:], [2.5, 97.5])
    return {"estimate_pp": float(differences[0]), "ci95_pp": bounds.tolist()}


def _result(hard: np.ndarray, draws: np.ndarray, l_picks: np.ndarray,
            size_picks: np.ndarray, l_mask: np.ndarray, size_mask: np.ndarray) -> dict:
    totals = hard[draws].sum(axis=1)
    l_hits = hard[l_picks].sum(axis=1)
    size_hits = hard[size_picks].sum(axis=1)
    n, left, small = int(totals[0]), int(l_hits[0]), int(size_hits[0])

    def against_random(hits):
        # Subtract counts on a common denominator before converting to points.
        return _contrast(100 * (PHOTOS * hits - BUDGET * totals) / (PHOTOS * BUDGET))

    return {
        **_counts(hard, l_mask, size_mask),
        "random_expected_hits": BUDGET * n / PHOTOS,
        "yield_pct": {"l": 100 * left / BUDGET, "size": 100 * small / BUDGET,
                      "random": 100 * n / PHOTOS},
        "fraction_of_hard_recovered": {"l": left / n if n else None,
                                       "size": small / n if n else None},
        "l_minus_random": against_random(l_hits),
        "size_minus_random": against_random(size_hits),
        "l_minus_size": _contrast(100 * (l_hits - size_hits) / BUDGET),
        "random_probability": _random_chance(n, left),
    }


def _decision(primary: dict, a: int, b: int, rho: float | None) -> dict:
    reasons = []
    if primary["hard"] < 10:
        reasons.append("too_few_hard")
    if a < 10:
        reasons.append("reader_a_repeats")
    if b < 10:
        reasons.append("reader_b_repeats")
    if rho is None or rho < 0.60:
        reasons.append("spearman_undefined" if rho is None else "spearman_low")

    contrast = primary["l_minus_random"]
    low, high = contrast["ci95_pp"]
    if reasons:
        verdict = "descriptive_only"
    elif contrast["estimate_pp"] >= 10 and low > 0:
        verdict = "support_further_validation"
    elif high < 10:
        verdict = "rule_out_target_for_sample"
    else:
        verdict = "inconclusive"
    return {
        "vs_random": verdict,
        "descriptive_reasons": reasons,
        "advantage_over_size": None if reasons else primary["l_minus_size"]["ci95_pp"][0] > 0,
    }


def _subgroups(deck: Deck, a: Reader, b: Reader, definitions: dict,
               l_mask: np.ndarray, size_mask: np.ndarray) -> dict:
    grain, damage = a.grain | b.grain, a.damage | b.damage
    groups = {
        "grade_gap_ge_2": np.abs(a.grades - b.grades) >= 2,
        "grain_either": grain,
        "damage_either": damage,
        "grain_or_damage_either": grain | damage,
        "grain_or_damage_a": a.grain | a.damage,
        "grain_or_damage_b": b.grain | b.damage,
        "size_lt_32": deck.size < 32,
    }
    # These groups overlap. Keep all diagnostics count-only, even for large groups.
    return {
        name: {
            "photos": int(group.sum()),
            "l_selected": int((group & l_mask).sum()),
            "size_selected": int((group & size_mask).sum()),
            "both_selected": int((group & l_mask & size_mask).sum()),
            **{key: _counts(group & hard, l_mask, size_mask)
               for key, hard in definitions.items()},
        }
        for name, group in groups.items()
    }


def score(trial: dict, arm_a: dict, arm_b: dict) -> dict:
    """Score a complete deck. Use the CLI to detect duplicate keys in JSON text."""
    deck = _deck(trial)
    a, b = _reader(arm_a, deck), _reader(arm_b, deck)
    rho = _spearman(a.grades, b.grades)
    definitions = {
        "mean_le_2": a.grades + b.grades <= 4,
        "reader_a_le_2": a.grades <= 2,
        "reader_b_le_2": b.grades <= 2,
        "both_le_2": (a.grades <= 2) & (b.grades <= 2),
    }

    # Share each sampled photo (both ratings, both metrics) across all contrasts.
    # Re-selection depends only on the metrics, so it is shared across definitions.
    draws = np.empty((REPLICATES + 1, PHOTOS), dtype=np.int64)
    draws[0] = np.arange(PHOTOS)
    draws[1:] = np.random.default_rng(SEED).integers(PHOTOS, size=(REPLICATES, PHOTOS))
    l_picks, size_picks = _select(deck.laplacian, draws), _select(deck.size, draws)
    l_mask, size_mask = np.zeros(PHOTOS, dtype=bool), np.zeros(PHOTOS, dtype=bool)
    l_mask[l_picks[0]] = True
    size_mask[size_picks[0]] = True
    results = {
        key: _result(hard, draws, l_picks, size_picks, l_mask, size_mask)
        for key, hard in definitions.items()
    }
    primary = results.pop("mean_le_2")
    return {
        "photos": PHOTOS,
        "budget": BUDGET,
        "both_selected": int((l_mask & size_mask).sum()),
        "bootstrap": {"replicates": REPLICATES, "seed": SEED, "unit": "photo",
                      "interval": "percentile_95_linear"},
        "agreement": {"spearman": rho, "repeats_per_reader": REPEATS,
                      "reader_a_within_one": a.within_one, "reader_b_within_one": b.within_one},
        "primary": primary,
        "secondary": results,
        "decision": _decision(primary, a.within_one, b.within_one, rho),
        "subgroups": _subgroups(deck, a, b, definitions, l_mask, size_mask),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Usage: python score_budget.py trial.json armA.json armB.json", file=sys.stderr)
        return 2
    trial, arm_a, arm_b = map(Path, argv)
    try:
        _require(not os.path.samefile(arm_a, arm_b), "Reader inputs must be separate files")
        report = score(_read_json(trial), _read_json(arm_a), _read_json(arm_b))
        payload = json.dumps(report, allow_nan=False, sort_keys=True)
    except InvalidInput as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError):
        print("Unreadable input or invalid JSON", file=sys.stderr)
        return 2
    print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
