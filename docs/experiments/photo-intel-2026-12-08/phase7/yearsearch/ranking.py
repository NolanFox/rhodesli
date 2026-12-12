"""Replay the preexisting layout baseline for documentary review, without images on disk.

python ranking.py INDEX RAW EDGES TARGET_FILE MARKS LABELS PRIVATE --features
The features mode emits private predictor values only. No reference is loaded.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import importlib.util
import json
import math
import re
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROUTE = HERE.parents[1] / "phase6/route/route_prepare.py"
ROUTE_SHA = "bfbe3683aeced41c4495e5a7cd47ec45cc5005e5f4e7cef5a80a6e57d81da3cf"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, sort_keys=True, allow_nan=False, separators=(",", ":"))
        stream.write("\n")


def layout():
    check(digest(ROUTE) == ROUTE_SHA, "Changed whole-image baseline")
    spec = importlib.util.spec_from_file_location("documentary_layout", ROUTE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Groups:
    """Typed vertices keep duplicate evidence separate from provenance grouping."""

    def __init__(self):
        self.parent = {}

    def find(self, key):
        while self.parent.setdefault(key, key) != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a, b):
        x, y = self.find(a), self.find(b)
        self.parent[max(x, y)] = min(x, y)


def representatives(catalog, raw, pairs, target, marks):
    check(len({item["key"] for item in marks}) == len(marks) == len(catalog), "Invalid inventory")
    flags = {r["key"]: r for r in marks}
    check(flags.keys() == catalog.keys(), "Mismatched membership")
    copies, sources = Groups(), Groups()
    for row in pairs:
        check(row["m2"] is True and row["a"] != row["b"], "Invalid duplicate graph")
        copies.join(("file", row["a"]), ("file", row["b"]))
    rows = {}
    for key, meta in catalog.items():
        name = Path(meta["path"]).name
        check(name and name not in rows, "Repeated basename")
        item = flags[key]
        check(item["target"] == (meta["collection"] == target), "Inconsistent target")
        path = raw / name
        vertex = ("file", name)
        for attr in ("source", "collection", "album", "album_id"):
            if meta.get(attr):
                sources.join(vertex, (attr, meta[attr]))
        if not (meta.get("source") or meta.get("collection")):
            sources.join(vertex, ("missing", "source"))
        present = not path.is_symlink() and path.is_file()
        check(present == (item["status"] != "missing"), "Mirror changed")
        sha = digest(path) if present else None
        if present:
            copies.join(vertex, ("hash", sha))
        rows[name] = dict(key=key, name=name, sha=sha, target=item["target"],
                          status=item["status"])
    for name in rows:
        node = ("file", name)
        sources.join(node, copies.find(node))
    # One representative per duplicate component, independent of either score.
    keep = {}
    for name in sorted(rows):
        row = rows[name]
        if row["status"] == "screened":
            keep.setdefault(copies.find(("file", name)), row)
    blocks = defaultdict(list)
    for r in keep.values():
        blocks[sources.find(("file", r["name"]))].append(r)
    return sorted(blocks.values(), key=lambda group: group[0]["name"])


def measure(blocks, raw, scorer):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    for group in blocks:
        for row in group:
            path = raw / row["name"]
            check(digest(path) == row["sha"], "Changed original")
            pixels = scorer.decode(path)
            value = float(scorer.structure(pixels, scorer.tone(pixels)))
            check(math.isfinite(value) and 0 <= value <= 1, "Invalid layout score")
            row["layout"] = value


MARKS = "11bcf3d1b06eed4be6764c128fed4afab2bba3183768d5a58f2653f949e2a71f"
YEAR = re.compile(r"(?<!\w)(?:18|19|20)[0-9]{2}(?!\w)")


def features(index, raw, edges, target_file, marks, labels, private):
    private, raw = private.resolve(strict=True), raw.resolve(strict=True)
    check(not private.is_relative_to(raw) and not any(
        (p / ".git").exists() for p in (private, *private.parents)), "Private directory required")
    check(digest(marks) == MARKS, "Changed screen")
    catalog, pairs, items = load(index)["photos"], load(edges), load(marks)["rows"]
    check(len(catalog) == 945 and sum(r["status"] == "screened" for r in items) == 802,
          "Incorrect screened inventory")
    check(len(pairs) == len({tuple(sorted((r["a"], r["b"]))) for r in pairs}) == 134, "Invalid edge count")
    groups = representatives(catalog, raw, pairs, target_file.read_text().strip(), items)
    check(sorted(map(len, groups)) == [1, 1, 2, 3, 3, 4, 11, 13, 13, 93, 105, 480], "Unexpected groups")
    estimates = load(labels)["labels"]
    lookup = {r["photo_id"]: r for r in estimates}
    check(len(lookup) == len(estimates) == 359, "Unexpected label keys")
    for group in groups:
        for row in group:
            meta = lookup.get(row["key"], {})
            check(not meta or any("gemini" in str(meta.get(k, "")).lower()
                                  for k in ("model", "source_method")), "Unverified provider")
            text = meta.get("visible_text") or ""
            check(isinstance(text, str), "Invalid visible text")
            row["field"] = ("no_record" if not meta else "no_field" if "visible_text" not in meta
                            else "nonblank" if text.strip() else "empty")
            row["years"] = sorted(set(YEAR.findall(text)))
    measure(groups, raw, layout())
    check(sum(bool(r["years"]) for g in groups for r in g) == 46, "Changed nomination pool")
    write(private / "features.json", groups)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("index", "raw", "edges", "target_file", "marks", "labels", "private"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--features", action="store_true", required=True)
    options = vars(parser.parse_args())
    options.pop("features")
    features(**options)


if __name__ == "__main__":
    cli()
