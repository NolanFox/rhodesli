"""Apply the December 1 top-card rule to a saved photographic distance matrix."""

import argparse
import hashlib
import json
from pathlib import Path

from scripts.evaluate_review_retrieval import DISPLAY_DISTANCE, Probe, _shown


def replay(matrix):
    protocol_sha = hashlib.sha256(Path(__file__).with_name("multiple_sittings.json").read_bytes()).hexdigest()
    if matrix["protocol_sha256"] != protocol_sha or matrix["cutoff"] != DISPLAY_DISTANCE:
        raise ValueError("Expected the frozen multiple-sittings protocol and distance cutoff.")
    results = []
    for row in matrix["ranks"]["minimum"]:
        ranked = row["ranked"]
        best = ranked[0] if ranked else None
        gap = round(ranked[1]["distance"] - best["distance"], 8) if len(ranked) >= 2 else None
        probe = Probe(
            mated=row["mate_present"],
            rank=row["true_rank"],
            best_distance=best["distance"] if best else None,
            margin=gap,
            same_family_error=bool(
                row["probe"] == "william-probe" and best and best["person"] == "Jesse Sharpe Barnes"
            ),
            slices=(),
        )
        results.append(
            dict(
                probe=row["probe"],
                condition="withheld" if row["withheld"] else ("present" if probe.mated else "naturally_absent"),
                nearest=best["person"] if best else None,
                gap=gap,
                correct_top=probe.correct,
                distance_only=_shown(probe, None),
                distance_and_margin=_shown(probe, 0.10),
                eligible_all_cards=len(row["offered"]),
            )
        )
    return dict(arm="expanded minimum", cutoff_exclusive=DISPLAY_DISTANCE, gap_inclusive=0.10, rows=results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("matrix", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    payload = args.matrix.read_bytes()
    result = dict(input_sha256=hashlib.sha256(payload).hexdigest(), **replay(json.loads(payload)))
    with args.output.open("x") as handle:
        handle.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
