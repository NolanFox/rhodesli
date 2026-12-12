"""Descriptive error analysis after the primary frozen decision.

Count the primary readers' four-way responses by selection, without using
any votes to change membership. Only aggregate cells leave the private run.
Use the same first three arguments as evaluate.py.
"""

import json
from pathlib import Path
import sys

from decision import labels, locked
from frame import pair, read

ORDER = ("SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE")


def table(held, predictions, a, b, threshold):
    indexed = {pair(row): row for row in predictions}
    if len(indexed) != len(predictions) or held.keys() != indexed.keys() or len(set(held.values())) != len(held):
        raise ValueError("Duplicate or missing predictions or IDs")

    def matrix():
        return [[0 for _ in ORDER] for _ in ORDER]

    result = {method: matrix() for method in ("m2", "m3", "dense")}
    for edge, code in held.items():
        row = indexed[edge]
        i, j = ORDER.index(a[code]), ORDER.index(b[code])
        if not row["m2"]:
            raise ValueError("Expected a baseline flag")
        result["m2"][i][j] += 1
        if row["m3"]:
            result["m3"][i][j] += 1
        if row["score"] >= threshold:
            result["dense"][i][j] += 1
    return dict(order=list(ORDER), rows="sonnet", columns="opus", kept=result)


def main(out, sonnet, opus):
    key = read(out / "key.json")
    ids = {row["id"] for row in key}
    held = {pair(row): row["id"] for row in key if row["group"] == "held"}
    if len(ids) != len(key) or len(ids) != 90 or len(held) != 74:
        raise ValueError("Incomplete packet")
    print(json.dumps(table(held, read(out / "held.json"), labels(read(sonnet), ids),
                           labels(read(opus), ids), locked(out)), indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
