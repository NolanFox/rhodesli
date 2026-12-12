"""Pre-review matching from two full-source orders. No file or image access."""

from itertools import combinations, product
from pathlib import Path
from random import Random
import re
import warnings

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

RADIUS = 10
SETS = 54
MAX_NOISE = 1_000_000
COUNTER = re.compile(r"([0-9]{4})(?:_[A-Za-z])?\Z")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _counter(name):
    marker = COUNTER.search(Path(name).stem)
    _require(marker, "Missing counter")
    return int(marker.group(1))


def _ranks(frame, eligible, prior):
    source = {k: r["base"] for k, r in frame.items() if r["target"]}
    _require(len(source) == len(set(source.values())) == 636, "Changed source")
    _require(len({_counter(s) for s in source.values()}) == 636, "Counter tie")
    removed = set().union(*(set(values) for values in prior.values()))
    _require(len(eligible) == 321 and len(removed) == 105 and removed <= eligible.keys(), "Changed membership")
    keys = sorted(eligible.keys() - removed, key=lambda k: frame[k]["sha"])
    _require(len(keys) == len({frame[k]["component"] for k in keys}) == 4 * SETS, "Repeated component")
    _require(len({frame[k]["sha"] for k in keys}) == len(keys), "Repeated digest")
    _require(all(k in source and frame[k]["present"] and source[k] == eligible[k]["base"]
                 and frame[k]["sha"] == eligible[k]["sha"] for k in keys), "Inconsistent frame")
    orders = []
    for by in (source.get, lambda k: _counter(source[k])):
        rank = {k: i for i, k in enumerate(sorted(source, key=by))}
        orders.append([rank[k] for k in keys])
    return keys, *orders


def _candidates(ordinary, embedded, radius):
    # Tuples are (anchor, ordinary leaf, embedded leaf, common gap).
    groups = [{} for _ in ordinary]
    for a, b in combinations(range(len(ordinary)), 2):
        x, y = abs(ordinary[a] - ordinary[b]), abs(embedded[a] - embedded[b])
        if (x <= radius) == (y <= radius):
            continue
        for anchor, neighbor in ((a, b), (b, a)):
            groups[anchor].setdefault(min(x, y), ([], []))[int(y < x)].append(neighbor)
    return sorted((i, a, b, gap) for i, group in enumerate(groups)
                  for gap, arms in group.items() for a, b in product(*arms))


def _pack(triples, n, count):
    """Minimize total gap, then seeded integer cost. Certify a unique optimum."""
    _require(len(triples) >= count, "Insufficient triples")
    rng = Random(2026123201)
    scale = count * MAX_NOISE + 1
    costs = np.array([gap * scale + rng.randrange(MAX_NOISE + 1) for *_, gap in triples], dtype=np.int64)
    ids = [v for t in triples for v in t[:3]]
    incidence = coo_matrix((np.ones(len(ids)), (ids, np.repeat(np.arange(len(triples)), 3))),
                           shape=(n, len(triples))).tocsc()
    constraints = [LinearConstraint(incidence, 0, 1), LinearConstraint(np.ones(len(triples)), count, count)]

    def solve():
        with warnings.catch_warnings():
            # SciPy forwards this HiGHS option even on versions that warn about it.
            warnings.filterwarnings("ignore", message="Unrecognized options detected.*threads.*")
            result = milp(costs, integrality=1, bounds=Bounds(0, 1), constraints=constraints,
                          options={"threads": 1, "mip_rel_gap": 0.0})
        if result.status == 2:
            return None
        _require(result.status == 0 and result.mip_gap == 0, "Optimum not certified")
        chosen = np.rint(result.x).astype(np.int64)
        _require(chosen.sum() == count and np.all(incidence @ chosen <= 1), "Invalid packing")
        value = int(costs @ chosen)
        _require(abs(value - result.mip_dual_bound) < 0.5, "Integer bound mismatch")
        return chosen, value

    optimum = solve()
    _require(optimum is not None, "Infeasible packing")
    selected, value = optimum
    constraints.append(LinearConstraint(selected, 0, count - 1))
    alternative = solve()
    _require(alternative is None or alternative[1] > value, "Unresolved seeded tie")
    return [t for t, take in zip(triples, selected) if take]


def _assign(selected, ordinary, embedded, radius):
    """Randomized augmenting paths over one common shuffled order of spare scans."""
    anchors = sorted(t[0] for t in selected)
    spare = sorted(set(range(len(ordinary))) - {v for t in selected for v in t[:3]})
    _require(len(anchors) == len(spare), "Wrong number of spare scans")
    rng = Random(2026123202)
    rng.shuffle(anchors)
    rng.shuffle(spare)
    owner = {}

    def visit(a, seen):
        for d in spare:
            if d in seen or abs(ordinary[a] - ordinary[d]) <= radius or abs(embedded[a] - embedded[d]) <= radius:
                continue
            seen.add(d)
            if d not in owner or visit(owner[d], seen):
                owner[d] = a
                return True
        return False

    _require(all(visit(a, set()) for a in anchors), "No perfect distant assignment")
    return {anchor: d for d, anchor in owner.items()}


def match(frame, eligible, prior):
    """Return 54 four-scan sets in ascending anchor digest order."""
    keys, ordinary, embedded = _ranks(frame, eligible, prior)
    selected = _pack(_candidates(ordinary, embedded, RADIUS), len(keys), SETS)
    distant = _assign(selected, ordinary, embedded, RADIUS)
    return [dict(anchor=keys[a], ordinary=keys[o], embedded=keys[e], distant=keys[distant[a]], gap=gap)
            for a, o, e, gap in selected]
