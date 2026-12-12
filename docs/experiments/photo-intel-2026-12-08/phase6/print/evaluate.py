"""Score the frozen print decision without disclosing records.

Run with the private experiment directory, Sonnet JSON and Opus JSON.
An optional fourth argument supplies a complete independent sensitivity read.
Each vote file is an array of objects containing id and label.
"""

import itertools
import json
from pathlib import Path
import sys

import numpy as np

from decision import labels, locked
from frame import pair, read


def rate(num, den):
    if den == 0:
        return {"n": 0, "k": 0, "p": None, "wilson95": None}
    z = 1.959964
    p = num / den
    scale = 1 + z*z/den
    center = (p + z*z/(2*den)) / scale
    delta = z * (p*(1-p)/den + z*z/(4*den*den))**.5 / scale
    return dict(k=int(num), n=int(den), p=p, wilson95=[max(0., center-delta), min(1., center+delta)])


def agreement(ids, a, b):
    x, y = ([votes[i] == "SAME_PRINT" for i in ids] for votes in (a, b))
    n = len(ids)
    count = sum(u == v for u, v in zip(x, y))
    expected = sum(x)*sum(y) + (n-sum(x))*(n-sum(y))
    kappa = (count*n-expected)/(n*n-expected) if expected < n*n else None
    return dict(n=n, binary_agree=count, binary_kappa=kappa,
                four_way_disagree=sum(a[i] != b[i] for i in ids))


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


def boot(rows, flags):
    """Resample clusters, never divide by zero in an empty predicted set."""
    groups = sorted({r["component"] for r in rows})
    matrix = []
    for g in groups:
        subset = [r for r in rows if r["component"] == g]
        yes = [r for r in subset if r[flags]]
        matrix.append([sum(r["truth"] for r in yes), len(yes), sum(r["truth"] for r in subset), len(subset)])
    rng = np.random.Generator(np.random.PCG64(20261218))
    draws = rng.integers(0, len(groups), size=(10_000, len(groups)))
    tp, kept, baseline, n = np.asarray(matrix)[draws].sum(axis=1).T
    ok = kept > 0
    p = tp[ok] / kept[ok]
    delta = p - baseline[ok] / n[ok]
    interval = lambda v: np.quantile(v, [.025, .975]).tolist() if v.size else None
    return dict(components=len(groups), undefined=int((~ok).sum()), precision95=interval(p),
                difference_vs_m2_95=interval(delta))


def counts(rows, method):
    kept = [r for r in rows if r[method]]
    tp = sum(r["truth"] for r in kept)
    return dict(precision=rate(tp, len(kept)), recovery=rate(tp, sum(r["truth"] for r in rows)),
                withheld=len(rows)-len(kept))


def verdict(precision, recovery, disjoint, syn, random, random_truth):
    insufficient = precision["n"] < 15 or disjoint["n"] < 10 or not recovery["n"]
    failures = []
    if precision["n"] >= 15:
        if precision["wilson95"][0] < .80:
            failures.append("precision_bound")
        if precision["k"] < 3:
            failures.append("yield")
    if recovery["n"] and recovery["p"] < .75:
        failures.append("recovery")
    if disjoint["n"] >= 10 and disjoint["p"] < .80:
        failures.append("endpoint_disjoint_precision")
    if syn < 135:
        failures.append("synthetic_recall")
    if random:
        failures.append("random_flags")
    if random_truth:
        failures.append("random_consensus")
    decision = "REJECT" if failures else "UNDERPOWERED" if insufficient else "ADOPT"
    return dict(decision=decision, failed=failures, insufficient=insufficient)


def evaluate(out, sonnet, opus, gemini=None):
    threshold = locked(out)
    key = read(out / "key.json")
    ids = {k["id"] for k in key}
    held = {pair(k): k["id"] for k in key if k["group"] == "held"}
    groups = {g: [r["id"] for r in key if r["group"] == g] for g in ("held", "close", "random")}
    if (len(ids), len(key), len(held), *map(len, groups.values())) != (90, 90, 74, 74, 6, 10):
        raise ValueError("Incomplete packet key")
    dev = {pair(r) for r in read(out / "development.json")}
    edges = {pair(r) for r in read(out / "retrieval.json")["real"]}
    predictions = read(out / "held.json")
    if len(edges) != 134 or len(dev) != 60 or dev | held.keys() != edges:
        raise ValueError("Invalid split")
    if len(predictions) != 74 or {pair(r) for r in predictions} != held.keys():
        raise ValueError("Invalid prediction coverage")
    dev_nodes = set(itertools.chain.from_iterable(dev))
    graph = components(sorted(edges))
    touched = {graph[x] for x in dev_nodes}
    votes = {k: labels(read(path), ids) for k, path in
             (("sonnet", sonnet), ("opus", opus), ("gemini", gemini)) if path is not None}
    yes = {i: votes["sonnet"][i] == votes["opus"][i] == "SAME_PRINT" for i in ids}
    checks = read(out / "control_summary.json")
    rows = []
    for r in predictions:
        a, b = pair(r)
        i = held[(a, b)]
        rows.append(dict(truth=yes[i], m2=r["m2"], m3=r["m3"], dense=r["score"] >= threshold,
                         component=graph[a], fresh=not ({a, b} & dev_nodes), isolated=graph[a] not in touched,
                         majority=sum(v[i] == "SAME_PRINT" for v in votes.values()) >= 2))
    fresh = [r for r in rows if r["fresh"]]
    isolated = [r for r in rows if r["isolated"]]
    if (len(fresh), len(isolated)) != (38, 36):
        raise ValueError("Changed overlap structure")
    control_truth = {k: sum(yes[i] for i in v) for k, v in groups.items()}
    result = dict(threshold=threshold, consensus=control_truth,
                  agreement={a+"_"+b: {k: agreement(v, votes[a], votes[b]) for k, v in
                              {"all": sorted(ids), **groups}.items()} for a, b in itertools.combinations(votes, 2)})
    for method in ("m2", "m3", "dense"):
        main = counts(rows, method)
        disjoint = counts(fresh, method)
        syn, random = (checks[k][method] for k in ("synthetic", "random"))
        result[method] = dict(**main, endpoint_disjoint=disjoint, component_disjoint=counts(isolated, method),
                              synthetic=rate(syn, 150), random=rate(random, 3000), bootstrap=boot(rows, method),
                              **verdict(main["precision"], main["recovery"], disjoint["precision"],
                                        syn, random, control_truth["random"]))
        if len(votes) == 3:
            alt = [dict(r, truth=r["majority"]) for r in rows]
            result[method]["secondary_majority"] = counts(alt, method)
    return result


if __name__ == "__main__":
    print(json.dumps(evaluate(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
