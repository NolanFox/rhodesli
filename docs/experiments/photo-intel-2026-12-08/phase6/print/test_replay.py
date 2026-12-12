"""Fixture-only full decision replay with known file and component overlap."""

import json
from pathlib import Path

import pytest

from evaluate import evaluate
from frame import write


@pytest.fixture
def evidence(tmp_path):
    protocol = Path(__file__).with_name("PROTOCOL.md").read_bytes()
    from hashlib import sha256

    (tmp_path / "PROTOCOL.sha256").write_text(sha256(protocol).hexdigest())
    dev = [dict(a=f"d{i}", b=f"e{i}") for i in range(60)]
    # 36 edges touch development, two more connect through those edges,
    # and 36 have their own components. Only the last 36 are true positives.
    held = [(f"d{i}", f"f{i}") for i in range(36)]
    held += [(f"f{i}", f"g{i}") for i in range(2)]
    held += [(f"p{i}", f"q{i}") for i in range(36)]
    ids = [f"item{i:04d}" for i in range(90)]
    key = [dict(id=ids[i], a=a, b=b, group="held") for i, (a, b) in enumerate(held)]
    key += [dict(id=ids[i], group="random" if i < 84 else "close") for i in range(74, 90)]
    actual = [dict(a=a, b=b, m2=True, m3=i >= 38, score=float(i >= 38))
              for i, (a, b) in enumerate(held)]
    write(tmp_path / "key.json", key)
    write(tmp_path / "development.json", dev)
    write(tmp_path / "retrieval.json", {"real": dev + actual})
    write(tmp_path / "held.json", actual)
    write(tmp_path / "control_summary.json", dict(
        synthetic=dict(m2=150, m3=134, dense=135), random=dict(m2=0, m3=0, dense=0)
    ))

    def reader(name, positive):
        path = tmp_path / name
        write(path, [dict(id=code, label="SAME_PRINT" if i in positive else "SAME_SITTING")
                     for i, code in enumerate(ids)])
        return path

    return tmp_path, reader("a", range(74)), reader("b", range(38, 74)), reader("c", range(90))


def test_primary_decision_survives_unanimously_positive_third_reader(evidence):
    main = evaluate(*evidence[:3])
    alt = evaluate(*evidence)
    for result in (main, alt):
        assert result["consensus"] == dict(held=36, close=0, random=0)
        assert result["m2"]["precision"]["n"] == 74
        assert result["m2"]["endpoint_disjoint"]["precision"]["n"] == 38
        assert result["m2"]["component_disjoint"]["precision"]["n"] == 36
        assert result["m2"]["decision"] == "REJECT"
        assert result["m3"]["failed"] == ["synthetic_recall"]
        assert result["dense"]["decision"] == "ADOPT"
        assert result["dense"]["precision"]["k"] == 36
    assert alt["m2"]["secondary_majority"]["precision"]["k"] == 74
    assert alt["dense"]["secondary_majority"]["recovery"]["n"] == 74


def test_control_veto_and_incomplete_reader(evidence):
    out, a, b, c = evidence
    for path in (a, b):
        votes = json.loads(path.read_text())
        votes[74]["label"] = "SAME_PRINT"
        path.write_text(json.dumps(votes))
    assert evaluate(out, a, b)["dense"]["failed"] == ["random_consensus"]
    c.write_text(json.dumps(votes[:-1]))
    with pytest.raises(ValueError, match="incomplete"):
        evaluate(out, a, b, c)
