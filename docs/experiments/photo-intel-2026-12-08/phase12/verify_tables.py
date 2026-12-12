"""Replay the R12 decision and aggregate accounting using only the two CSV files."""

import csv
from pathlib import Path
from check_aggregates import ARMS, CHANGES, D, KEYS, RATES, audit, require


def load(folder):
    expected = {
        "calibration": KEYS,
        "transfer": KEYS,
        "matched": ("child",),
        **{
            f"{p}_strict_{k}": KEYS
            for p in ("cal", "assess")
            for k in ("1pct", "0.1pct")
        },
    }
    tables = {
        tag: {
            g: {"counts": dict(accepts=[None, None], false_accepts=[None, None])}
            for g in groups
        }
        for tag, groups in expected.items()
    }
    seen = set()
    for file in ("rates.csv", "contrasts.csv"):
        with (folder / file).open(newline="", encoding="ascii") as handle:
            for r in csv.DictReader(handle):
                tag, group = r["setting"], r["target"]
                arm = r.get("arm", "delta")
                require(arm in (ARMS if file == "rates.csv" else ("delta",)), "arm")
                key = tag, group, arm
                require(key not in seen, "duplicate")
                seen.add(key)
                cell = tables[tag][group]
                counts = cell["counts"]

                def interval(field):
                    suffix = ("",) if "_strict_" in tag else ("", "_lo", "_hi")
                    return [float(r[field + s]) for s in suffix]

                for field in RATES:
                    cell.setdefault(field, {})[arm] = interval(field)
                if arm == "delta":
                    cell["transitions"] = {key: interval(key) for key in CHANGES}
                    for name in CHANGES:
                        counts[name] = cell["transitions"][name][0]
                else:
                    for field in D:
                        val = int(r[field])
                        require(
                            counts.setdefault(field, val) == val, "unpaired denominator"
                        )
                    for field in ("accepts", "false_accepts"):
                        counts[field][ARMS.index(arm)] = float(r[field])
                    for field in ("coverage", "negative_coverage"):
                        val = interval(field)
                        require(cell.setdefault(field, val) == val, "changed coverage")
    require(len(seen) == 165, "incomplete tables")
    return tables


def replay(folder):
    tables = load(folder)
    data = {
        "calibration": tables["calibration"],
        "transfer": tables["transfer"],
        "matched": tables["matched"]["child"],
        "secondary": [
            [tables[f"{p}_strict_{k}"] for k in ("1pct", "0.1pct")]
            for p in ("cal", "assess")
        ],
        "acquisition": [
            {"probes": 407, "references": 33},
            {"probes": 816, "references": 68},
        ],
    }
    return audit(data)


if __name__ == "__main__":
    print("Aggregate development verdict", replay(Path(__file__).resolve().parent))
