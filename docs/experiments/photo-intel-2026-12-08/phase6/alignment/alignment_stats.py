"""Aggregate scorer, paired uncertainty and the fixed alignment decision."""

from math import ceil, hypot, sqrt

import numpy as np

from transfer import CONDITIONS, METHODS

N = 160
RESERVE = 24


def wilson(k, n):
    z = 1.96
    p = k / n
    center = p + z * z / (2 * n)
    half = z * sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    scale = 1 + z * z / n
    return [max(0.0, (center - half) / scale), min(1.0, (center + half) / scale)]


def _points(values):
    result = np.asarray(values, dtype=np.float64)
    if result.shape != (4, 2) or not np.isfinite(result).all():
        raise ValueError("Expected four finite corners")
    return result


def error(row, condition, method):
    pair = row[condition]
    truth = _points(pair["truth"])
    if pair[method] is None:
        return float("inf")
    h, w = row["shape"]
    worst = np.linalg.norm(_points(pair[method]) - truth, axis=1).max()
    return float(worst / hypot(w - 1, h - 1))


def ranks(errors):
    if not len(errors):
        return [None, None]
    ordered = np.sort(errors)
    values = [ordered[ceil(p * len(ordered)) - 1] for p in (0.5, 0.9)]
    return [float(v) if np.isfinite(v) else "infinite" for v in values]


def decide(light_gain, severe_gain, lower, severe_successes, accepted_nulls):
    return (
        "ADOPT"
        if severe_gain >= 16 and lower > 0 and light_gain >= -4 and severe_successes >= 120 and accepted_nulls == 0
        else "REJECT"
    )


def summarize(rows):
    if [r["index"] for r in rows] != list(range(N)):
        raise ValueError("Require all 160 paired records in order")
    rng = np.random.Generator(np.random.PCG64(2026121500))
    draws = rng.integers(0, N, size=(10000, N))
    report = {"n": N, "null": {}}
    for method in METHODS:
        values = [r["null"][method] for r in rows]
        if any(type(v) is not bool for v in values):
            raise ValueError("Incomplete null responses")
        count = sum(values)
        report["null"][method] = {"accepted": count, "wilson95": wilson(count, N)}
    for condition in CONDITIONS:
        success = {}
        metrics = {}
        for method in METHODS:
            errors = np.array([error(r, condition, method) for r in rows])
            success[method] = (errors <= 0.01).astype(int)
            count = int(success[method].sum())
            returned = errors[np.isfinite(errors)]
            metrics[method] = {
                "success": count,
                "wilson95": wilson(count, N),
                "abstain": N - len(returned),
                "accepted_failure": len(returned) - count,
                "median_p90_all": ranks(errors),
                "median_p90_fitted": ranks(returned),
            }
        delta = success["sift"] - success["orb"]
        ci = np.quantile(delta[draws].mean(axis=1), [0.025, 0.975], method="linear")
        metrics.update(
            gain=int(delta.sum()),
            paired95=ci.tolist(),
            candidate_only=int(np.sum(delta == 1)),
            baseline_only=int(np.sum(delta == -1)),
        )
        report[condition] = metrics
    severe = report["severe"]
    report["decision"] = decide(
        report["light"]["gain"], severe["gain"], severe["paired95"][0],
        severe["sift"]["success"], report["null"]["sift"]["accepted"],
    )
    return report


def render(report, protocol_hash):
    """Build a publishable report from numeric aggregates only."""
    def pct(rate):
        return f"{100 * rate:.2f}%"

    def interval(bounds):
        return " to ".join(map(pct, bounds))

    def quantiles(pair):
        return " / ".join("unavailable" if e is None else e if isinstance(e, str) else pct(e) for e in pair)

    lines = [
        "# Corner transfer after a simulated rescan",
        "",
        f"**{report['decision']}** under the [frozen rule](PROTOCOL.md). Protocol SHA-256 `{protocol_hash}`.",
        "",
        f"The same {N} held-out originals supply one light and one severe query each. "
        "Success requires every corner within 1% of the original diagonal. Missing estimates are failures.",
        "",
        "| Condition | Pipeline | Success | Rate and Wilson 95% interval | Abstained | Returned but inaccurate |",
        "|---|---|---:|---|---:|---:|",
    ]
    names = {"orb": "ORB", "sift": "RootSIFT"}
    for condition in CONDITIONS:
        for key, name in names.items():
            r = report[condition][key]
            lines.append(
                f"| {condition} | {name} | {r['success']}/{N} | {pct(r['success']/N)} "
                f"({interval(r['wilson95'])}) | {r['abstain']} | {r['accepted_failure']} |"
            )
    lines.extend(["", "## Paired gain", ""])
    for condition in CONDITIONS:
        r = report[condition]
        lo, hi = r["paired95"]
        lines.append(
            f"- {condition.capitalize()} gain was {100*r['gain']/N:+.2f} percentage points "
            f"(paired bootstrap 95% interval {100*lo:+.2f} to {100*hi:+.2f}). "
            f"RootSIFT alone succeeded on {r['candidate_only']} and ORB alone on {r['baseline_only']}."
        )
    lines.extend([
        "", "## Worst-corner error", "",
        "Median / 90th percentile as a percentage of the reference diagonal. "
        "The all-query column counts every missing estimate as infinite error.",
        "",
        "| Condition | Pipeline | All queries | Returned fits |",
        "|---|---|---|---|",
    ])
    for condition in CONDITIONS:
        for key, name in names.items():
            r = report[condition][key]
            lines.append(
                f"| {condition} | {name} | {quantiles(r['median_p90_all'])} | {quantiles(r['median_p90_fitted'])} |"
            )
    lines.extend(["", "## Distinct-file controls and limits", ""])
    for key, name in names.items():
        r = report["null"][key]
        lines.append(f"- {name} accepted {r['accepted']}/{N} controls (Wilson 95% interval {interval(r['wilson95'])}).")
    lines.extend([
        "",
        "Controls could include undiscovered duplicates. Their circular pairing reuses each original, "
        "so the binomial intervals for controls are descriptive. Both pipelines received the original directly. "
        "These data measure geometric accuracy on simulated queries only. "
        "They cannot establish retrieval recall, real rescan accuracy or an archive-wide duplicate rate. "
        "Any adoption applies to further offline evaluation only.",
    ])
    return "\n".join(lines) + "\n"
