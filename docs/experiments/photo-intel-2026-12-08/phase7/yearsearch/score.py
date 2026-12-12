"""Local aggregate scoring after coordinator release. No individual results on stdout.

python score.py PRIVATE SONNET_JSON OPUS_JSON --raw ORIGINALS
Require ordered, complete arrays, concatenated in manifest order if chunked.
"""
import argparse
from collections import Counter
import json
from math import comb
from pathlib import Path
import re

import numpy as np

from packet import guard, prepare
from ranking import HERE, check, digest, load

KINDS = ("POSTMARK", "PROCESS", "INSCRIPTION", "CAPTION", "FORM", "PUBLICATION", "SIGN")
METHODS = ("gemini", "blind", "layout")
NONE = ("NONE", None, None)


def responses(rows, key):
    check(isinstance(rows, list) and len(rows) == len(key), "Incomplete votes")
    votes = {}
    for row, expected in zip(rows, key):
        check(isinstance(row, dict) and set(row) == {"id", "status", "kind", "year"}
              and row["id"] == expected["id"] and row["id"] not in votes, "Record or order mismatch")
        status, kind, year = row["status"], row["kind"], row["year"]
        if status == "READ":
            check(kind in KINDS and isinstance(year, str)
                  and re.fullmatch(r"(?:18|19|20)[0-9]{2}", year), "Invalid reading")
        else:
            check(status in ("NONE", "UNSURE") and kind is None and year is None, "Invalid abstention")
        votes[row["id"]] = (status, kind, year)
    return votes


def exact(k, n):
    """Two-sided Clopper-Pearson via monotone binomial tails for the descriptive samples."""
    check(0 <= k <= n and n > 0, "Bad sample")

    def lower(hits):
        if hits == 0:
            return 0.
        a, b = 0., 1.
        for _ in range(64):
            p = (a+b)/2
            tail = sum(comb(n, j)*p**j*(1-p)**(n-j) for j in range(hits, n+1))
            if tail < .025:
                a = p
            else:
                b = p
        return (a+b)/2
    return [lower(k), 1-lower(n-k)]


def qc(key, votes):
    originals = {r["key"]: votes[r["id"]] for r in key if r["group"] == "study"}
    return dict(false_reads=sum(votes[r["id"]][0] == "READ" for r in key if r["group"] in ("blank", "serial")),
                repeat_matches=sum(votes[r["id"]] == originals[r["key"]] for r in key if r["group"] == "repeat"))


def bootstrap(blocks):
    # Columns are budget, Gemini, blind and layout. Keep the observed block sizes.
    indices = np.random.Generator(np.random.PCG64(2026122804)).integers(6, size=(10000, 6))
    totals = np.asarray(blocks)[indices].sum(axis=1).T
    rates = {m: totals[i+1]/totals[0] for i, m in enumerate(METHODS)}
    for m in METHODS[1:]:
        rates["delta_" + m] = (totals[1]-totals[1+METHODS.index(m)])/totals[0]
    return {m: np.percentile(v, [2.5, 97.5], method="linear").tolist() for m, v in rates.items()}


def assess(lists, index, key, first, second):
    check(len(lists["blocks"]) == 6, "Wrong number of blocks")
    evidence = {r["key"]: (first[r["id"]], second[r["id"]]) for r in key if r["group"] in ("study", "target")}
    positive = {k: a for k, (a,b) in evidence.items() if a == b and a[0] == "READ"}
    hits = set(positive)
    unresolved = {k for k, pair in evidence.items() if k not in hits and pair != (NONE, NONE)}

    def report(keys):
        keys = set(keys)
        found = keys & hits
        fields = {k for k in keys if index[k]["field"] in ("nonblank", "empty")}
        return dict(n=len(keys), positive=len(found), yield_rate=len(found)/len(keys),
                    kinds={kind: count for kind, count in sorted(Counter(positive[k][1] for k in found).items())},
                    agreement=sum(evidence[k][0] == evidence[k][1] for k in keys),
                    conflicts=sum(evidence[k][0] != evidence[k][1] for k in keys),
                    abstentions=[sum(evidence[k][i][0] == "UNSURE" for k in keys) for i in (0, 1)],
                    unresolved=len(keys & unresolved), existing_fields=len(fields),
                    existing_nonblank=sum(index[k]["field"] == "nonblank" for k in keys),
                    positive_with_field=len(found & fields),
                    literal_hits=sum(positive[k][2] in index[k]["years"] for k in found & fields))

    target = {}
    for m in ("layout", "blind"):
        vals = report(lists["target_"+m])
        vals["exact95"] = exact(vals["positive"], vals["n"])
        target[m] = vals
    arms = {m: {k for group in lists["blocks"] for k in group[m]} for m in METHODS}
    check(all(len(v) == 46 for v in arms.values()), "Unexpected budget")
    union = set.union(*arms.values())
    check(union.isdisjoint(lists["target"]) and union | set(lists["target"]) == set(evidence), "Key mismatch")
    table = [[len(g["gemini"]), *(len(hits & set(g[m])) for m in METHODS)] for g in lists["blocks"]]
    comparisons = {}
    for i, method in enumerate(METHODS[1:], 2):
        left, right = arms["gemini"]-arms[method], arms[method]-arms["gemini"]
        delta = len(left & hits) - len(right & hits)
        reduced = sorted(table, key=lambda r: -r[0])[1:]
        comparisons[method] = dict(shared_positive=len(arms["gemini"] & arms[method] & hits),
                                   gemini_only_positive=len(left & hits), other_only_positive=len(right & hits),
                                   delta_count=delta, delta_rate=delta/46,
                                   winning_blocks=sum(r[1] > r[i] for r in table),
                                   without_largest=sum(r[1]-r[i] for r in reduced)/sum(r[0] for r in reduced),
                                   bounds=[(delta-len(right & unresolved))/46, (delta+len(left & unresolved))/46])
    quality = [qc(key,votes) for votes in (first,second)]
    primary = comparisons["blind"]
    if (any(row["false_reads"] or row["repeat_matches"] < 3 for row in quality)
            or len((arms["gemini"] | arms["blind"]) & hits) < 5):
        decision = "INCONCLUSIVE"
    elif primary["delta_count"] >= 5 and primary["winning_blocks"] >= 2:
        decision = "ADOPT"
    else:
        decision = "REJECT"
    return dict(decision=decision, controls=quality, target=target, target_union=report(lists["target"]),
                arms={m: report(v) for m,v in arms.items()}, union=report(union),
                comparisons=comparisons, paired95=bootstrap(table))


def verify_sources(index, raw):
    raw = raw.resolve(strict=True)
    for row in index.values():
        path = raw / row["name"]
        check(path.parent == raw and not path.is_symlink() and path.is_file()
              and digest(path) == row["sha"], "Changed original")


def reader_file(path):
    def unique(pairs):
        obj = dict(pairs)
        check(len(pairs) == len(obj), "Duplicate response field")
        return obj
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def run(folder, sonnet, opus, raw):
    check(not sonnet.samefile(opus), "Repeated reader file")
    packet = folder / "packet"
    check(prepare(folder, packet) == load(HERE / "PACKET.json"), "Packet commitment changed")
    key = load(packet / "key.json")
    index = {r["key"]: r for g in load(folder / "features.json") for r in g}
    verify_sources(index, raw)
    return assess(load(folder / "lists.json"), index, key,
                  responses(reader_file(sonnet), key), responses(reader_file(opus), key))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "sonnet", "opus"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--raw", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(guard(args.private), args.sonnet, args.opus, args.raw), indent=2, allow_nan=False))
