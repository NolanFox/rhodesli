"""Shadow identity suggestions with calibrated confidence bands (offline, experimental).

Measured on the AD-253 benchmark (photo-intel 2026-12-08):
- production surfaces only the best identity, but 8 of 15 misses had the true
  identity at rank 2-5, so the runner-up is shown when the margin is small;
- the Tier-2 cutoff (1.30) gave every unknown probe a suggestion, while 1.14 held
  false suggestions near 5% at 96.8% correct identification, so suggestions are
  banded rather than presented uniformly;
- galleries are human anchors only (model candidates are not evidence).

Pure functions over arrays; nothing here writes identities, anchors or the DB.
The app does not import this module; outputs are proposals for review (AD-215).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Bands:
    strong: float = 0.85  # AD-179 Tier 1
    plausible: float = 1.14  # benchmark open-set threshold at FPIR 5% (63 probes; re-measure)
    weak: float = 1.30  # AD-183 Tier 2

    def label(self, distance: float) -> str:
        if distance < self.strong:
            return "strong"
        if distance < self.plausible:
            return "plausible"
        if distance < self.weak:
            return "weak"
        return "none"


def identity_distances(query: np.ndarray, emb: np.ndarray, labels: np.ndarray, rows: np.ndarray) -> list[tuple[str, float]]:
    """Best-linkage (min) Euclidean distance per identity over ``rows``; ascending."""
    d = np.linalg.norm(emb[rows] - query, axis=1)
    labs = labels[rows]
    out = [(str(i), float(d[labs == i].min())) for i in np.unique(labs)]
    return sorted(out, key=lambda kv: kv[1])


def suggest(
    query: np.ndarray,
    emb: np.ndarray,
    labels: np.ndarray,
    gallery_rows: np.ndarray,
    *,
    exclude_rows: np.ndarray | None = None,
    top_k: int = 2,
    ambiguity_margin: float = 0.05,
    bands: Bands = Bands(),
) -> dict:
    """Best identity, plus the runner-up only when it is within ``ambiguity_margin``.
    Never more than two cards: a distant third is noise, not a close call."""
    rows = gallery_rows if exclude_rows is None else np.setdiff1d(gallery_rows, exclude_rows)
    ranked = identity_distances(query, emb, labels, rows)
    top = [{"identity_id": i, "distance": round(d, 4), "band": bands.label(d)} for i, d in ranked[:top_k]]
    shown = [t for t in top if t["band"] != "none"]
    ambiguous = len(ranked) > 1 and (ranked[1][1] - ranked[0][1]) < ambiguity_margin and bands.label(ranked[1][1]) != "none"
    return {
        "best_band": top[0]["band"] if top else "none",
        "ambiguous": bool(ambiguous),
        # Show the runner-up only when the call is close; otherwise just the best.
        "proposals": shown[:2] if ambiguous else shown[:1],
        "all_ranked": top,
    }


def summarize(results: list[dict]) -> dict:
    n = len(results)
    if not n:
        return {"n": 0}
    count = lambda pred: sum(1 for r in results if pred(r))  # noqa: E731
    return {
        "n": n,
        "any_suggestion_under_tier2": count(lambda r: r["best_band"] != "none"),
        "strong": count(lambda r: r["best_band"] == "strong"),
        "plausible": count(lambda r: r["best_band"] == "plausible"),
        "weak_only": count(lambda r: r["best_band"] == "weak"),
        "ambiguous_with_runner_up": count(lambda r: r["ambiguous"]),
    }
