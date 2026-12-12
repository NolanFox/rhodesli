"""Offline file chronology audit. Write individual records outside Git only.

python sequence.py CATALOG_JSON RAW_DIR PRIVATE_COLLECTION_TXT PRIOR_EDGES_JSON PRIVATE_DIR
Use an exact collection name in a private one-line text file. The coordinator
freezes PROTOCOL.md in PRIVATE_DIR. Only aggregates go to stdout.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import random
import re

import numpy as np
from PIL import Image

METHODS = ("lexical", "counter", "reverse")
TAGS = {"modified": 306, "original": 36867, "digitized": 36868}
PROTOCOL = "47a31f534d6a3e6ad39d4d5811e00314f7bc6fa2e8742233bbe1edcff863bf5e"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def private_write(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def predict(names):
    names = sorted(names)
    require(len(names) == len(set(names)), "Duplicate basename")
    by_number = defaultdict(list)
    for name in names:
        match = re.search(r"(?<![0-9])([0-9]{4})(?:_[A-Za-z])?\Z", Path(name).stem)
        if match:
            by_number[int(match[1])].append(name)
    outputs = {name: dict(lexical=successor, counter=None, reverse=None)
               for name, successor in zip(names, names[1:] + [None])}
    for number, group in by_number.items():
        if len(group) != 1:
            continue
        for method, delta in (("counter", 1), ("reverse", -1)):
            neighbor = by_number.get(number + delta, [])
            if len(neighbor) == 1:
                outputs[group[0]][method] = neighbor[0]
    return outputs


def parse(value):
    match = re.fullmatch(r"([0-9]{4})[-:/]([0-9]{2})[-:/]([0-9]{2})[ T]"
                         r"([0-9]{2})[:-]([0-9]{2})[:-]([0-9]{2})", str(value).strip())
    if match:
        try:
            return datetime(*map(int, match.groups()))
        except ValueError:
            return None
    return None


def anchors(pred, clocks):
    """Exclude simultaneous or unknown neighbors jointly, before comparing methods."""
    bucket = defaultdict(list)
    for name, stamp in clocks.items():
        if stamp is not None:
            bucket[stamp].append(name)
    times = sorted(bucket)
    unique = {names[0] for names in bucket.values() if len(names) == 1}
    counts = Counter()
    truth = {}
    for t, following in zip(times, times[1:] + [None]):
        if len(bucket[t]) > 1:
            counts["tied"] += len(bucket[t])
            continue
        name = bucket[t][0]
        after = None
        if (following and following.date() == t.date()
                and (following-t).total_seconds() <= 120):
            if len(bucket[following]) > 1:
                counts["next_tied"] += 1
                continue
            after = bucket[following][0]
        if any(other is not None and other not in unique for other in pred[name].values()):
            counts["unknown_or_tied_prediction"] += 1
            continue
        truth[name] = after
    parsed = sum(map(len, bucket.values()))
    counts["unparsed_or_missing"] = len(pred) - parsed
    require(sum(counts.values()) + len(truth) == len(pred), "Anchor accounting mismatch")
    return truth, dict(parsed=parsed, exclusions=dict(counts))


def union_labels(pairs):
    parent = {}

    def root(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        x, y = root(a), root(b)
        parent[max(x, y)] = min(x, y)
    return {x: root(x) for x in parent}


def blocks(clocks, components):
    grouped = defaultdict(set)
    for name, stamp in clocks.items():
        if stamp:
            grouped[components.get(name, name)].add(stamp.date())
    dates = union_labels((min(days), day) for days in grouped.values() for day in days)
    return {name: dates[t.date()] for name, t in clocks.items() if t}


def aggregate(truth, predictions, dates):
    """Columns are N, continuations, then (proposed, correct, wrong at a break) per method."""
    by_day = defaultdict(lambda: np.zeros(2 + 3*len(METHODS), dtype=np.int64))
    for name, target in truth.items():
        values = [1, target is not None]
        for m in METHODS:
            guess = predictions[name][m]
            exists = guess is not None
            values.extend([exists, exists and target == guess, exists and target is None])
        by_day[dates[name]] += np.asarray(values, dtype=np.int64)
    return np.asarray([by_day[d] for d in sorted(by_day)], dtype=np.int64).reshape(-1, 11)


def rates(totals):
    n, continuations = totals[:2]
    result = {}
    with np.errstate(divide="ignore", invalid="ignore"):
        for i, method in enumerate(METHODS):
            proposals, correct = totals[2+3*i:4+3*i]
            result[method + "_precision"] = correct / proposals
            result[method + "_recovery"] = correct / continuations
            result[method + "_wrong_rate"] = (proposals-correct) / n
        result["wrong_saved"] = result["lexical_wrong_rate"] - result["counter_wrong_rate"]
        result["recovery_delta"] = result["counter_recovery"] - result["lexical_recovery"]
    return result


def point(totals):
    n, positive = map(int, totals[:2])
    values = {k: float(v) if np.isfinite(v) else None for k, v in rates(totals).items()}
    methods = {}
    for i, method in enumerate(METHODS):
        suggested, correct, breaks = map(int, totals[2+3*i:5+3*i])
        methods[method] = dict(suggested=suggested, correct=correct, wrong=suggested-correct,
                               wrong_at_break=breaks, abstain=n-suggested, missed=positive-correct)
    return dict(anchors=n, continuations=positive, breaks=n-positive, methods=methods, rates=values)


def bootstrap(matrix):
    g = len(matrix)
    if not g:
        return {}
    rng = np.random.Generator(np.random.PCG64(2026122701))
    # Stream sets of 100 draws to keep memory bounded on a large number of days.
    samples = np.vstack([matrix[rng.integers(g, size=(100, g))].sum(axis=1) for _ in range(100)])
    result = {}
    for name, series in rates(samples.T).items():
        valid = series[np.isfinite(series)]
        interval = np.percentile(valid, [2.5, 97.5], method="linear").tolist() if len(valid) else None
        result[name] = dict(valid=len(valid), interval=interval)
    return result


def paired(truth, pred):
    counts = dict(gained=0, lost=0, wrong_avoided=0, wrong_added=0)
    for name, actual in truth.items():
        a, b = pred[name]["lexical"], pred[name]["counter"]
        if a == b:
            continue
        counts["gained"] += actual is not None and b == actual
        counts["lost"] += actual is not None and a == actual
        counts["wrong_avoided"] += a is not None and a != actual and b in (None, actual)
        counts["wrong_added"] += b is not None and b != actual and a in (None, actual)
    return counts


def shuffle_control(truth, pred):
    rng = random.Random(2026122702)
    names = sorted(truth)
    original = [pred[name]["counter"] for name in names]
    hits = []
    for _ in range(1000):
        order = original.copy()
        rng.shuffle(order)
        hits.append(sum(y is not None and truth[x] == y for x, y in zip(names, order)))
    return int(np.percentile(hits, 95, method="higher"))


def evaluate(pred, clocks, components, primary=False):
    truth, inventory = anchors(pred, clocks)
    days = blocks(clocks, components)
    matrix = aggregate(truth, pred, days)
    totals = matrix.sum(axis=0)
    largest = matrix[matrix[:, 0].argmax()] if len(matrix) else totals
    result = dict(inventory=inventory, main=point(totals), blocks=len(matrix),
                  largest=int(largest[0]), without_largest=point(totals-largest),
                  paired=paired(truth, pred), bootstrap=bootstrap(matrix))
    if primary:
        result["shuffled_correct_p95"] = shuffle_control(truth, pred)
    return result


def decide(reports):
    ref = reports["modified"]
    main = ref["main"]
    n, cont = main["anchors"], main["continuations"]
    methods, values = main["methods"], main["rates"]
    baseline, candidate = methods["lexical"], methods["counter"]
    if n < 200 or cont < 100 or main["breaks"] < 10:
        return "INCONCLUSIVE", "insufficient reference coverage"
    for method in ("counter", "reverse"):
        if (values[method+"_precision"] or 0) >= .99 and values[method+"_recovery"] >= .99:
            return "INCONCLUSIVE", "near-deterministic ordering"
    if 100*baseline["wrong"] < 2*n:
        return "INCONCLUSIVE", "baseline ceiling"
    boot = ref["bootstrap"]
    if ref["blocks"] < 5 or min(boot[k]["valid"] for k in ("wrong_saved", "recovery_delta")) < 9500:
        return "INCONCLUSIVE", "insufficient blocks or draws"
    if not candidate["suggested"]:
        return "REJECT", "empty selection"
    failures = []
    if 100*(baseline["wrong"]-candidate["wrong"]) < 2*n or boot["wrong_saved"]["interval"][0] <= 0:
        failures.append("wrong-link reduction")
    if (100*(candidate["correct"]-baseline["correct"]) < -cont
            or boot["recovery_delta"]["interval"][0] < -.05):
        failures.append("recovery")
    if values["counter_precision"] < .9:
        failures.append("precision")
    if candidate["wrong_at_break"] > baseline["wrong_at_break"]:
        failures.append("breaks")
    if candidate["correct"] <= max(methods["reverse"]["correct"], ref["shuffled_correct_p95"]):
        failures.append("adverse control")
    for tag in ("original", "digitized"):
        sub = reports[tag]["main"]
        a, b = sub["methods"]["lexical"], sub["methods"]["counter"]
        if sub["anchors"] >= 30 and sub["continuations"] >= 15:
            if b["wrong"] > a["wrong"] or 20*(b["correct"]-a["correct"]) < -sub["continuations"]:
                failures.append(tag)
    return ("REJECT", ", ".join(failures)) if failures else ("ADOPT", "offline trial only")


def run(catalog, raw, collection, edges, private):
    private, raw = private.resolve(strict=True), raw.resolve(strict=True)
    require(not private.is_relative_to(raw) and not any(
        (d / ".git").exists() for d in (private, *private.parents)), "Private output required")
    require((private / "PROTOCOL.sha256").read_text().split()[:2] == [PROTOCOL, "PROTOCOL.md"]
            and all(digest(p) == PROTOCOL for p in (private / "PROTOCOL.md",
                    private / "PROTOCOL.frozen-47a31f53.md", Path(__file__).with_name("PROTOCOL.md"))),
            "Unmatched protocol freeze")
    selected = collection.read_text().strip()
    rows = [r for r in json.loads(catalog.read_text())["photos"].values() if r.get("collection") == selected]
    names = [Path(r["path"]).name for r in rows]
    require(selected and len({r["source"] for r in rows}) == 1 and len(rows) == 636
            and all(Path(f).suffix.lower() in (".jpg", ".jpeg") and (raw / f).is_file()
                    and not (raw / f).is_symlink() for f in names), "Incomplete source inventory")
    pairs = json.loads(edges.read_text())
    links = {tuple(sorted((r["a"], r["b"]))) for r in pairs if r["m2"] is True and r["a"] != r["b"]}
    require(len(pairs) == len(links) == 134, "Unexpected duplicate graph")

    predictions = predict(names)
    prediction_path = private / "predictions.json"
    private_write(prediction_path, predictions)
    pin = digest(prediction_path)
    private_write(private / "before-clocks.json", dict(prediction_sha256=pin, protocol=PROTOCOL))

    times = {tag: {} for tag in TAGS}
    available = Counter()
    hashes = {}
    for name in sorted(names):
        path = raw / name
        file_hash = digest(path)
        links.add((name, hashes.setdefault(file_hash, name)))
        with Image.open(path) as image:
            require(image.format == "JPEG", "Unexpected image format")
            fields = image.getexif()
            inner = fields.get_ifd(34665)
            for tag, code in TAGS.items():
                value = inner.get(code) or fields.get(code)
                available[tag] += bool(value)
                times[tag][name] = parse(value)

    require(digest(prediction_path) == pin, "Predictions changed")
    private_write(private / "clock-reference.json", {
        tag: {name: t.isoformat() if t else None for name, t in stamps.items()} for tag, stamps in times.items()
    })
    components = union_labels(links)
    reports = {tag: evaluate(predictions, stamps, components, tag == "modified")
               for tag, stamps in times.items()}
    verdict, reason = decide(reports)
    return dict(protocol_sha256=PROTOCOL, prediction_sha256=pin, inventory=len(names),
                available=dict(available), references=reports, verdict=verdict, reason=reason)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("catalog", "raw", "collection", "edges", "private"):
        parser.add_argument(key, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2, allow_nan=False))
