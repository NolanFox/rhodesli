"""Review a locked packet only after both complete arrays are released.

python backs_score.py PRIVATE ASTRA_JSON GEMINI_JSON --raw ORIGINALS
Pass the two ordered arrays, one per role. Never change or fill in a vote.
"""
import argparse
import json
from pathlib import Path

from backs_packet import prepare
from selection import HERE, check, digest, guard, load, source
from verdict import LABELS, assess


def unique(fields):
    result = dict(fields)
    check(len(fields) == len(result), "Duplicate response field")
    return result


def responses(path, key):
    records = json.loads(path.read_bytes(), object_pairs_hook=unique)
    check(isinstance(records, list) and len(records) == len(key), "Incomplete or extra votes")
    out = {}
    for record, entry in zip(records, key, strict=True):
        check(isinstance(record, dict) and set(record) == {"id", "label"}
              and record["id"] == entry["id"] and record["id"] not in out
              and record["label"] in LABELS, "Invalid record, ID, order or label")
        out[record["id"]] = record["label"]
    return out


def run(folder, first, second, raw):
    check(not first.samefile(second), "Two separate reader files required")
    check(prepare(folder) == load(HERE / "PACKET.json"), "Changed packet commitment")
    rows = load(folder / "eligible.json")
    raw = raw.resolve(strict=True)
    for row in rows.values():
        check(digest(source(raw, row["base"])) == row["sha"], "Changed original")
    key = load(folder / "packet/key.json")
    return assess(load(folder / "lists.json"), key, responses(first, key), responses(second, key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "astra", "gemini"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--raw", type=Path, required=True)
    a = parser.parse_args()
    try:
        metrics = run(guard(a.private), a.astra, a.gemini, a.raw)
    except (ValueError, KeyError, OSError, TypeError, IndexError):
        print(json.dumps(dict(decision="INCONCLUSIVE", inference_valid=False,
                              reason="Custody or input validation failed")))
        raise SystemExit(2)
    print(json.dumps(metrics, indent=2, allow_nan=False))
