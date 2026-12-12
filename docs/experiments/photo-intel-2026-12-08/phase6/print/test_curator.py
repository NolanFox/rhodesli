"""Offline synthetic checks of selection, joins and private queue custody."""

import csv
import json
from math import nextafter

import pytest

import curator


def fixture():
    real = [dict(a=f"z{i}", b=f"a{i}", m2=True, b0=False) for i in range(134)]
    scores = {}
    for split, start, size, keep in (("development", 0, 60, 40), ("held", 60, 74, 43)):
        scores[split] = [
            dict(row, score=(0.275, 0.5, 0.75)[i % 3] if i < keep else nextafter(0.275, 0))
            for i, row in enumerate(real[start:start + size])
        ]
    return real, scores


def test_exact_boundaries_and_raw_values():
    low, middle, high = curator.BANDS
    assert [curator.band(x) for x in (0, nextafter(.275, 0), .275, nextafter(.5, 0), .5,
                                      nextafter(.75, 0), .75, 1)] == [
        None, None, low, low, middle, middle, high, high
    ]
    for x in (-1, 1.01, float("nan"), float("inf"), True, "0.5"):
        with pytest.raises(ValueError):
            curator.band(x)


def test_full_coverage_and_counts_without_private_fields():
    selected, counts = curator.select(*fixture())
    assert len(selected) == counts["retained"] == 83
    assert counts["scored"] == 134
    assert [r["score"] for r in selected] == sorted((r["score"] for r in selected), reverse=True)
    assert list(counts["splits"]["development"]["bands"].values()) == [14, 13, 13]
    assert list(counts["splits"]["held"]["bands"].values()) == [15, 14, 14]
    assert all("primary_consensus" not in row and "id" not in row for row in selected)
    assert all(row["a"] not in json.dumps(counts) for row in selected)


@pytest.mark.parametrize("defect", ["missing", "duplicate", "overlap", "unknown", "direction", "retention"])
def test_reject_changed_frame(defect):
    real, scores = fixture()
    rows = scores["held"]
    if defect == "missing":
        rows.pop()
    elif defect == "duplicate":
        rows[-1].update(a=rows[0]["b"], b=rows[0]["a"])
    elif defect == "overlap":
        rows[0] = scores["development"][0]
    elif defect == "unknown":
        rows[0]["b"] = "outside"
    elif defect == "direction":
        rows[0].update(a=rows[0]["b"], b=rows[0]["a"])
    else:
        rows[-1]["score"] = 0.275
    with pytest.raises(ValueError):
        curator.select(real, scores)


def test_context_reverses_keys_excludes_controls_and_preserves_scores(tmp_path):
    real, scores = fixture()
    selected, _ = curator.select(real, scores)
    votes = {}
    for split, rows in scores.items():
        key = [dict(id=i, group="sample", a=r["b"], b=r["a"]) for i, r in enumerate(rows)]
        key.append(dict(id=-1, group="control", a="control1", b="control2"))
        first = [dict(id=k["id"], label="DIFFERENT", reason="private note") for k in key]
        second = [dict(id=k["id"], label="SAME_PRINT" if k["id"] == 0 else "DIFFERENT") for k in key]
        votes[split] = curator.context(key, "sample", rows, first, second[::-1])
        assert len(votes[split]) == len(rows)
        with pytest.raises(ValueError):
            curator.context(key, "sample", rows, first[:-1], second)
        with pytest.raises(ValueError):
            curator.context(key, "sample", rows, first, second + second[:1])
        with pytest.raises(ValueError):
            curator.context(key, "sample", rows[:-1], first, second)

    curator.write_private(tmp_path, selected, votes)
    path = tmp_path / "curator-review.tsv"
    assert path.stat().st_mode & 0o077 == 0
    assert "private note" not in path.read_text()
    with path.open(newline="") as f:
        records = list(csv.DictReader(f, delimiter="\t"))
    assert len(records) == 83
    assert {r["review_status"] for r in records} == {"PENDING_HUMAN_REVIEW"}
    assert sum(r["primary_consensus"] == "SPLIT" for r in records) == 2
    assert all(r["a"] == s["a"] and r["b"] == s["b"] and float(r["score"]) == s["score"]
               for r, s in zip(records, selected, strict=True))
    curator.write_private(tmp_path, selected, votes)
    path.write_text("edited")
    with pytest.raises(ValueError, match="refusing"):
        curator.write_private(tmp_path, selected, votes)
    assert path.read_text() == "edited"


def test_private_destination_and_table_integrity(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(ValueError, match="outside Git"):
        curator.write_private(tmp_path, [], {})
    for name in ("../example", "bad\tcell", "=1+1", "x\ny"):
        with pytest.raises(ValueError):
            curator.index([dict(a=name, b="other")])
