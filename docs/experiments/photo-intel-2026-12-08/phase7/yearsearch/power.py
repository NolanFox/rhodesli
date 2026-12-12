"""Planning distributions using predictor overlap only. No reader inputs."""
from collections import defaultdict
import json
import random
from math import comb
from pathlib import Path
import sys


def layout_key(row):
    return -row["layout"], row["sha"], row["name"]


def arms(groups):
    rng = random.Random(2026122805)
    for group in groups:
        nominees = [r["key"] for r in group if r["years"]]
        if not nominees:
            continue
        n = len(nominees)
        layout = [r["key"] for r in sorted(group, key=layout_key)[:n]]
        blind = [r["key"] for r in rng.sample(sorted(group, key=lambda r: r["sha"]), n)]
        yield dict(gemini=sorted(nominees), layout=layout, blind=blind)


def allocations(groups):
    result = []
    for group in groups:
        nominations = {row["key"] for row in group if row["years"]}
        if not nominations:
            continue
        comparison = {row["key"] for row in sorted(group, key=layout_key)[:len(nominations)]}
        result.append((len(nominations), len(nominations & comparison)))
    return result


def binomial(n, p):
    return [comb(n, i)*p**i*(1-p)**(n-i) for i in range(n+1)]


def probability(sizes, p, q, margin=5, min_wins=2):
    """Exact probability of a net gain and source replication under assumed independent hits."""
    states = {(0, 0): 1.0}
    for n in sizes:
        deltas = defaultdict(float)
        for i, a in enumerate(binomial(n, p)):
            for j, b in enumerate(binomial(n, q)):
                deltas[i-j] += a*b
        new = defaultdict(float)
        for (gain, wins), weight in states.items():
            for delta, chance in deltas.items():
                new[gain+delta, wins+(delta > 0)] += weight*chance
        states = new
    return sum(weight for (gain, wins), weight in states.items() if gain >= margin and wins >= min_wins)


def plan(groups, reference="layout"):
    contrasts = list(arms(groups))
    sizes = [len(set(g["gemini"]) - set(g[reference])) for g in contrasts]
    budget = sum(len(g["gemini"]) for g in contrasts)
    overlap = budget - sum(sizes)
    cases = []
    for p, q in ((.5, .3), (.6, .25), (.65, .2), (.75, .15)):
        cases.append(dict(nomination_only_rate=p, reference_only_rate=q, shared_rate=p,
                          expected_nominations=budget*p,
                          expected_reference=sum(sizes)*q+overlap*p,
                          assumed_probability=probability(sizes, p, q)))
    return dict(budget=budget, overlap=overlap, exclusive_per_arm=sum(sizes),
                differing_blocks=sum(n>0 for n in sizes), exclusive_sizes=sorted(sizes, reverse=True),
                scenarios=cases)


if __name__ == "__main__":
    groups = json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps({k: plan(groups, k) for k in ("blind", "layout")}, indent=2))
