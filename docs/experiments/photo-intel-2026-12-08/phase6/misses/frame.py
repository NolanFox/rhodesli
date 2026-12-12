"""Define the missed-print audit population without reading images or judgments.

CLI: python frame.py PRIOR_DIR PRINT_PACKET_KEY_JSON
The default inventory check prints aggregate counts only. After freeze, use
--freeze PRIVATE_PROTOCOL_SHA256 to check the seeded draw as well. The later
measurement step can use draw() in memory. Its records must stay private.
"""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random

SAMPLE_SEED = 2026122601
CONTROL_SEED = 2026122602
SAMPLE_N = 125
PROTOCOL = "7ade40f9e455535c6261843a589974d224345a929ef7a02a413175c86f5f36e4"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pairs(rows, fields=("a", "b")):
    """Canonical lookup only. Keep each original record's measurement direction."""
    result = {}
    for row in rows:
        a, b = (row.get(field) for field in fields)
        for name in (a, b):
            check(isinstance(name, str) and name not in ("", ".", "..")
                  and not any(c in name for c in ("/", "\\", "\x00")), "Invalid basename")
        edge = tuple(sorted((a, b)))
        check(a != b and edge not in result, "Repeated or self comparison")
        result[edge] = row
    return result


def component_names(edges):
    parent = {}

    def root(name):
        while parent.setdefault(name, name) != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for a, b in edges:
        x, y = root(a), root(b)
        parent[max(x, y)] = min(x, y)
    return {name: root(name) for name in parent}


def packet(rows, expected):
    result = pairs(rows)
    ids = {r["id"] for r in rows}
    check(len(ids) == len(rows) and all(isinstance(i, str) and i for i in ids), "Invalid packet IDs")
    check(Counter(r["group"] for r in rows) == expected, "Unexpected packet groups")
    return {group: {k for k, r in result.items() if r["group"] == group} for group in expected}


def inventory(hard, flags, controls, old_key, new_key):
    close = pairs(hard)
    positives = pairs(flags)
    randoms = pairs(controls, ("i", "j"))
    h, m, c = set(close), set(positives), set(randoms)
    check((len(h), len(m), len(c)) == (404, 134, 3000), "Changed Phase 5 inventory")
    check(not (h & m or c & (h | m)), "Overlapping Phase 5 lists")
    for expected, source in ((False, hard), (True, flags)):
        for row in source:
            distance = row["hamming"]
            check(type(distance) is int and 0 <= distance <= (63 if expected else 16)
                  and row["m1"] is (distance <= 10) and row["m2"] is expected
                  and row["b0"] is False, "Incorrect distance or flag")
    check(all(r["m1"] is False and r["m2"] is False for r in controls), "Unexpected control flag")
    old = packet(old_key, {"cand": 60, "hard": 10, "rand": 10})
    new = packet(new_key, {"held": 74, "close": 6, "random": 10})
    previous = set().union(*old.values())
    current = set().union(*new.values())
    check(not previous & current, "Repeated prior presentation")
    check(old["cand"] | new["held"] == m and old["hard"] <= h and new["close"] <= h
          and not old["rand"] & (h | m | c) and new["random"] <= c, "Incorrect packet membership")
    eligible = sorted(h - previous - current)
    near = [edge for edge in eligible if close[edge]["m1"]]
    rest = [edge for edge in eligible if not close[edge]["m1"]]
    check((len(near), len(rest)) == (13, 375), "Unexpected audit strata")
    names = component_names(eligible)
    sizes = Counter(names[a] for a, _ in eligible)
    check(len(sizes) == 67 and max(sizes.values()) == 277, "Unexpected component structure")
    largest = max(sizes, key=sizes.get)
    used = {x for edge in h | m | previous | current for x in edge}
    clean = sorted(edge for edge in c if used.isdisjoint(edge))
    check(len(clean) == 859, "Unexpected control pool")

    def records(edges):
        return [dict(a=close[e]["a"], b=close[e]["b"], hamming=close[e]["hamming"],
                     component=names[e[0]]) for e in edges]

    return dict(census=records(near), sample_pool=records(rest), control_pool=clean, largest=largest)


def load(prior, print_key):
    files = [prior / "run1" / name for name in ("hard_negatives.json", "m2_pairs.json", "controls.json")]
    files.extend([prior / "sheets_key.json", print_key])
    return inventory(*(json.loads(path.read_text(encoding="utf-8")) for path in files))


def controls_from(pool):
    shuffled = list(pool)
    random.Random(CONTROL_SEED).shuffle(shuffled)
    selected, used = [], set()
    for a, b in shuffled:
        if used.isdisjoint((a, b)):
            selected.append((a, b))
            used.update((a, b))
            if len(selected) == 12:
                break
    check(len(selected) == 12, "Insufficient disjoint controls")
    # Each rescan needs its private derivative as b in the later packet step.
    return ([dict(a=a, b=b, group="null") for a, b in selected[:6]]
            + [dict(a=a, group="rescan") for a, _ in selected[6:]])


def draw(frame):
    """Return 138 directed audit records, then 12 control specifications."""
    sample = random.Random(SAMPLE_SEED).sample(frame["sample_pool"], SAMPLE_N)
    return ([dict(row, group="census", weight=1) for row in frame["census"]]
            + [dict(row, group="sample", weight=3) for row in sample]
            + controls_from(frame["control_pool"]))


def verify_freeze(receipt):
    directory = receipt.parent
    check(receipt.read_text().split()[:2] == [PROTOCOL, "PROTOCOL.md"], "Unmatched freeze")
    check(sha256((directory / "PROTOCOL.md").read_bytes()).hexdigest() == PROTOCOL,
          "Protocol changed after freeze")


def summary(frame, selected=None):
    eligible = frame["census"] + frame["sample_pool"]
    sizes = Counter(r["component"] for r in eligible)
    report = dict(eligible=len(eligible), census=len(frame["census"]), sample_pool=len(frame["sample_pool"]),
                  control_pool=len(frame["control_pool"]), components=len(sizes),
                  largest_component=max(sizes.values()))
    if selected is not None:
        report["draw"] = dict(Counter(r["group"] for r in selected))
        report["sampled_components"] = len({r["component"] for r in selected if "component" in r})
        report["inside_largest"] = dict(Counter(r["group"] for r in selected
                                                if r.get("component") == frame["largest"]))
        report["weight_sum"] = sum(r.get("weight", 0) for r in selected)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("print_key", type=Path)
    parser.add_argument("--freeze", type=Path)
    args = parser.parse_args()
    data = load(args.prior, args.print_key)
    if args.freeze:
        verify_freeze(args.freeze)
    print(json.dumps(summary(data, draw(data) if args.freeze else None), indent=2))
