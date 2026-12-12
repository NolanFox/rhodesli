"""Replay the December 8 C0 accounting from a fixed, public, aggregate receipt."""

import hashlib
import json
import math
from pathlib import Path

RECEIPT = Path(__file__).resolve().parents[1] / "receipts/identity_benchmark.json"
DIGEST = "e221a6dd67a30b51ffba2fcbd8382e30f1313e17791519ef7b1562a0f2161208"
BASELINE = "C0_production_stored"


def count(rate, n):
    value = rate * n
    if not 0 <= value <= n or abs(value - round(value)) > 1e-8:
        raise ValueError("rate incompatible with denominator")
    return round(value)


def balanced(total, groups):
    """Minimum sum of squares allowing zero per group."""
    q, r = divmod(total, groups)
    return (groups - r) * q**2 + r * (q + 1) ** 2


def squares(total, groups):
    """Extreme squared weights over positive integer partitions."""
    if groups < 0 or total < groups or (groups == 0 and total):
        raise ValueError("impossible group totals")
    if not groups:
        return 0, 0
    return balanced(total, groups), (total - groups + 1) ** 2 + groups - 1


def restricted_squares(n, k, ceiling):
    """Relax the possible allocations within the three published size strata.

    INVENTORY and claims_audit supply masses 241, 431-241 and 561-431.
    The largest label must remain for each reported slice. Each absent
    ordinary label requires at least two discarded rows.
    """
    if not (4 < k <= 29 and 320 - 2 * (28 - k) < n <= 561):
        raise ValueError("outside the three-slice proof")
    low, high = ceiling, 0
    for middle in range(4):
        tail = k - 1 - middle
        if tail > 25:
            continue
        for small in range(tail, 130 - 2 * (25 - tail) + 1):
            for mid in range(middle, 190 - 2 * (3 - middle) + 1) if middle else (0,):
                large = n - small - mid
                if not 1 <= large <= 241:
                    continue
                a, b = squares(mid, middle)
                c, d = squares(small, tail)
                # Each discarded count costs at least its square, as counts
                # are nonnegative. The largest label's cost is exact.
                loss = 241**2 - large**2 + balanced(190 - mid, 3)
                loss += balanced(130 - small, 25)
                minimum = large**2 + a + c
                maximum = min(large**2 + b + d, ceiling - loss)
                if minimum <= maximum:
                    low = min(low, minimum)
                    high = max(high, maximum)
    if low > high:
        raise ValueError("inconsistent concentration constraints")
    return low, high


def replay():
    payload = RECEIPT.read_bytes()
    if hashlib.sha256(payload).hexdigest() != DIGEST:
        raise ValueError("receipt changed, revisit the subset and stratum assumptions")
    data = json.loads(payload)
    base = data["conditions"][BASELINE]
    ordinary = base["slices"]["all"]
    pairs, unknown = base["verification"], base["open_set"]
    anchors = data["data_snapshot"]["n_anchor_faces_redetected_used"]
    g, i = pairs["n_genuine"], pairs["n_impostor"]
    within = math.comb(anchors, 2) - g - i
    total, probes = ordinary["n_queries"], unknown["n_probes"]
    # Each additional row above one per excluded label consumes >=1 pair.
    lower = total + 2 * g
    upper = lower + 2 * (within - (anchors - total - probes))
    rows = {}
    for gap in (0, 10, 20, 30):
        block = data["age_gap_holdout"][f"gap>={gap}y"] if gap else ordinary
        result = block["conditions"][BASELINE] if gap else ordinary
        n, k = block["n_queries"], block["n_identities"]
        right = count(result["rank1"], n)
        errors = n - right
        lo, hi = restricted_squares(n, k, upper) if gap else (lower, upper)
        rows[gap] = {
            "queries": n,
            "labels": k,
            "correct": right,
            "top5": count(result["rank5"], n),
            "reported_ci95": result["rank1_ci95"],
            "weight_equivalents": [n * n / hi, n * n / lo],
            "min_losses_vs_ordinary": max(0, errors - (total - rows[0]["correct"])) if gap else 0,
        }
        if gap:
            confusion = result["confusions"]
            if errors != confusion["n_errors"]:
                raise ValueError("inconsistent confusion count")
            leading = count(confusion["top_confused_pair_share"], errors)
            rows[gap]["leading_error_pair"] = leading
            # At most errors-leading losses could involve any other pair,
            # even if all of those errors were formerly correct.
            other = errors - leading
            losses = rows[gap]["min_losses_vs_ordinary"]
            rows[gap]["min_leading_losses"] = max(0, losses - other)
            rows[gap]["max_gain_without_fixing_leader"] = other / n
    tiers = {}
    for tier in ("tier1", "tier2"):
        correct, wrong = (count(ordinary[f"{key}_{tier}"], total) for key in ("correct", "wrong"))
        false = count(unknown[f"false_suggestion_{tier}"], probes)
        tiers[tier] = [correct, wrong, total - correct - wrong, false, probes - false]
    return {
        "slices": rows,
        "correct_wrong_abstain_false_withheld": tiers,
        "accepted_genuine": {x: count(pairs["tar@far" + x], g) for x in ("1e-3", "1e-2")},
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
