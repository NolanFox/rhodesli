"""Secondary navigation analysis. Inputs and predictions stay outside Git.

python browse.py lock PRIVATE FRAME EDGES EARLY_KEY LATE_KEY
python browse.py score PRIVATE FRAME EDGES EARLY_KEY LATE_KEY --released EARLY_A EARLY_B LATE_A LATE_B
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PROTOCOL = "c3c866ecff75004dc03445ea0468bad4f1157414af93d89feedbd6bc4f245c4c"
INPUTS = (
    "3681f155c8b231dba459b382a531f41f683dbb4b3d04b1ffefa0ab005e5332b4",
    "bae8c4569c5923a61c2afce3d64ece9ed6a007aba14ad72d189f0711cea88260",
    "e1c6c07d8f1b899ba19b5b1fc93a209516e96fe58241f4632fe2284b8be9288a",
    "a0becbc8966a8337497ba50cda043a3296a0834a18a5be119fc1ded4f6bafca5",
)
LABELS = ("SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    with path.open("x", encoding="utf8") as stream:
        json.dump(obj, stream, sort_keys=True, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def ranks(names):
    leading, trailing = {}, {}
    for name in names:
        stem = Path(name).stem
        first = re.match(r"([0-9]{5})(?![0-9])", stem)
        last = re.search(r"(?<![0-9])([0-9]{4})(?:_[a-zA-Z])?\Z", stem)
        check(first and last, "Unexpected counter")
        leading[name], trailing[name] = int(first[1]), int(last[1])
    check(len(names) == len(set(leading.values())) == len(set(trailing.values())), "Tied counters")
    check(sorted(names) == sorted(names, key=leading.get), "Ordinary order differs")
    return [{n: i for i, n in enumerate(order)}
            for order in (sorted(names), sorted(names, key=trailing.get))]


def pair(row):
    check(row["a"] != row["b"], "Self pair")
    return tuple(sorted((row["a"], row["b"])))


def predictions(frame, edges, early, late):
    catalog = {r["base"]: r for r in frame.values() if r["target"]}
    check(len(frame) == 945 and len(catalog) == 636 and all(r["present"] for r in catalog.values())
          and len({r["block"] for r in catalog.values()}) == 1, "Wrong source")
    groups = defaultdict(list)
    for r in catalog.values():
        groups[r["component"]].append(r["sha"])
    check(len(groups) == 557 and len({r["sha"] for r in catalog.values()}) == 636
          and all(r["component"] not in groups for r in frame.values() if not r["target"]), "Mixed groups")
    repeated = sorted((g for g in groups if len(groups[g]) > 1), key=lambda g: min(groups[g]))
    group_id = {g: i for i, g in enumerate(repeated)}
    check(len(repeated) == 65 and len(edges) == 134 and all(e["m2"] is True for e in edges), "Wrong graph")
    packets = {}
    for wave, rows, kind, count, size in (("early", early, "cand", 60, 80), ("late", late, "held", 74, 90)):
        check(len(rows) == len({r["id"] for r in rows}) == size, "Invalid packet membership")
        selected = {pair(r): (wave, r["id"]) for r in rows if r["group"] == kind}
        check(len(selected) == count and not packets.keys() & selected.keys(), "Invalid wave")
        packets.update(selected)
    check(packets.keys() == {pair(e) for e in edges}, "Wrong packet coverage")
    ordinary, embedded = ranks(catalog)
    items = []
    for (a, b), (wave, code) in sorted(packets.items()):
        check((a in catalog) == (b in catalog), "External bridge")
        if a not in catalog:
            continue
        group = catalog[a]["component"]
        check(group == catalog[b]["component"] and group in group_id, "Broken component")
        x, y = ordinary[a], ordinary[b]
        distance = abs(embedded[a]-embedded[b])
        check(y-x == abs((635-x)-(635-y)) and distance == abs((635-embedded[a])-(635-embedded[b])),
              "Reversal check failed")
        items.append(dict(a=x, b=y, ordinary=y-x, embedded=distance,
                          component=group_id[group], wave=wave, id=code))
    check(len(items) == 95 and len({r["component"] for r in items}) == 65, "Invalid target edges")
    left = {i for i, r in enumerate(items) if r["ordinary"] <= 20}
    right = {i for i, r in enumerate(items) if r["embedded"] <= 20}
    x = {items[i]["component"] for i in left-right}
    y = {items[i]["component"] for i in right-left}
    check((len(left), len(right), len(left & right), len(x), len(y)) == (19, 33, 14, 5, 15)
          and not x & y, "Changed support")
    return items


def lock(folder, inputs, create):
    folder = folder.resolve(strict=True)
    check(not any((p / ".git").exists() for p in (folder, *folder.parents)), "Private directory required")
    check((folder / "PROTOCOL.sha256").read_text().split()[:2] == [PROTOCOL, "PROTOCOL.md"]
          and digest(folder / "PROTOCOL.md") == digest(HERE / "PROTOCOL.md") == PROTOCOL, "Missing freeze")
    check(tuple(map(digest, inputs)) == INPUTS, "Changed input")
    data = list(map(read, inputs))
    items = predictions(*data)
    path = folder / "predictions.json"
    if create:
        save(path, items)
    check(read(path) == items, "Changed predictions")
    receipt = dict(protocol=PROTOCOL, frame_and_keys=list(INPUTS), predictions=digest(path),
                   code={p: digest(HERE / p) for p in ("browse.py", "browse_stats.py")})
    if create:
        save(folder / "lock.json", receipt)
    else:
        check(receipt == read(HERE / "LOCK.json"), "Broken lock")
    return items, data[2:]


def labels(records, keys):
    check(isinstance(records, list) and len(records) == len(keys), "Incomplete panel")
    votes = {}
    for row in records:
        check(isinstance(row, dict) and isinstance(row.get("id"), str)
              and row["id"] not in votes and row.get("label") in LABELS, "Invalid vote")
        votes[row["id"]] = row["label"]
    check(votes.keys() == {r["id"] for r in keys}, "Wrong IDs")
    return votes


def join(items, keys, panels):
    references = {}
    for i, wave in enumerate(("early", "late")):
        a = labels(panels[2*i], keys[i])
        b = labels(panels[2*i+1], keys[i])
        for code in a:
            references[wave, code] = a[code] if a[code] == b[code] != "UNSURE" else "UNRESOLVED"
    return [dict(r, status=references[r["wave"], r["id"]]) for r in items]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("lock", "score"))
    parser.add_argument("private", type=Path)
    parser.add_argument("inputs", type=Path, nargs=4)
    parser.add_argument("--released", type=Path, nargs=4)
    a = parser.parse_args()
    create = a.action == "lock"
    check(create == (a.released is None), "Supply released panels only for scoring")
    items, keys = lock(a.private, a.inputs, create)
    if not create:
        from browse_stats import assess
        check(len({(p.stat().st_dev, p.stat().st_ino) for p in a.released}) == 4, "Reused panel")
        print(json.dumps(assess(join(items, keys, list(map(read, a.released)))), indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, IndexError):
        print(json.dumps(dict(decision="INCONCLUSIVE", reason="Input or custody validation failed")))
        raise SystemExit(2)
