"""Describe the unmodified curator queue. Run with PRIOR_DIR PRINT_DIR.

The row-three TSV contains the verified, pair-level reader join. Recheck the
development join from its key. The two released holdout reads include controls,
so use them for a consistency bound only. Their presentation order is never
used to assign a vote to a pair.

Each split and band has its own graph. Nodes are files and edges are actual
queued comparisons. Two connected files need not have a queued comparison.
No decisions, probabilities, new scores or inferred pairs are produced.
"""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

from curator import BANDS, FIELDS, SIZES, band, context, index
from decision import LABELS, labels
from frame import pair, read


def validate(rows, scores, development_context, held_capacity):
    queued = index(rows)
    expected = {}
    seen = set()
    for split, (n, k) in SIZES.items():
        records = index(scores[split])
        if len(records) != n or seen.intersection(records):
            raise ValueError("Incomplete or overlapping score sets")
        seen.update(records)
        retained = 0
        for edge, record in records.items():
            bucket = band(record["score"])
            if bucket is not None:
                expected[edge] = (split, bucket, record)
                retained += 1
        if retained != k:
            raise ValueError("Changed selection count")
    if queued.keys() != expected.keys():
        raise ValueError("Queue does not cover exactly the retained pairs")

    held_labels = Counter()
    for edge, row in queued.items():
        split, bucket, record = expected[edge]
        if (row["split"] != split or row["band"] != bucket or row["a"] != record["a"]
                or float(row["score"]) != record["score"]):
            raise ValueError("Direction, score, band or split differs from the saved scores")
        if row["review_status"] != "PENDING_HUMAN_REVIEW":
            raise ValueError("Expected the unchanged pending queue")
        vote = row["primary_consensus"]
        if vote not in LABELS | {"SPLIT"}:
            raise ValueError("Unexpected reader context")
        if split == "development":
            if vote != development_context[edge]:
                raise ValueError("Development context differs from the keyed reads")
        else:
            held_labels[vote] += 1
    if held_labels - held_capacity:
        raise ValueError("Queue exceeds the available held packet votes")


def packet_capacity(first, second):
    """Compare by opaque ID, including all controls. Never assume vote order."""
    ids = {r["id"] for r in first}
    if len(ids) != 90:
        raise ValueError("Incomplete held packet")
    a, b = labels(first, ids), labels(second, ids)
    return Counter(a[i] if a[i] == b[i] else "SPLIT" for i in ids)


def graph_counts(rows):
    """Count each comparison once, even when both its files occur elsewhere."""
    neighbors = defaultdict(set)
    for r in rows:
        a, b = pair(r)
        neighbors[a].add(b)
        neighbors[b].add(a)
    unseen = set(neighbors)
    sizes = []
    while unseen:
        stack = [unseen.pop()]
        files = degree_sum = 0
        while stack:
            adjacent = neighbors[stack.pop()]
            files += 1
            degree_sum += len(adjacent)
            new = unseen.intersection(adjacent)
            unseen.difference_update(new)
            stack.extend(new)
        sizes.append((files, degree_sum // 2))
    # Prefer more observed comparisons when components have equal file counts.
    files, reviews = max(sizes, default=(0, 0))
    shared = sum(any(len(neighbors[x]) > 1 for x in pair(r)) for r in rows)
    return dict(distinct_files=len(neighbors), reviews_sharing_files=shared,
                components=len(sizes), largest_component=dict(files=files, comparisons=reviews))


def summarize(rows):
    calls = Counter(r["primary_consensus"] for r in rows)
    return dict(comparisons=len(rows), positive=calls["SAME_PRINT"],
                without_positive_consensus=len(rows) - calls["SAME_PRINT"],
                reader_disagreement=calls["SPLIT"],
                agreed_other=len(rows) - calls["SAME_PRINT"] - calls["SPLIT"],
                **graph_counts(rows))


def report(rows):
    index(rows)  # Reject repeated edges, including reversed pairs.
    result = {}
    for split in SIZES:
        group = [r for r in rows if r["split"] == split]
        bands = {}
        for name in BANDS:
            subset = [r for r in group if r["band"] == name]
            outside = {x for r in group if r["band"] != name for x in pair(r)}
            overlap = sum(not outside.isdisjoint(pair(r)) for r in subset)
            bands[name] = dict(**summarize(subset), reviews_sharing_with_other_bands=overlap)
        result[split] = dict(all_bands=summarize(group), bands=bands)
    return {
        "scope": "Descriptive workload for pending reviews only. Splits are separate.",
        "reader_context": "Positive means two SAME_PRINT votes. Disagreement means split votes. "
                          "Agreed other covers all remaining agreements.",
        "sharing": "A review counts once if another review in the same group uses either file. "
                   "Cross-band sharing is separate and can overlap within-band sharing.",
        "components": "Each group uses only its observed comparisons. Largest by files, then comparisons.",
        "splits": result,
    }


def main(prior, out):
    with (out / "curator-review.tsv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected queue schema")
        rows = list(reader)
    scores = {s: read(out / f"{s}.json") for s in SIZES}
    dev = context(read(prior / "sheets_key.json"), "cand", scores["development"],
                  read(prior / "reader_sonnet.json"), read(prior / "reader_opus.json"))
    held = packet_capacity(read(out / "readers/reader_sonnet.json"), read(out / "readers/reader_opus.json"))
    validate(rows, scores, dev, held)
    return report(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(json.dumps(main(args.prior, args.out), indent=2))
