"""Post-hoc development arithmetic using two aggregate operating points only."""

from fractions import Fraction
from pathlib import Path

from verify_counts import METHODS, audit, load_tables


def chord(strict, loose, arm):
    """Expected TAR from mixing cutoffs at the native arm's observed loose FMR.

    For a shared set of acquired negative trials it suffices to match the
    false-accept count in expectation. This does not recover a score threshold.
    """
    for key in ("planned_g", "valid_g", "planned_i", "valid_i"):
        if strict[key] != loose[key] or loose[key] <= 0:
            raise ValueError("requires the same positive denominators")
    target = loose["false_accepts"][0]
    low, high = (r["false_accepts"][arm] for r in (strict, loose))
    if not low <= target <= high or high == low:
        raise ValueError("no unique interpolation inside the observed segment")
    weight = Fraction(target - low, high - low)
    a, b = (r["accepts"][arm] for r in (strict, loose))
    if a > b:
        raise ValueError("non-nested genuine counts")
    scale = Fraction(100, loose["planned_g"])
    base = loose["accepts"][0]
    mixed = (1 - weight) * a + weight * b
    return {
        "loose_weight": weight,
        "tar_pct": scale * mixed,
        "delta_pp": scale * (mixed - base),
        "min_delta_pp": scale * (a - base),
        "max_delta_pp": scale * (b - base),
    }


if __name__ == "__main__":
    tables = load_tables(Path(__file__).resolve().parent)
    audit(tables)
    print("POST-HOC DESCRIPTIVE. Development only. Matched in expectation only.")
    for cell in ("child", "adult"):
        strict, loose = [tables[t]["print"][cell]["counts"] for t in ("secondary", "primary")]
        for i in (1, 2):
            r = chord(strict, loose, i)
            print(
                cell,
                METHODS[i],
                r["loose_weight"],
                f"TAR {float(r['tar_pct']):.2f}% change {float(r['delta_pp']):+.2f} pp",
                f"endpoint range [{float(r['min_delta_pp']):+.2f}, {float(r['max_delta_pp']):+.2f}]",
            )
