"""Replay published development totals only. See B2_MECHANISM.md.

HDA-SynChildFaces, Falkenberg et al. (2024), doi:10.3389/frsip.2024.1308505.
Synthetic edits, upstream consent unverified. Noncommercial, no redistribution.
"""

from math import ceil, expm1, log, log1p

FAMILIES = 102
COMPLETE = 95
SLOTS = 2
# Clean rows and combined columns, each in order accept, reject, abstain.
TABLES = {
    "Adult": (195, 0, 6, 0, 0, 0, 1, 0, 2),
    "G0": (138, 41, 4, 1, 18, 0, 0, 0, 2),
    "G1": (121, 47, 3, 1, 30, 0, 0, 0, 2),
    "G2": (102, 54, 3, 1, 42, 0, 0, 0, 2),
    "G3": (74, 52, 3, 1, 72, 0, 0, 0, 2),
    "G4": (36, 44, 3, 0, 118, 1, 0, 0, 2),
}


def partition(table):
    if len(table) != 9 or any(type(x) is not int or x < 0 for x in table):
        raise ValueError("expected a nonnegative integer transition table")
    cc, cr, ca, rc, rr, ra, ac, ar, aa = table
    return dict(
        planned=sum(table),
        clean=cc + cr + ca,
        combined=cc + rc + ac,
        clean_missing=ac + ar + aa,
        combined_missing=ca + ra + aa,
        common=cc + cr + rc + rr,
        crossings=cr - rc,
        acquisition=ca - ac,
        loss=cr + ca - rc - ac,
    )


def subset_bounds(table, keep):
    """Outer bounds for net crossings in any subset of common acquisitions."""
    common = partition(table)["common"]
    if type(keep) is not int or not 0 <= keep <= common:
        raise ValueError("incompatible common subset")
    losses, gains = table[1], table[3]
    removed = common - keep
    low = max(0, losses - removed) - min(keep, gains)
    high = min(keep, losses) - max(0, gains - removed)
    return low, high


def envelope(plus, minus, total, families=FAMILIES):
    """Outer 95% bootstrap range in points, conditional on the fixed cutoff.

    For one uniform lineage draw use the mean of its equal-weight signs.
    Jensen bounds the MGF by that of one random trial. Chernoff then bounds
    each tail for the mean of independent whole-lineage draws by 1/40.
    Any positive grid value works. Rounding is outward to 0.01 point.
    """
    if any(type(k) is not int for k in (plus, minus, total, families)):
        raise ValueError("expected integer counts")
    if not (families > 0 and total > 0 and total % families == 0):
        raise ValueError("expected equally weighted clusters")
    if min(plus, minus) < 0 or plus + minus > total:
        raise ValueError("impossible transition totals")

    def upper(p, q):
        if not p:
            return 0.0 if q < total else -1.0
        if p == total:
            return 1.0

        def bound(t):
            mgf_log = log1p((p * expm1(t) + q * expm1(-t)) / total)
            return (mgf_log + log(40) / families) / t

        return min(1.0, min(bound(k / 100) for k in range(1, 501)))

    return -ceil(10000 * upper(minus, plus)) / 100, ceil(10000 * upper(plus, minus)) / 100


def age_envelope(adult, child, total):
    """Lowest possible overlap maximizes both signs at fixed difference."""
    if not (0 <= adult <= total and 0 <= child <= total):
        raise ValueError("impossible acceptance totals")
    overlap = max(0, adult + child - total)
    return envelope(adult - overlap, child - overlap, total)


def replay():
    bins = [TABLES[f"G{i}"] for i in range(5)]
    pooled = tuple(map(sum, zip(*bins)))
    adult = partition(TABLES["Adult"])
    for name, table in {**TABLES, "Pooled": pooled}.items():
        r = partition(table)
        weight = len(bins) if name == "Pooled" else 1
        n = r["planned"]
        if n != weight * SLOTS * FAMILIES:
            raise ValueError("unexpected schedule")
        gaps = [weight * adult[key] - r[key] for key in ("clean", "combined")]
        print(name, r)
        print("age clean, age damaged, excess (pp)", [round(x * 100 / n, 2) for x in (*gaps, gaps[1] - gaps[0])])
        if name != "Adult":
            print("damaged age envelope", age_envelope(weight * adult["combined"], r["combined"], n))
    _, cr, ca, rc, _, _, ac, _, _ = pooled
    weight = len(bins)
    r = partition(pooled)
    n = r["planned"]
    print("complete child crossing bounds", subset_bounds(pooled, COMPLETE * SLOTS * len(bins)))
    print("clean age envelope", age_envelope(weight * adult["clean"], r["clean"], n))
    print("loss envelope", envelope(cr + ca, rc + ac, n))
    print("crossing envelope", envelope(cr, rc, n))
    print("acquisition envelope", envelope(ca, ac, n))


if __name__ == "__main__":
    replay()
