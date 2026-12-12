"""Select the frozen pair sample and mixed controls without consulting any labels."""

import hashlib
import json
from pathlib import Path
import random
import sys


def load(path):
    return Path(path).read_text(encoding="utf-8")


def read(path):
    return json.loads(load(path))


def write(path, obj):
    path = Path(path)
    if any((p / ".git").exists() for p in path.resolve().parents):
        raise ValueError("Keep private records outside the repository")
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def pair(row):
    return tuple(sorted((row["a"], row["b"])))


def frame(p5):
    prior = read(p5 / "sheets_key.json")
    previous = {pair(x) for x in prior}
    dev = {pair(x) for x in prior if x["group"] == "cand"}
    all_flags = read(p5 / "run1/m2_pairs.json")
    flagged = {pair(x) for x in all_flags}
    if not dev <= flagged or len(dev) != 60 or len(flagged) != len(all_flags) or len(flagged) != 134:
        raise ValueError("Unexpected candidate frame")
    held = flagged - dev
    if held & previous:
        raise ValueError("Previously seen pairs in holdout")
    selected = [dict(a=a, b=b, group="held") for a, b in sorted(held)]
    blocked = previous | flagged
    rng = random.Random(20261217)
    for name, count, pool, fields in (
        ("random", 10, "controls", ("i", "j")), ("close", 6, "hard_negatives", ("a", "b"))
    ):
        available = {tuple(sorted((r[fields[0]], r[fields[1]]))) for r in read(p5 / f"run1/{pool}.json")}
        for a, b in rng.sample(sorted(available - blocked), count):
            selected.append(dict(a=a, b=b, group=name))
            blocked.add((a, b))
    return selected, dev, all_flags


def frozen(out):
    actual = hashlib.sha256(Path(__file__).with_name("PROTOCOL.md").read_bytes()).hexdigest()
    if actual != load(out / "PROTOCOL.sha256").split()[0]:
        raise ValueError("Protocol freeze mismatch")
    return actual


if __name__ == "__main__":
    from packet import build

    p5, raw, out = map(Path, sys.argv[1:])
    frozen(out)
    selected, dev, flags = frame(p5)
    write(out / "input.json", selected)
    staging = out / "render"
    build(out / "input.json", raw, staging, 26121791)
    for key in ("key.json", "manifest.json", "sheets"):
        if (out / key).exists():
            raise FileExistsError("Never overwrite a reader packet")
        (staging / key).rename(out / key)
    staging.rmdir()
