"""Create a private, offline print review queue from the frozen scores.

Run with the private Phase 5 directory and the private print experiment directory.
Only aggregate counts go to stdout. A and B preserve the scored direction.
The bands describe tile agreement, not probabilities. Reader agreement is
context for a curator and never changes the queue or a decision.
"""

import argparse
import csv
import io
import json
import os
from pathlib import Path
import tempfile

from decision import labels, locked
from frame import pair, read

BANDS = ("[0.275,0.50)", "[0.50,0.75)", "[0.75,1]")
SIZES = {"development": (60, 40), "held": (74, 43)}
FIELDS = ("a", "b", "score", "band", "split", "primary_consensus", "review_status")


def band(score):
    if type(score) not in (float, int) or not 0 <= score <= 1:
        raise ValueError("Invalid stored score")
    if score < 0.275:
        return None
    return BANDS[0] if score < 0.50 else BANDS[1] if score < 0.75 else BANDS[2]


def index(rows):
    result = {}
    for row in rows:
        for field in ("a", "b"):
            name = row[field]
            if not isinstance(name, str) or not name or Path(name).name != name or name in (".", ".."):
                raise ValueError("Expected source basenames")
            if any(c in name for c in "\t\r\n\x00") or name.lstrip().startswith(("=", "+", "-", "@")):
                raise ValueError("Unsafe value for a review table")
        edge = pair(row)
        if edge[0] == edge[1] or edge in result:
            raise ValueError("Self-pair or duplicate unordered pair")
        result[edge] = row
    return result


def select(retrieval, scores):
    """Select and order on scores alone. Never pass reader data to this step."""
    real = index(retrieval)
    if len(real) != 134 or any(r["m2"] is not True or r["b0"] is not False for r in real.values()):
        raise ValueError("Expected 134 nonidentical M2 pairs")
    selected, counts, seen = [], {}, set()
    for split, (size, retained) in SIZES.items():
        rows = index(scores[split])
        if len(rows) != size or seen.intersection(rows) or not rows.keys() <= real.keys():
            raise ValueError("Incomplete, unknown or overlapping score sets")
        seen.update(rows)
        bins = dict.fromkeys(BANDS, 0)
        for edge, row in rows.items():
            if row["m2"] is not True or row["a"] != real[edge]["a"]:
                raise ValueError("Changed flag or scoring direction")
            bucket = band(row["score"])
            if bucket is not None:
                bins[bucket] += 1
                selected.append(dict(a=row["a"], b=row["b"], score=row["score"], band=bucket, split=split))
        if sum(bins.values()) != retained:
            raise ValueError("Retained count differs from the locked result")
        counts[split] = dict(scored=size, retained=retained, bands=bins)
    if seen != real.keys():
        raise ValueError("Missing M2 pair")
    selected.sort(key=lambda row: -row["score"])
    return selected, dict(threshold=0.275, scored=len(seen), retained=len(selected), splits=counts)


def context(key, group, scored, sonnet, opus):
    """Validate even votes on excluded controls, then discard control rows."""
    keyed = index(key)
    ids = {row["id"] for row in key}
    if len(ids) != len(key):
        raise ValueError("Duplicate presentation ID")
    candidates = {edge: r["id"] for edge, r in keyed.items() if r["group"] == group}
    if candidates.keys() != index(scored).keys():
        raise ValueError("Reader key does not match the full score split")
    a, b = labels(sonnet, ids), labels(opus, ids)
    return {edge: a[i] if a[i] == b[i] else "SPLIT" for edge, i in candidates.items()}


def write_private(directory, selected, votes):
    """Publish atomically, never replacing an existing curator's work."""
    directory = directory.resolve(strict=True)
    if any((p / ".git").exists() for p in (directory, *directory.parents)):
        raise ValueError("Private queue must be outside Git")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in selected:
        writer.writerow(dict(row, primary_consensus=votes[row["split"]][pair(row)],
                             review_status="PENDING_HUMAN_REVIEW"))
    payload = buffer.getvalue().encode("utf-8")
    path = directory / "curator-review.tsv"
    with tempfile.NamedTemporaryFile(dir=directory) as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, path)
        except FileExistsError:
            if path.is_symlink() or not path.is_file() or path.read_bytes() != payload:
                raise ValueError("Existing queue differs, refusing to replace it") from None


def build(prior, out):
    retrieval = read(out / "retrieval.json")
    if locked(out) != 0.275 or retrieval["protocol"] != (out / "PROTOCOL.sha256").read_text().split()[0]:
        raise ValueError("Wrong lock or retrieval protocol")
    scores = {split: read(out / f"{split}.json") for split in SIZES}
    selected, counts = select(retrieval["real"], scores)
    votes = {}
    for split, key, group, folder in (
        ("development", prior / "sheets_key.json", "cand", prior),
        ("held", out / "key.json", "held", out / "readers"),
    ):
        votes[split] = context(read(key), group, scores[split], read(folder / "reader_sonnet.json"),
                               read(folder / "reader_opus.json"))
    write_private(out, selected, votes)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.prior, args.out), indent=2, allow_nan=False))
