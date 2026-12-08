"""Exposure-separated identity benchmark for historical photographs.

Why this exists (photo-intel campaign, 2026-12-08): the PRD-038 shadow evaluation
reported 99.17% top-1 on a subset that (a) dropped every query whose true
identity was not already in the baseline top-5, (b) counted model-proposed
candidate faces as ground truth, and (c) never separated duplicate exposures
(rescans, crops and reprints of one original), so a query could be "matched" to
a copy of itself. This module measures the matcher without those shortcuts.

Protocol (all functions are pure; loaders live in the runner script):
- Ground truth = human anchor faces of CONFIRMED, non-merged identities only.
- Faces are grouped into exposure groups (same photo, identical file hash, or a
  near-duplicate face crop). A query never sees gallery faces from its own
  exposure group, and pairs inside one group are never counted as evidence.
- Closed-set identification runs over the FULL gallery of confirmed
  identities, so misses are counted instead of filtered out.
- Open-set probes are anchors of identities with a single exposure group; their
  identity is absent from the gallery, so any suggestion is a false positive.
- Uncertainty = identity-level (cluster) bootstrap.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

import numpy as np

TIER_1 = 0.85  # AD-179 auto-candidate threshold
TIER_2 = 1.30  # AD-183 discovery threshold


# ---------------------------------------------------------------- exposure groups
class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def crop_correlation(crops_gray: np.ndarray, i: int, j: int) -> float:
    a = crops_gray[i].astype(np.float32).ravel()
    b = crops_gray[j].astype(np.float32).ravel()
    a -= a.mean()
    b -= b.mean()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b / denom) if denom > 0 else 0.0


def build_exposure_groups(
    photo_keys: list[str],
    emb: np.ndarray,
    *,
    duplicate_photo_sets: Iterable[Iterable[str]] = (),
    crops_gray: np.ndarray | None = None,
    candidate_mask: np.ndarray | None = None,
    emb_cos_alone: float = 0.97,
    emb_cos_joint: float = 0.85,
    crop_corr_joint: float = 0.90,
) -> tuple[np.ndarray, list[tuple[int, int, str]]]:
    """Group face rows that come from one physical exposure.

    Rows sharing a photo key always form one group (faces in one photo share a
    capture event). Photos listed together in ``duplicate_photo_sets`` (identical
    file hashes) merge. Two faces in different photos merge when their embeddings
    are near-identical (cos >= ``emb_cos_alone``) or when they are close
    (cos >= ``emb_cos_joint``) AND their aligned crops are pixel-correlated
    (>= ``crop_corr_joint``), the signature of a rescan or reprint.

    ``candidate_mask`` limits the face-level near-duplicate search to rows of
    interest (e.g. labeled anchors) to keep it O(m^2) on a small m.
    Returns (group_id per row, list of (i, j, reason) duplicate links).
    """
    n = len(photo_keys)
    uf = UnionFind(n)
    first_by_photo: dict[str, int] = {}
    for i, key in enumerate(photo_keys):
        if key in first_by_photo:
            uf.union(first_by_photo[key], i)
        else:
            first_by_photo[key] = i
    for dup_set in duplicate_photo_sets:
        members = [first_by_photo[p] for p in dup_set if p in first_by_photo]
        for m in members[1:]:
            uf.union(members[0], m)

    links: list[tuple[int, int, str]] = []
    rows = np.arange(n) if candidate_mask is None else np.where(candidate_mask)[0]
    if len(rows) > 1:
        sub = emb[rows]
        sims = sub @ sub.T
        iu, ju = np.triu_indices(len(rows), k=1)
        sel = sims[iu, ju] >= emb_cos_joint
        for a, b in zip(iu[sel], ju[sel]):
            i, j = int(rows[a]), int(rows[b])
            if photo_keys[i] == photo_keys[j]:
                continue
            cos = float(sims[a, b])
            if cos >= emb_cos_alone:
                links.append((i, j, f"emb_cos={cos:.3f}"))
                uf.union(i, j)
            elif crops_gray is not None:
                corr = crop_correlation(crops_gray, i, j)
                if corr >= crop_corr_joint:
                    links.append((i, j, f"emb_cos={cos:.3f},crop_corr={corr:.3f}"))
                    uf.union(i, j)
    groups = np.array([uf.find(i) for i in range(n)])
    return groups, links


# ---------------------------------------------------------------- scoring
Aggregator = Callable[[np.ndarray], float]


def agg_min(d: np.ndarray) -> float:
    """Production best-linkage (AD-001): distance to the closest anchor."""
    return float(d.min())


def make_agg_softmin(temperature: float) -> Aggregator:
    def agg(d: np.ndarray) -> float:
        if len(d) == 1:
            return float(d[0])
        w = np.exp(-(d - d.min()) / temperature)
        return float((w * d).sum() / w.sum())

    agg.__name__ = f"softmin_t{temperature}"
    return agg


@dataclass
class QueryResult:
    query: int
    identity: str
    true_rank: int | None  # 1-based rank of the true identity; None if not in gallery
    best_identity: str | None
    best_distance: float
    true_distance: float | None
    second_distance: float


@dataclass
class Benchmark:
    emb: np.ndarray  # (n, d) L2-normalised
    labels: np.ndarray  # identity id per row ("" = unlabeled)
    groups: np.ndarray  # exposure group per row
    gallery_rows: np.ndarray  # rows eligible as gallery (labeled anchors)
    aggregator: Aggregator = agg_min
    dist: np.ndarray | None = None  # optional precomputed (n, n) score matrix, lower = closer
    weights: np.ndarray | None = None  # per-row quality weights for prototype mode
    prototype: bool = False  # score = distance to quality-weighted identity prototype

    def query(
        self, q: int, *, drop_identity: str | None = None, vector: np.ndarray | None = None,
        exclude_rows: np.ndarray | None = None,
    ) -> QueryResult:
        """Score row ``q`` (or a substitute ``vector`` for row q, e.g. a degraded
        re-embedding) against the gallery, excluding q's exposure group and any
        ``exclude_rows`` (used by the age-gap holdout)."""
        g = self.gallery_rows
        g = g[(self.groups[g] != self.groups[q]) & (g != q)]
        if exclude_rows is not None and len(exclude_rows):
            g = np.setdiff1d(g, exclude_rows, assume_unique=False)
        if drop_identity is not None:
            g = g[self.labels[g] != drop_identity]
        labs = self.labels[g]
        per_identity: dict[str, float] = {}
        if self.prototype:
            w = self.weights if self.weights is not None else np.ones(len(self.emb))
            for ident in np.unique(labs):
                rows = g[labs == ident]
                proto = (w[rows, None] * self.emb[rows]).sum(axis=0)
                proto /= max(np.linalg.norm(proto), 1e-8)
                per_identity[str(ident)] = float(np.linalg.norm(proto - (self.emb[q] if vector is None else vector)))
        else:
            if vector is not None:
                d = np.linalg.norm(self.emb[g] - vector, axis=1)
            elif self.dist is not None:
                d = self.dist[q, g]
            else:
                d = np.linalg.norm(self.emb[g] - self.emb[q], axis=1)
            for ident in np.unique(labs):
                per_identity[str(ident)] = self.aggregator(d[labs == ident])
        ranked = sorted(per_identity.items(), key=lambda kv: kv[1])
        true_id = str(self.labels[q])
        true_rank = next((r for r, (k, _v) in enumerate(ranked, 1) if k == true_id), None)
        return QueryResult(
            query=q,
            identity=true_id,
            true_rank=true_rank,
            best_identity=ranked[0][0] if ranked else None,
            best_distance=ranked[0][1] if ranked else float("inf"),
            true_distance=per_identity.get(true_id),
            second_distance=ranked[1][1] if len(ranked) > 1 else float("inf"),
        )


def eligible_closed_set_queries(labels: np.ndarray, groups: np.ndarray, gallery_rows: np.ndarray) -> list[int]:
    """Anchor rows whose identity has at least one anchor in another exposure group."""
    out = []
    for q in gallery_rows:
        same = gallery_rows[(labels[gallery_rows] == labels[q]) & (groups[gallery_rows] != groups[q])]
        if len(same):
            out.append(int(q))
    return out


def open_set_probes(labels: np.ndarray, groups: np.ndarray, gallery_rows: np.ndarray) -> list[int]:
    """One anchor per identity whose anchors all sit in a single exposure group."""
    out = []
    for ident in np.unique(labels[gallery_rows]):
        rows = gallery_rows[labels[gallery_rows] == ident]
        if len(set(groups[rows].tolist())) == 1:
            out.append(int(rows[0]))
    return out


# ---------------------------------------------------------------- metrics
def closed_set_metrics(results: list[QueryResult]) -> dict:
    if not results:
        return {"n_queries": 0}
    ranks = np.array([r.true_rank or 10**6 for r in results])
    top1 = ranks == 1
    surfaced_t2 = np.array([r.true_rank == 1 and r.best_distance < TIER_2 for r in results])
    surfaced_t1 = np.array([r.true_rank == 1 and r.best_distance < TIER_1 for r in results])
    wrong_t2 = np.array([r.true_rank != 1 and r.best_distance < TIER_2 for r in results])
    wrong_t1 = np.array([r.true_rank != 1 and r.best_distance < TIER_1 for r in results])
    return {
        "n_queries": int(len(results)),
        "n_identities": int(len({r.identity for r in results})),
        "rank1": float(top1.mean()),
        "rank5": float((ranks <= 5).mean()),
        "mrr": float(np.mean(1.0 / ranks)),
        "correct_tier1": float(surfaced_t1.mean()),
        "correct_tier2": float(surfaced_t2.mean()),
        "wrong_tier1": float(wrong_t1.mean()),
        "wrong_tier2": float(wrong_t2.mean()),
    }


def open_set_metrics(results: list[QueryResult]) -> dict:
    if not results:
        return {"n_probes": 0}
    best = np.array([r.best_distance for r in results])
    return {
        "n_probes": int(len(results)),
        "false_suggestion_tier1": float((best < TIER_1).mean()),
        "false_suggestion_tier2": float((best < TIER_2).mean()),
        "best_distance_median": float(np.median(best)),
    }


def verification_pairs(labels: np.ndarray, groups: np.ndarray, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All cross-exposure pairs among labeled rows: (i, j, is_genuine)."""
    iu, ju = np.triu_indices(len(rows), k=1)
    i, j = rows[iu], rows[ju]
    keep = groups[i] != groups[j]
    i, j = i[keep], j[keep]
    return i, j, labels[i] == labels[j]


def tar_at_far(genuine: np.ndarray, impostor: np.ndarray, far: float) -> tuple[float, float]:
    """Similarity-score TAR at a fixed FAR. Returns (tar, threshold)."""
    if len(impostor) == 0 or len(genuine) == 0:
        return float("nan"), float("nan")
    thr = float(np.quantile(impostor, 1.0 - far))
    return float((genuine > thr).mean()), thr


def roc_auc(genuine: np.ndarray, impostor: np.ndarray) -> float:
    """Mann-Whitney AUC with tie-averaged ranks (all-tied input -> 0.5)."""
    from scipy.stats import rankdata

    scores = np.concatenate([genuine, impostor])
    ranks = rankdata(scores, method="average")
    n_pos, n_neg = len(genuine), len(impostor)
    return float((ranks[:n_pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def cluster_bootstrap(
    results: list[QueryResult], metric: Callable[[list[QueryResult]], float], *, n_boot: int = 1000, seed: int = 7
) -> tuple[float, float]:
    """95% CI by resampling identities (queries of one person move together)."""
    by_id: dict[str, list[QueryResult]] = {}
    for r in results:
        by_id.setdefault(r.identity, []).append(r)
    ids = list(by_id)
    if not ids:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(len(ids), size=len(ids), replace=True)
        sample = [r for k in pick for r in by_id[ids[k]]]
        vals.append(metric(sample))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def paired_bootstrap_delta(
    a: list[QueryResult], b: list[QueryResult], metric: Callable[[list[QueryResult]], float], *, n_boot: int = 1000, seed: int = 11
) -> dict:
    """CI on metric(b) - metric(a) for two conditions over the SAME queries."""
    assert [r.query for r in a] == [r.query for r in b], "conditions must share queries"
    by_id: dict[str, list[int]] = {}
    for k, r in enumerate(a):
        by_id.setdefault(r.identity, []).append(k)
    ids = list(by_id)
    rng = np.random.default_rng(seed)
    deltas = []
    for _ in range(n_boot):
        pick = rng.choice(len(ids), size=len(ids), replace=True)
        idx = [k for p in pick for k in by_id[ids[p]]]
        deltas.append(metric([b[k] for k in idx]) - metric([a[k] for k in idx]))
    return {
        "delta": float(metric(b) - metric(a)),
        "ci95": [float(np.percentile(deltas, 2.5)), float(np.percentile(deltas, 97.5))],
        "p_delta_le_0": float(np.mean(np.array(deltas) <= 0)),
    }


def rank1(results: list[QueryResult]) -> float:
    return float(np.mean([r.true_rank == 1 for r in results])) if results else float("nan")


def stable_split(identity_id: str, salt: str = "photo-intel-2026-12-08") -> str:
    """Pre-registered dev/test split by identity hash (no tuning on 'test')."""
    import hashlib

    h = hashlib.sha256(f"{salt}:{identity_id}".encode()).hexdigest()
    return "dev" if int(h[:8], 16) % 2 == 0 else "test"


_RUN_SALT: str | None = None


def anonymize(identity_id: str, salt: str | None = None) -> str:
    """Salted, truncated hash. The salt comes from RHODESLI_ANON_SALT or a random
    per-process value that is never written, so public receipts cannot be joined
    back to identity UUIDs that appear in live URLs."""
    import hashlib
    import os

    global _RUN_SALT
    if salt is None:
        if _RUN_SALT is None:
            _RUN_SALT = os.environ.get("RHODESLI_ANON_SALT") or os.urandom(16).hex()
        salt = _RUN_SALT
    return "P" + hashlib.sha256(f"{salt}:{identity_id}".encode()).hexdigest()[:8]


# ---------------------------------------------------------------- score transforms
def distance_matrix(emb: np.ndarray) -> np.ndarray:
    sims = np.clip(emb @ emb.T, -1.0, 1.0)
    return np.sqrt(np.clip(2.0 - 2.0 * sims, 0.0, None)).astype(np.float32)


def snorm_matrix(dist: np.ndarray, cohort_rows: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Symmetric score normalization (S-norm = mean of Z- and T-norm).

    Each row's impostor statistics come from an unlabeled cohort (faces never
    used as gallery), excluding rows in the same exposure group. T-norm alone is
    rank-preserving per query; the Z part re-weights gallery faces whose
    neighbourhoods are crowded (e.g. a dominant identity or a frequent era).
    Output is in z-units, lower = closer.
    """
    n = dist.shape[0]
    mu = np.zeros(n, dtype=np.float32)
    sd = np.ones(n, dtype=np.float32)
    for i in range(n):
        c = cohort_rows[groups[cohort_rows] != groups[i]]
        vals = dist[i, c]
        mu[i], sd[i] = vals.mean(), max(vals.std(), 1e-6)
    z = (dist - mu[None, :]) / sd[None, :]  # gallery-side (column) stats
    t = (dist - mu[:, None]) / sd[:, None]  # query-side (row) stats
    return (0.5 * (z + t)).astype(np.float32)


def k_reciprocal_matrix(dist: np.ndarray, groups: np.ndarray, *, k1: int = 20, k2: int = 6, lam: float = 0.3) -> np.ndarray:
    """Zhong et al. (CVPR 2017) k-reciprocal re-ranking over all faces.

    Distances inside one exposure group are masked before neighbour search so a
    rescan of the query cannot act as a bridge. Uses fixed literature defaults
    (k1=20, k2=6, lambda=0.3); nothing is tuned on the benchmark.
    """
    n = dist.shape[0]
    d = dist.astype(np.float32).copy()
    same = groups[:, None] == groups[None, :]
    d[same] = d.max() + 1.0
    np.fill_diagonal(d, 0.0)
    order = np.argsort(d, axis=1)
    V = np.zeros((n, n), dtype=np.float32)
    for i in range(n):
        fwd = order[i, : k1 + 1]
        recip = fwd[np.any(order[fwd, : k1 + 1] == i, axis=1)]
        expanded = list(recip)
        for c in recip:
            cf = order[c, : int(round(k1 / 2)) + 1]
            cr = cf[np.any(order[cf, : int(round(k1 / 2)) + 1] == c, axis=1)]
            if len(np.intersect1d(cr, recip)) > 2 / 3 * len(cr):
                expanded.extend(cr)
        expanded = np.unique(np.array(expanded, dtype=int))
        w = np.exp(-d[i, expanded])
        V[i, expanded] = w / w.sum()
    if k2 > 1:
        V = np.stack([V[order[i, :k2]].mean(axis=0) for i in range(n)])
    # Jaccard distance via min-sum
    jac = np.zeros((n, n), dtype=np.float32)
    for i in range(n):
        nz = np.where(V[i] > 0)[0]
        inter = np.minimum(V[i, nz][None, :], V[:, nz]).sum(axis=1)
        jac[i] = 1.0 - inter / (2.0 - inter)
    return ((1 - lam) * jac + lam * dist).astype(np.float32)


def dir_at_fpir(closed: list[QueryResult], opened: list[QueryResult], fpir: float) -> dict:
    """Open-set detection-and-identification rate at a fixed false-positive
    identification rate, with the threshold set from the unknown probes."""
    if not closed or not opened:
        return {"dir": float("nan"), "threshold": float("nan")}
    probe_best = np.sort([r.best_distance for r in opened])
    k = int(np.floor(fpir * len(probe_best)))
    thr = float(probe_best[k]) if k < len(probe_best) else float("inf")  # accept iff score < thr
    hits = [r.true_rank == 1 and r.best_distance < thr for r in closed]
    return {"dir": float(np.mean(hits)), "threshold": thr, "n_probes": len(opened), "achieved_fpir": float(np.mean(probe_best < thr))}


def age_gap_holdout_exclusions(
    q: int, labels: np.ndarray, groups: np.ndarray, gallery_rows: np.ndarray, years: np.ndarray, min_gap: float
) -> np.ndarray | None:
    """Rows of q's OWN identity to withhold so the match must bridge >= ``min_gap`` years.

    Decided per exposure/sitting group, not per face: a same-person group stays in the
    gallery only if every dated member is >= min_gap years from q and at least one member
    is dated. Copies of one sitting can carry inconsistent year estimates, so a per-face rule
    would leak a near-age sitting through its mis-dated copy. Other identities' galleries are
    untouched. Returns None when q is undated or no same-person group survives.
    """
    if not np.isfinite(years[q]):
        return None
    same = gallery_rows[(labels[gallery_rows] == labels[q]) & (groups[gallery_rows] != groups[q])]
    keep_groups = []
    for g in np.unique(groups[same]):
        member_years = years[same[groups[same] == g]]
        dated = member_years[np.isfinite(member_years)]
        if len(dated) and np.all(np.abs(dated - years[q]) >= min_gap):
            keep_groups.append(g)
    far = same[np.isin(groups[same], keep_groups)]
    if len(far) == 0:
        return None
    return np.setdiff1d(same, far)


def withheld_exposure_rows(groups: np.ndarray, q: int, withheld: np.ndarray) -> np.ndarray:
    """Every row (any identity) in q's own exposure group except q, plus every row in an
    exposure group that has a withheld member. Used to build bridge-free graphs."""
    bad_groups = np.union1d(groups[withheld], [groups[q]]) if len(withheld) else np.array([groups[q]])
    rows = np.where(np.isin(groups, bad_groups))[0]
    return rows[rows != q]
