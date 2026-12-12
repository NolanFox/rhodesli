"""Exploratory same-sitting rankings on the original development scores only.

Run with the private Phase 5 directory and the saved development JSON.
Emit aggregate JSON only. The private design was specified before calculation.
A later freeze cannot turn known development outcomes into a blind test.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

PROTOCOL = "c6ef219f528a80bce58a9d7928c361c2a31cf60a72700c11ac42f0ec7812c5d6"
SEED = 2026122405
DRAWS = 10_000
MEASURES = ("inliers", "score", "support")
LABELS = {"SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def edge(row):
    a, b = row["a"], row["b"]
    if any(not isinstance(x, str) or not x for x in (a, b)) or a == b:
        raise ValueError("Invalid comparison")
    return tuple(sorted((a, b)))


def unique(rows):
    result = {edge(r): r for r in rows}
    if len(result) != len(rows):
        raise ValueError("Repeated file pair")
    return result


def votes(rows, ids):
    by_id = {r["id"]: r["label"] for r in rows}
    if len(rows) != len(by_id) or by_id.keys() != ids or not set(by_id.values()) <= LABELS:
        raise ValueError("Invalid primary reading")
    return by_id


def components(edges):
    parent = {}

    def root(x):
        while x != parent.setdefault(x, x):
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        parent[root(a)] = root(b)
    return {x: root(x) for x in parent}


def sample(key, first, second, flags, scores):
    """Join by unordered pair, then check the direction used for measurement."""
    ids = {r["id"] for r in key}
    if len(ids) != 80 or len(key) != 80 or len(flags) != 134:
        raise ValueError("Unexpected source inventory")
    left, right = votes(first, ids), votes(second, ids)
    candidates = {k: r for k, r in unique(key).items() if r["group"] == "cand"}
    observed, records = unique(flags), unique(scores)
    if len(records) != 60 or records.keys() != candidates.keys() or not records.keys() <= observed.keys():
        raise ValueError("Development frame mismatch")
    if any(r["m2"] is not True or r["b0"] is not False for r in flags):
        raise ValueError("Expected nonidentical geometric flags")
    graph = components(observed)
    groups, eligible, exclusions = {}, [], Counter()
    for k, r in records.items():
        flag = observed[k]
        n = r["inliers"]
        if (r["m2"] is not True or r["a"] != flag["a"] or type(n) not in (int, float)
                or not np.isfinite(n) or n < 40 or n != int(n)
                or n != flag["inliers"] or n != candidates[k]["inliers"]):
            raise ValueError("Changed fit or direction")
        if any(type(r[m]) not in (int, float) or not 0 <= r[m] <= 1 for m in ("score", "support")):
            raise ValueError("Invalid development measure")
        i = candidates[k]["id"]
        if left[i] != right[i]:
            exclusions["disagreement"] += 1
        elif left[i] in ("SAME_PRINT", "UNSURE"):
            exclusions[left[i]] += 1
        else:
            group = groups.setdefault(graph[r["a"]], len(groups))
            eligible.append((group, left[i] == "SAME_SITTING", n, r["score"], r["support"]))
    if Counter(x[1] for x in eligible) != {True: 10, False: 7}:
        raise ValueError("Unexpected eligible class counts")
    return eligible, dict(exclusions)


def rank_counts(values, pos, neg):
    """One positive and one negative comparison define a ranking trial."""
    diff = values[pos, None] - values[neg]
    return (diff > 0).astype(float) + 0.5 * (diff == 0)


def interval(draws):
    return np.quantile(draws, [.025, .975], method="linear").tolist() if len(draws) else None


def summarize(rows):
    cluster, positive, *scores = map(np.asarray, zip(*rows))
    pos, neg = np.flatnonzero(positive), np.flatnonzero(~positive)
    if not len(pos) or not len(neg):
        raise ValueError("Both classes required")
    sizes = np.bincount(cluster)
    n = len(sizes)
    if min(sizes) < 1:
        raise ValueError("Expected contiguous component indices")
    cp, cn = len(set(cluster[pos])), len(set(cluster[neg]))
    rng = np.random.Generator(np.random.PCG64(SEED))
    chosen = rng.integers(0, n, size=(DRAWS, n))
    multiplicity = np.zeros((DRAWS, n), dtype=int)
    np.add.at(multiplicity, (np.arange(DRAWS)[:, None], chosen), 1)
    omissions = 1 - np.eye(n, dtype=int)

    def weights(counts):
        # Repeated components contribute repeated observations on both sides.
        w = counts[:, cluster[pos], None] * counts[:, None, cluster[neg]]
        totals = w.sum(axis=(1, 2))
        ok = totals > 0
        return w[ok], totals[ok]

    boot, boot_n = weights(multiplicity)
    leave, leave_n = weights(omissions)
    estimates = {}
    for name, values in zip(MEASURES, scores, strict=True):
        trial = rank_counts(values, pos, neg)
        point = float(trial.mean())
        draws = (boot * trial).sum(axis=(1, 2)) / boot_n
        deleted = (leave * trial).sum(axis=(1, 2)) / leave_n
        if name == "inliers":
            baseline, reference = point, draws
        estimates[name] = {
            "wins": int((trial == 1).sum()), "ties": int((trial == .5).sum()),
            "losses": int((trial == 0).sum()), "auroc": point, "component95": interval(draws),
            "change_from_inliers": point - baseline, "paired_change95": interval(draws - reference),
            "omit_one_range": [float(deleted.min()), float(deleted.max())] if len(deleted) else None,
        }
    # Use integer half-wins at the two inclusive planning boundaries.
    points = {k: 2 * v["wins"] + v["ties"] for k, v in estimates.items()}
    available = 2 * len(pos) * len(neg)
    priority = (10 * points["score"] >= 7 * available
                and 20 * (points["score"] - points["inliers"]) >= available)
    return {
        "positive": len(pos), "negative": len(neg), "ranking_trials": len(pos) * len(neg),
        "components": n, "positive_components": cp, "negative_components": cn,
        "largest_eligible_block": int(sizes.max()), "valid_draws": len(boot),
        "undefined_draws": DRAWS - len(boot), "invalid_omissions": n - len(leave),
        "sparse_uncertainty": len(boot) < 9500 or min(cp, cn) < 5,
        "estimates": estimates,
        "prioritize_fresh_study": priority,
    }


def run(prior, development):
    if sha256(Path(__file__).with_name("PROTOCOL.md").read_bytes()).hexdigest() != PROTOCOL:
        raise ValueError("Protocol differs from the frozen design")
    rows, exclusions = sample(
        read(prior / "sheets_key.json"), read(prior / "reader_sonnet.json"),
        read(prior / "reader_opus.json"), read(prior / "run1/m2_pairs.json"), read(development),
    )
    return {
        "scope": "Exploratory development only. No independent validation or adoption decision.",
        "protocol_sha256": PROTOCOL, "seed": SEED, "draws": DRAWS,
        "direction": "Higher ranks toward two SAME_SITTING votes. Exact ties earn half credit.",
        "measures": {"inliers": "geometric baseline", "score": "dense tile agreement, primary",
                     "support": "whole-image overlap, secondary"},
        "excluded_controls": 20, "development_pairs": 60, "excluded_development": exclusions,
        **summarize(rows),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("development", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.prior, args.development), indent=2, allow_nan=False))
