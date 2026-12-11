"""Aggregate the frozen G challenge. Run with trial.json a.json b.json.

All comparisons use higher-is-better scores. First means earliest in deck
order, including when a hidden repeat precedes the originally sampled view.
Intervals apply to the selected comparisons, assuming independent photos.
"""
import json
import math
import sys
from collections import Counter
from pathlib import Path

from scipy.stats import binomtest, rankdata


N_CONTROLS = 24
N_REPEATS = 12
MAX_PAIRS = 72
TEXTURE = {"grain/halftone", "damage over face"}
TAGS = TEXTURE | {"blur", "low-resolution", "exposure", "occlusion", "profile"}
COUNT_KEYS = ("unreadable", "previous", "no_box", "exif", "near_duplicate", "eligible")
# sample.py expands scores() into each row. Accept explicit names or short
# labels, never infer the metric from column order, values or correlations.
COLUMNS = {
    "L": {"l", "lap", "laplacian", "lapvar", "laplacianvariance", "l112"},
    "G": {"g", "gap", "eigenvaluegap"},
    "trace": {"trace", "t"},
    "smoothed_L": {
        "s", "ls", "sl", "l1", "ls1", "lsm", "smooth", "smoothed", "smoothl",
        "smoothedl", "lsmooth", "lsmoothed", "smoothlap", "smoothedlap",
        "lapsmooth", "lapsmoothed", "smoothlaplacian", "smoothedlaplacian",
    },
}


class InvalidInput(ValueError):
    """Only fixed, safe messages may reach stderr."""


def require(condition, message):
    if not condition:
        raise InvalidInput(message)


def unique_object(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def invalid_number(_):
    raise InvalidInput("nonfinite JSON number")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=unique_object, parse_constant=invalid_number)


def deck(trial):
    """Validate the exact sample layout before reducing any repeated views."""
    require(isinstance(trial, dict), "invalid trial")
    p, rows, codes = (trial.get(k) for k in ("pairs", "rows", "codes"))
    require(type(p) is int and 0 <= p <= MAX_PAIRS, "invalid pair count")
    n = 2 * p + N_CONTROLS
    require(isinstance(rows, list) and len(rows) == n, "wrong row count")
    expected = [f"V{i:03d}" for i in range(1, n + N_REPEATS + 1)]
    require(isinstance(codes, dict) and codes.keys() == set(expected), "invalid trial codes")
    views = [[] for _ in rows]
    for code in expected:
        index = codes[code]
        require(type(index) is int and 0 <= index < n, "invalid row index")
        views[index].append(code)
    require(all(len(v) in (1, 2) for v in views), "missing row or invalid repeat")
    # Exactly n+12 codes and at most two per row imply 12 distinct repeats.
    first = [v[0] for v in views]
    repeats = [v for v in views if len(v) == 2]
    return first, repeats


def score_columns(row):
    require(isinstance(row, dict), "invalid score object")
    columns = {}
    for key in row:
        name = key.lower().replace("_", "").replace("-", "")
        for metric, aliases in COLUMNS.items():
            if name in aliases:
                require(metric not in columns, "ambiguous score columns")
                columns[metric] = key
    require(columns.keys() == COLUMNS.keys(), "missing or unrecognized score column")
    return columns


def numeric_scores(row, columns):
    require(score_columns(row) == columns, "inconsistent score columns")
    values = {k: row[col] for k, col in columns.items()}
    require(all(type(x) in (int, float) and math.isfinite(x) and x >= 0
                for x in values.values()), "invalid metric value")
    return values


def trial_scores(rows, p):
    """Only retain metrics and indices. Orient each adjacent pair G-high first."""
    columns = score_columns(rows[0])
    scores, sources = [], set()
    degraded = {"blurred": [], "noisy": []}
    for i, row in enumerate(rows):
        scores.append(numeric_scores(row, columns))
        source = row.get("file")
        require(isinstance(source, str) and source.strip() and source not in sources,
                "missing or reused source")
        sources.add(source)
        for kind, data in degraded.items():
            require((kind in row) == (i >= 2 * p), "misplaced or missing control")
            if i >= 2 * p:
                data.append(numeric_scores(row[kind], columns))

    pairs = []
    for i in range(0, 2 * p, 2):
        g, l = sorted((i, i + 1), key=lambda j: scores[j]["G"], reverse=True)
        require(scores[g]["G"] > scores[l]["G"] and scores[g]["L"] < scores[l]["L"],
                "pair is tied or not discordant")
        pairs.append((g, l))
    return scores, pairs, degraded


def validate_arm(arm, codes):
    require(isinstance(arm, dict) and set(arm) <= {"ratings", "comments"}
            and isinstance(arm.get("comments", ""), str), "invalid arm")
    ratings = arm.get("ratings")
    require(isinstance(ratings, dict) and ratings.keys() == codes.keys(),
            "arm codes differ from trial")
    for entry in ratings.values():
        require(isinstance(entry, dict) and entry.keys() == {"r", "tags"}, "invalid entry")
        r, tags = entry["r"], entry["tags"]
        require(type(r) is int and 1 <= r <= 5, "invalid rating")
        require(isinstance(tags, list)
                and all(isinstance(t, str) and t in TAGS for t in tags)
                and len(set(tags)) == len(tags), "invalid or repeated tag")
    return ratings


def repeat_check(ratings, repeats):
    gaps = Counter(abs(ratings[x]["r"] - ratings[y]["r"]) for x, y in repeats)
    within = gaps[0] + gaps[1]
    return {"n": len(repeats), "exact": gaps[0], "within_one": within,
            "absolute_gap_counts": [gaps[i] for i in range(5)], "pass": within >= 10}


def rho(x, y):
    """Spearman correlation, using doubled midranks for exact tie arithmetic."""
    def centered(values):
        ranks = rankdata(values, method="average")
        return [int(2 * r) - len(values) - 1 for r in ranks]

    a, b = centered(x), centered(y)
    norm_squared = sum(v * v for v in a) * sum(v * v for v in b)
    if not norm_squared:
        return None
    return sum(u * v for u, v in zip(a, b)) / math.sqrt(norm_squared)


def proportion(k, n):
    """Two-sided Clopper-Pearson. Preserve an empty denominator as null."""
    if not n:
        return {"rate": None, "exact_95": None}
    lo, hi = binomtest(k, n, alternative="two-sided").proportion_ci(
        confidence_level=0.95, method="exact")
    return {"rate": k / n, "exact_95": [float(lo), float(hi)]}


def comparison(gaps):
    """Signed differences in rating points, G choice minus L choice."""
    wins = sum(d > 0 for d in gaps)
    harms = Counter(-d for d in gaps if d < 0)
    losses = sum(harms.values())
    n = wins + losses
    return {
        "pairs": len(gaps), "rating_ties": len(gaps) - n, "untied": n,
        "g_wins": wins, "l_wins": losses, "g_win": proportion(wins, n),
        "g_harms": {
            "lower_rated": losses,
            "loss_by_points": {str(i / 2): harms[i / 2] for i in range(1, 9)},
            "at_least_one_point": sum(d <= -1 for d in gaps),
            "at_least_two_points": sum(d <= -2 for d in gaps),
        },
    }


def decision(primary, quality_pass):
    if not quality_pass:
        return "descriptive_only"
    if primary["untied"] >= 36:
        win = primary["g_win"]
        lo, hi = win["exact_95"]
        if win["rate"] >= 0.60 and lo > 0.50:
            return "further_validation"
        if hi < 0.60:
            return "target_ruled_out_in_sample"
    return "inconclusive"


def texture_analysis(pairs, tagged, gaps, quality_pass):
    groups = {"clean": [], "one_tagged": [], "both_tagged": []}
    g_tagged, l_tagged = [], []
    for (g, l), d in zip(pairs, gaps):
        if tagged[g] != tagged[l]:
            groups["one_tagged"].append(d)
            (g_tagged if tagged[g] else l_tagged).append(d)
        else:
            groups["both_tagged" if tagged[g] else "clean"].append(d)
    result = {name: comparison(group) for name, group in groups.items()}
    # Report both directions. Meeting the count floor alone is no finding.
    result["one_tagged_by_side"] = {"G": comparison(g_tagged), "L": comparison(l_tagged)}
    result["descriptive_only"] = not quality_pass or result["one_tagged"]["untied"] < 20
    return result


def ablation(metric, scores, pairs, gaps):
    """Evaluate the control on the same pairs, accounting for overlapping ties."""
    directions = []
    for g, l in pairs:
        x, y = scores[g][metric], scores[l][metric]
        directions.append((x > y) - (x < y))
    signed = [s * d for s, d in zip(directions, gaps)]
    wins = sum(d > 0 for d in signed)
    losses = sum(d < 0 for d in signed)
    return {
        "pairs": len(pairs), "rating_ties": gaps.count(0),
        "score_ties": directions.count(0),
        "both_tied": sum(s == d == 0 for s, d in zip(directions, gaps)),
        "picks_g_side": directions.count(1), "picks_l_side": directions.count(-1),
        "untied_on_both": wins + losses, "wins": wins, "losses": losses,
        "win": proportion(wins, wins + losses),
        "g_vs_ablation_when_discordant": comparison(
            [d for s, d in zip(directions, gaps) if s == -1]),
    }


def control_analysis(originals, degraded, ratings):
    real = {"n": len(originals), "spearman": {}}
    artificial = {}
    for metric in COLUMNS:
        x = [row[metric] for row in originals]
        real["spearman"][metric] = {
            name: rho(x, values[-N_CONTROLS:]) for name, values in ratings.items()
        }
        for kind, rows in degraded.items():
            y = [row[metric] for row in rows]
            higher = sum(b > a for a, b in zip(x, y))
            ties = sum(b == a for a, b in zip(x, y))
            artificial.setdefault(kind, {})[metric] = {
                "n": len(x), "higher": higher, "tied": ties,
                "lower": len(x) - higher - ties, "outscores_original": proportion(higher, len(x))}
    return real, artificial


def score(trial, a, b):
    first, repeats = deck(trial)
    scores, pairs, degraded = trial_scores(trial["rows"], trial["pairs"])
    sample = {"unique": len(first), "views_per_arm": len(trial["codes"]),
              "pairs": len(pairs), "random_controls": N_CONTROLS, "repeats": len(repeats)}
    if "counts" in trial:
        counts = trial["counts"]
        require(isinstance(counts, dict), "invalid sample counts")
        totals = {key: counts.get(key, 0) for key in COUNT_KEYS}
        require(all(type(x) is int and x >= 0 for x in totals.values())
                and totals["eligible"] >= len(first), "invalid sample counts")
        sample["screening"] = totals
        sample["screened"] = sum(totals.values())
        sample["pairing_pool"] = totals["eligible"] - N_CONTROLS

    arms = {name: validate_arm(arm, trial["codes"]) for name, arm in (("a", a), ("b", b))}
    checks = {name: repeat_check(arm, repeats) for name, arm in arms.items()}
    ratings = {name: [arm[c]["r"] for c in first] for name, arm in arms.items()}
    agreement = rho(ratings["a"], ratings["b"])
    quality = (all(check["pass"] for check in checks.values())
               and agreement is not None and agreement >= 0.60)
    ratings["mean"] = [(x + y) / 2 for x, y in zip(ratings["a"], ratings["b"])]
    tagged = [any(TEXTURE.intersection(arm[c]["tags"]) for arm in arms.values()) for c in first]
    gaps = {name: [values[g] - values[l] for g, l in pairs] for name, values in ratings.items()}
    mean = gaps["mean"]
    primary = comparison(mean)
    real, artificial = control_analysis(scores[-N_CONTROLS:], degraded, ratings)
    return {
        "sample": sample,
        "quality": {"repeats": checks, "first_codes_n": len(first),
                    "spearman": agreement, "pass": quality},
        "primary": primary, "decision": decision(primary, quality),
        "sensitivity": {name: comparison(gaps[name]) for name in arms},
        "texture": texture_analysis(pairs, tagged, mean, quality),
        "ablations": {k: ablation(k, scores, pairs, mean) for k in ("trace", "smoothed_L")},
        "random_controls": real, "degraded_vs_original": artificial,
    }


def main(argv):
    if len(argv) != 3:
        print("usage: score_g.py trial.json a.json b.json", file=sys.stderr)
        return 2
    try:
        result = score(*(read_json(path) for path in argv))
        output = json.dumps(result, sort_keys=True, allow_nan=False)
    except InvalidInput as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, OverflowError, RecursionError):
        print("cannot read or score inputs", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
