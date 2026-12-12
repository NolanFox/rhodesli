"""Post-run tests on the aggregate release only."""

from copy import deepcopy
from pathlib import Path

import pytest
import verify_tables as v


def test_controls_and_transitions():
    data, use = v.load(Path(__file__).resolve().parent)
    v.audit(data, use)
    for path, value in (
        (("matched", "child", "fmr", "D", 0), 1.5),
        (("transfer", "adult", "counts", "valid_g"), 0),
        (("calibration", "child", "changes", "T-D", "removed_false", 0), -2),
        (("assess_01", "G3", "counts", "A", 1), 0),
        (("transfer", "slot0", "tar", "T-A", 2), float("nan")),
    ):
        mutated = deepcopy(data)
        p = mutated
        for field in path[:-1]:
            p = p[field]
        p[path[-1]] = value
        with pytest.raises(ValueError):
            v.audit(mutated, use)
    use[0]["fallback"] += 1
    with pytest.raises(ValueError):
        v.audit(data, use)
