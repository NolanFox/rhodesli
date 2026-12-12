"""Prepare eligibility and estimate feasibility without reference labels.

python selection.py PRIVATE FRAME EDGES YEAR_LISTS RAW ROUTE PRINT MISSES PAIRS
Pass only private membership keys as the last four arguments. Requires Python 3.11.
"""
import argparse
from hashlib import file_digest
import json
from math import comb, isfinite
from pathlib import Path
import random
import sys

from suffix import family, representatives, suffix

HERE = Path(__file__).resolve().parent
ARMS = ("suffix", "ink", "blind")
BUDGET = 40


def check(ok, message):
    if not ok:
        raise ValueError(message)


def guard(folder):
    folder = folder.resolve(strict=True)
    check(not any((d / ".git").exists() for d in (folder, *folder.parents)), "Private directory required")
    return folder


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf8") as out:
        json.dump(data, out, sort_keys=True, allow_nan=False, separators=(",", ":"))
        out.write("\n")


def blocked(frame, pairs, previous, prior_digests):
    """Propagate exclusions across bytes and edges, including unindexed bridges."""
    components = {row["component"] for row in frame.values()
                  if row["base"] in previous or row["sha"] in prior_digests}
    names = set(previous)
    while True:
        start = len(names), len(components)
        for edge in pairs:
            a, b = edge["a"], edge["b"]
            if a in names or b in names:
                names.update((a, b))
        components.update(r["component"] for r in frame.values() if r["base"] in names)
        names.update(r["base"] for r in frame.values() if r["component"] in components)
        if start == (len(names), len(components)):
            return components


def source(raw, name):
    path = raw / name
    check(path.parent == raw and path.is_file() and not path.is_symlink(), "Bad original")
    return path


def eligibility(frame, pairs, years, prior, raw):
    targets = [row for row in frame.values() if row["target"]]
    check(len(frame) == 945 and len(targets) == 636 and all(r["present"] for r in targets), "Changed frame")
    check(len({r["block"] for r in targets}) == 1 and len({family(r["base"]) for r in targets}) == 636,
          "Changed source or marker families")
    check(len(pairs) == 134 and all(row["m2"] is True for row in pairs), "Changed duplicates")
    check(len(years["target"]) == 31 and list(map(len, prior)) == [200, 90, 150, 80], "Changed prior packets")
    previous = {frame[k]["base"] for k in years["target"]}
    derived = 0
    for rows in prior:
        for item in rows:
            for field in ("a", "b"):
                name = item.get(field)
                if not name:
                    continue
                if item["group"] == "rescan" and not (raw / name).is_file():
                    derived += 1
                else:
                    previous.add(name)
    check(derived == 6, "Unexpected derivative controls")
    by_name = {row["base"]: row for row in frame.values()}
    hashes = {by_name[name]["sha"] if name in by_name else digest(source(raw, name)) for name in previous}
    check(None not in hashes, "Missing prior scan")
    excluded = blocked(frame, pairs, previous, hashes)
    pool = representatives(frame)
    check(len(pool) == 557 and sum(suffix(r["base"]) for r in targets) == 116
          and sum(suffix(frame[k]["base"]) for k in pool) == 105, "Unexpected marker count")
    eligible = {k: {f: frame[k][f] for f in ("sha", "base")} for k in pool if frame[k]["component"] not in excluded}
    check(len(eligible) == len({r["sha"] for r in eligible.values()}) == 321, "Unexpected eligibility")
    check(sum(suffix(r["base"]) for r in eligible.values()) == 65, "Changed eligible marker count")
    return eligible


def draw(rows, scores, budget=BUDGET):
    check(sys.version_info[:2] == (3, 11), "Use Python 3.11")
    order = sorted(rows, key=lambda k: (rows[k]["sha"], rows[k]["base"]))
    marked = [k for k in order if suffix(rows[k]["base"])]
    check(0 < budget <= len(marked) and all(isfinite(scores[k]) for k in order), "Incomplete predictors")
    return dict(suffix=random.Random(2026122901).sample(marked, budget),
                blind=random.Random(2026122902).sample(order, budget),
                ink=sorted(order, key=lambda k: -scores[k])[:budget])


def gain_probability(n, p, q):
    """Exact net gain of at least five under independent exclusive confirmations."""
    return sum(comb(n, i)*p**i*(1-p)**(n-i) * comb(n, j)*q**j*(1-q)**(n-j)
               for i in range(5, n+1) for j in range(i-4))


def planning(lists):
    arms = {m: set(lists[m]) for m in ARMS}
    check(all(len(v) == BUDGET for v in arms.values()), "Unequal budgets")
    out = dict(eligible=321, marked=65, budget=BUDGET, union=len(set.union(*arms.values())),
               marker_ink_overlap=len(arms["suffix"] & arms["ink"]))
    for m in ARMS[:2]:
        n = len(arms[m] - arms["blind"])
        out[m] = dict(shared=BUDGET-n, exclusive=n, scenarios=[
            dict(selected=p, blind_only=q, chance=gain_probability(n, p, q))
            for p, q in ((.15, .05), (.25, .05), (.35, .05))])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "frame", "edges", "years", "raw", "route", "prints", "misses", "pairs"):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    folder, raw = guard(a.private), a.raw.resolve(strict=True)
    check(not folder.is_relative_to(raw), "Read-only originals")
    frame = load(a.frame)
    prior = [load(p) for p in (a.route, a.prints, a.misses, a.pairs)]
    rows = eligibility(frame, load(a.edges), load(a.years), prior, raw)
    scores = load(folder / "ink.json")
    check(scores.keys() == {k for k, r in frame.items() if r["target"]}, "Missing target scores")
    path = folder / "eligible.json"
    if not path.exists():
        save(path, rows)
    check(load(path) == rows, "Eligibility mismatch")
    print(json.dumps(planning(draw(rows, scores)), indent=2))


if __name__ == "__main__":
    main()
