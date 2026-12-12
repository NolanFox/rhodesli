"""Synthetic audit frames only. Import explicitly to avoid the print frame module."""

from collections import Counter
import importlib.util
import json
from pathlib import Path
import random

import pytest


spec = importlib.util.spec_from_file_location("missed_print_frame", Path(__file__).with_name("frame.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def synthetic():
    def record(a, b, distance, geometric):
        return dict(a=a, b=b, hamming=distance, m1=distance <= 10, m2=geometric, b0=False)

    def key(rows, group):
        return [dict(a=r["b"], b=r["a"], id=f"{group}_{i}", group=group) for i, r in enumerate(rows)]

    close = []
    for g, n in enumerate([277] + [2] * 45 + [1] * 21):
        for j in range(n):
            close.append(record(f"branch_{g}_{j+1}", f"branch_{g}_{j}", 10 if len(close) < 13 else 16, False))
    close.extend(record(f"x{i}", f"y{i}", 12, False) for i in range(16))
    flags = [record(f"u{i}", f"v{i}", 8, True) for i in range(134)]
    controls = [dict(i=f"p{i}" if i < 859 else "v0", j=f"q{i}", m1=False, m2=False) for i in range(3000)]
    old = key(flags[:60], "cand") + key(close[-16:-6], "hard")
    old.extend(dict(a=f"t{i}", b=f"r{i}", id=f"rand_{i}", group="rand") for i in range(10))
    new = key(flags[60:], "held") + key(close[-6:], "close")
    new.extend(dict(a=r["j"], b=r["i"], id=f"random_{i}", group="random")
               for i, r in enumerate(controls[-10:]))
    return close, flags, controls, old, new


def test_sampling_is_canonical_disjoint_and_preserves_measurement_order():
    inputs = synthetic()
    plan = audit.inventory(*inputs)
    rows = audit.draw(plan)
    assert rows == audit.draw(audit.inventory(*(list(reversed(data)) for data in inputs)))
    assert len(rows) == 150
    study = rows[:138]
    assert [r["weight"] for r in study] == [1] * 13 + [3] * 125
    assert [r["hamming"] for r in study] == [10] * 13 + [16] * 125
    assert len(audit.pairs(study)) == 138
    old = audit.pairs(inputs[3] + inputs[4])
    assert set(audit.pairs(study)).isdisjoint(old)
    assert {(r["a"], r["b"]) for r in study} <= {(r["a"], r["b"]) for r in inputs[0]}
    ordered = sorted(audit.pairs(inputs[0][:388]))
    keyed = audit.pairs(inputs[0])
    rest = [e for e in ordered if keyed[e]["hamming"] > 10]
    assert list(audit.pairs(study[13:])) == random.Random(2026122601).sample(rest, 125)
    totals = audit.summary(plan, rows)
    assert totals["weight_sum"] == totals["eligible"] == 388
    assert totals["components"] == 67 and totals["largest_component"] == 277
    assert "branch_" not in json.dumps(totals)
    assert "draw" not in audit.summary(plan)


def test_controls_never_reuse_an_endpoint_or_supply_a_false_rescan_target():
    inputs = synthetic()
    controls = audit.draw(audit.inventory(*inputs))[138:]
    assert Counter(r["group"] for r in controls) == {"null": 6, "rescan": 6}
    assert all("b" in r for r in controls[:6])
    assert all("b" not in r for r in controls[6:])
    files = {r[k] for r in controls for k in ("a", "b") if k in r}
    assert len(files) == 18
    assert files.isdisjoint(r[k] for rows in (inputs[0], inputs[1], inputs[3], inputs[4])
                            for r in rows for k in ("a", "b"))
    with pytest.raises(ValueError, match="disjoint"):
        audit.controls_from([("shared", str(i)) for i in range(50)])


def test_graph_includes_bridges_and_has_stable_representatives():
    pairs = [("x", "y"), ("b", "a"), ("x", "b"), ("e", "d")]
    graph = audit.component_names(pairs)
    assert graph == audit.component_names(reversed(pairs))
    assert graph["x"] == graph["y"] == graph["b"] == "a"
    assert graph["d"] == graph["e"] == "d"


@pytest.mark.parametrize("problem", [
    "reversed", "self", "distance", "m1", "accepted", "duplicate_id",
    "bad_group", "reused", "foreign", "control", "count", "stratum", "unsafe",
])
def test_reject_inventory_drift(problem):
    close, flags, controls, old, new = synthetic()
    if problem == "reversed":
        close[1].update(a=close[0]["b"], b=close[0]["a"])
    elif problem == "self":
        close[0]["a"] = close[0]["b"]
    elif problem == "distance":
        close[20]["hamming"] = 17
    elif problem == "m1":
        close[0]["m1"] = False
    elif problem == "accepted":
        flags[0]["m2"] = False
    elif problem == "duplicate_id":
        old[1]["id"] = old[0]["id"]
    elif problem == "bad_group":
        new[0]["group"] = "random"
    elif problem == "reused":
        new[0].update(a=old[0]["b"], b=old[0]["a"])
    elif problem == "foreign":
        old[60]["a"] = "foreign"
    elif problem == "control":
        controls[0]["i"] = "v0"
    elif problem == "count":
        close.pop()
    elif problem == "stratum":
        close[0].update(hamming=14, m1=False)
    else:
        flags[0]["a"] = "../bad"
    with pytest.raises(ValueError):
        audit.inventory(close, flags, controls, old, new)


def test_freeze_binds_actual_protocol(tmp_path, monkeypatch):
    import hashlib

    text = b"synthetic design"
    digest = hashlib.sha256(text).hexdigest()
    monkeypatch.setattr(audit, "PROTOCOL", digest)
    path = tmp_path / "PROTOCOL.md"
    receipt = tmp_path / "PROTOCOL.sha256"
    path.write_bytes(text)
    receipt.write_text(f"{digest}  PROTOCOL.md\n")
    audit.verify_freeze(receipt)
    path.write_text("modified")
    with pytest.raises(ValueError, match="changed"):
        audit.verify_freeze(receipt)
    receipt.write_text("stale")
    with pytest.raises(ValueError, match="freeze"):
        audit.verify_freeze(receipt)
