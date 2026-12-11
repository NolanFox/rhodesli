"""P4 paired localization evaluation. Input is anonymous geometry only, one JSON list.

Rows contain id, stratum, long_side, A and B_reader (each has faces, ignore_regions),
and systems (A0, A, B, C2, C3 arrays of xyxy boxes). Optional decisions map a
single-box key or unmatched-detection key to a blinded review category.
"""

from collections import Counter, defaultdict
import json
import random
import sys

import numpy as np

FRAME = {"HE": 8, "HM": 18, "H0": 99}
SYSTEMS = ("A0", "A", "B", "C2", "C3")


def iou(a, b):
    w, h = [max(0, min(a[i + 2], b[i + 2]) - max(a[i], b[i])) for i in (0, 1)]
    union = sum((box[2] - box[0]) * (box[3] - box[1]) for box in (a, b)) - w * h
    return w * h / union if union > 0 else 0


def inside(a, b):
    return all(b[i] <= (a[i] + a[i + 2]) / 2 <= b[i + 2] for i in (0, 1))


def match(left, right, rule, previous=()):
    first = {i for i, _ in previous}
    second = {j for _, j in previous}
    edges = []
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            overlap = iou(a, b)
            if (inside(a, b) and inside(b, a)) if rule == "center" else overlap >= rule:
                edges.append((overlap, i, j))
    result = list(previous)
    for _, i, j in sorted(edges, reverse=True):
        if i not in first and j not in second:
            first.add(i)
            second.add(j)
            result.append((i, j))
    return result


def objects(row, mutual=True):
    a, b = [row[k]["faces"] for k in ("A", "B_reader")]
    boxes = [[f["box"] for f in arm] for arm in (a, b)]
    pairs = match(*boxes, 0.30)
    if mutual:
        pairs = match(*boxes, "center", pairs)
    result = []
    for i, j in pairs:
        x, y = a[i], b[j]
        if x["kind"] == y["kind"] == "art":
            status = "art"
        elif "art" in (x["kind"], y["kind"]):
            status = f"dispute-{i}-{j}"
        else:
            status = "clear" if x["level"] == y["level"] == "clear" else "hard"
        result.append(([(l + r) / 2 for l, r in zip(x["box"], y["box"])], status))
    for k, arm in enumerate((a, b)):
        for i, f in enumerate(arm):
            if not any(pair[k] == i for pair in pairs):
                result.append((f["box"], "art" if f["kind"] == "art" else f"single-{k}-{i}"))
    return result, [sum(f["kind"] != "art" for f in arm) for arm in (a, b)]


def measure(row, mutual=True, rule=0.30):
    obs, counts = objects(row, mutual)
    decisions = row.get("decisions", {})
    unknown = {key: box for box, key in obs if key not in ("art", "clear", "hard")}
    primary = {i for i, (_, s) in enumerate(obs) if s == "clear"}
    consensus = primary | {i for i, (_, s) in enumerate(obs) if s == "hard"}
    extended = consensus | {i for i, (_, s) in enumerate(obs) if decisions.get(s) in ("face-hard", "face-clear")}
    regions = [r for k in ("A", "B_reader") for r in row[k].get("ignore_regions", ())]
    stats = Counter(
        a=counts[0],
        b=counts[1],
        matched=len(consensus),
        primary=len(primary),
        consensus=len(consensus),
        extended=len(extended),
        photos=1,
    )
    for system in SYSTEMS:
        detections = row["systems"][system]
        pairs = match([box for box, _ in obs], detections, rule)
        found = {i for i, _ in pairs}
        used = {j for _, j in pairs}
        for tier, ids in [("primary", primary), ("consensus", consensus), ("extended", extended)]:
            stats[system + "_" + tier] = len(ids & found)
        for j, box in enumerate(detections):
            if j in used or any(inside(box, region) for region in regions):
                continue
            key = f"{system}-{j}"
            unknown[key] = box
            stats[system + "_unmatched"] += 1
            stats[system + "_false"] += int(decisions.get(key) == "not-a-face")
        if system == "A0":
            for i in consensus:
                box = obs[i][0]
                scale = (box[2] - box[0]) * 640 / row["long_side"]
                group = sum(scale >= v for v in (8, 12, 16, 24))
                for k in [str(group)] + (["small"] if group < 2 else ["large"] if group >= 3 else []):
                    stats["bin" + k] += 1
                    stats["hit" + k] += int(i in found)
    stats["unchecked"] = len(set(unknown) - set(decisions))
    return stats, unknown


def wilson(h, n):
    if not n:
        return [h, n, None, None]
    z = 1.959964
    c = (h + z * z / 2) / (n + z * z)
    d = z * (h * (n - h) / n + z * z / 4) ** 0.5 / (n + z * z)
    return [h, n, max(0, c - d), min(1, c + d)]


def summarize(rows, reps=10000):
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[row["stratum"]].append(i)
    assert set(groups) == set(FRAME)
    assert len(set(row["id"] for row in rows)) == len(rows)
    stats = [measure(r)[0] for r in rows]
    total = sum(stats, Counter())
    weights = np.array([FRAME[r["stratum"]] / len(groups[r["stratum"]]) for r in rows])
    rng = random.Random(20261210)
    resamples = np.array([[rng.choice(g) for g in groups.values() for _ in g] for _ in range(reps)])

    def values(field):
        return np.array([s[field] for s in stats], dtype=float)

    def ratios(num, den, w):
        a, b = num * w, den * w

        def ratio(x, y):
            return np.divide(x, y, out=np.full_like(x, np.nan), where=y > 0)

        return np.r_[ratio(a.sum(), b.sum()), ratio(a[resamples].sum(1), b[resamples].sum(1))]

    def interval(x):
        return [float(x[0]), *np.nanpercentile(x[1:], [2.5, 97.5]).tolist()]

    output = dict(n=len(rows), counts=dict(total), per_photo={r["id"]: dict(s) for r, s in zip(rows, stats)})
    output["agreement"] = interval(ratios(2 * values("matched"), values("a") + values("b"), 1))
    output["bins"] = {k: wilson(total["hit" + k], total["bin" + k]) for k in [*"01234", "small", "large"]}
    for tier in ("primary", "consensus", "extended"):
        if tier == "extended" and total["unchecked"]:
            continue
        d = values(tier)
        for system in SYSTEMS:
            n = values(system + "_" + tier)
            output[system + "_" + tier] = {
                "pooled": interval(ratios(n, d, 1)),
                "weighted": interval(ratios(n, d, weights)),
            }
    for x, y in (("C2", "A0"), ("C3", "C2")):
        delta = values(x + "_consensus") - values(y + "_consensus")
        d = values("consensus")
        est = ratios(delta, d, weights)
        loo = [
            (weights @ delta - weights[i] * delta[i]) / (weights @ d - weights[i] * d[i])
            for i in range(len(rows))
            if weights @ d > weights[i] * d[i]
        ]
        output[x + "_gain"] = dict(
            weighted=interval(est), pooled=interval(ratios(delta, d, 1)), loo=[min(loo), max(loo)]
        )
        if not total["unchecked"]:
            output[x + "_false_delta"] = interval(
                ratios(values(x + "_false") - values(y + "_false"), values("photos"), weights)
            )
    for key, mutual, rule in [("iou_only", False, 0.30), ("strict", True, 0.50), ("center", True, "center")]:
        stats = [measure(r, mutual, rule)[0] for r in rows]
        d = values("consensus")
        output[key] = dict(
            agreement=interval(ratios(2 * d, values("a") + values("b"), 1)),
            gain=interval(ratios(values("C2_consensus") - values("A0_consensus"), d, weights)),
            consensus=int(d.sum()),
        )
    return output


if __name__ == "__main__":
    with open(sys.argv[1]) as source:
        print(json.dumps(summarize(json.load(source)), indent=2, allow_nan=False))
