"""Synthetic software checks. No archive files or reader material required."""

from collections import Counter
import json

import numpy as np
import pytest

import route_prepare as prepare
import route_score as score
import route_stats as stats
from route_stats import DOC, PHOTO, UNSURE


def population(n=400):
    return [
        dict(a=f"block{i}.png", sha256=f"{i:064x}", T=0.8 if i < 100 else 0.1)
        for i in range(n)
    ]


def synthetic():
    rows = prepare.choose(population())
    truth = {}
    remaining = Counter(development=12, held=28)
    for i, row in enumerate(rows):
        code = f"{i:08d}"
        is_document = row["stratum"] == "high" and remaining[row["group"]] > 0
        if is_document:
            remaining[row["group"]] -= 1
        truth[code] = DOC if is_document else PHOTO
        row.update(id=code, S=float(is_document))
    return rows, truth


def test_tone_and_glyph_runs_in_both_orientations():
    image = np.full((800, 800, 3), 255, np.uint8)
    assert prepare.tone(image) == 1
    assert prepare.tone(np.zeros_like(image)) == 0
    assert prepare.structure(image, 1) == 0.25
    image[:, :, 2] = 0
    assert prepare.tone(image) == 0
    image.fill(255)
    for y in range(80, 680, 100):
        for x in range(100, 550, 25):
            image[y:y + 14, x:x + 15] = 0
    for pixels in (image, np.rot90(image).copy()):
        tone = prepare.tone(pixels)
        assert prepare.structure(pixels, tone) == pytest.approx(0.25 * tone + 0.55)


def test_frame_removes_flag_components_and_byte_copies(tmp_path, monkeypatch):
    flags = []
    for i in range(135):
        (tmp_path / f"{i}.png").write_bytes(str(i).encode())
        if i:
            flags.append(dict(a=f"{i - 1}.png", b=f"{i}.png", m2=True, b0=False))
    for name, value in (("copy.jpg", b"1"), ("ok.PNG", b"x"), ("other.jpg", b"x"), ("bad.png", b"!")):
        (tmp_path / name).write_bytes(value)

    def decode(path):
        if path.name == "bad.png":
            raise OSError
        return np.zeros((3, 3, 3), np.uint8)

    monkeypatch.setattr(prepare, "decode", decode)
    pool, counts = prepare.frame(tmp_path, flags)
    assert [r["a"] for r in pool] == ["ok.PNG"]
    assert counts == dict(input=139, flagged_endpoints=135, endpoint_copies=1, duplicates=1, unreadable=1)
    with pytest.raises(ValueError, match="134"):
        prepare.frame(tmp_path, flags[:-1])
    flags[0]["b0"] = True
    with pytest.raises(ValueError, match="nonidentical"):
        prepare.frame(tmp_path, flags)


def test_draw_sizes_weights_and_no_crossing():
    rows, _ = synthetic()
    score.validate_key(rows)
    assert prepare.choose(population()) == prepare.choose(population()[::-1])
    assert {r["stratum"]: r["N_h"] for r in rows} == {"high": 100, "low": 300}
    assert Counter(r["group"] for r in rows) == {"development": 48, "held": 144, "control": 8}
    assert len({r["a"] for r in rows}) == 196
    assert {r["stratum"]: r["N_h"] for r in prepare.choose(population(401))} == {"high": 101, "low": 300}
    with pytest.raises(ValueError, match="UNDERPOWERED"):
        prepare.choose(population(388))
    rows[24]["sha256"] = rows[0]["sha256"]
    with pytest.raises(ValueError, match="crosses"):
        score.validate_key(rows)


def test_exact_five_percent_threshold_and_strictest_tie():
    rows = [dict(id=i, N_h=100, T=0.5 if i < 2 else 0) for i in range(21)]
    truth = {i: DOC if i == 0 else PHOTO for i in range(21)}
    assert stats.choose_threshold(rows, truth, "T") == 20
    assert stats.choose_threshold(rows[:-1], truth, "T") == 41
    assert stats.choose_threshold(rows[1:], truth, "T") == 41


def test_diversion_precision_penalizes_nonconsensus_with_design_weights():
    rows = [
        dict(id=i, stratum=h, N_h=100 if h == "high" else 300, T=0, S=1)
        for i, h in enumerate(("high", "high", "low", "low"))
    ]
    a = dict(enumerate([DOC, PHOTO, PHOTO, "OTHER"]))
    b = dict(enumerate([DOC, PHOTO, DOC, "OTHER"]))
    c = dict(enumerate([PHOTO, PHOTO, "OTHER", PHOTO]))
    truth = score.consensus(rows, a, b)
    assert truth == {0: DOC, 1: PHOTO, 2: UNSURE, 3: "OTHER"}
    assert score.consensus(rows, a, b, c) == truth
    report = stats.rates(rows, truth, {"T": 1, "S": 40})
    assert report["S"]["precision"]["value"] == 1 / 8
    assert report["S"]["precision"]["effective_n"] == pytest.approx(3.2)
    assert report["S"]["photo_false_diversion"]["n"] == 1
    assert report["S_minus_T"]["precision"]["value"] is None
    assert score.agreement(rows, a, b)["matches"] == 3


def test_development_extract_and_bad_readings(tmp_path):
    rows, votes = synthetic()
    key, extract = tmp_path / "key.json", tmp_path / "development.json"
    key.write_text(json.dumps(rows))
    score.split(rows, votes, key, extract)
    dev = [r for r in rows if r["group"] == "development"]
    assert len(score.read_votes(extract, dev)) == 48
    with pytest.raises(FileExistsError):
        score.split(rows, votes, key, extract)
    with pytest.raises(ValueError, match="missing"):
        score.read_votes(extract, rows)
    records = json.loads(extract.read_text())
    for change in ({"id": records[1]["id"]}, {"id": "foreign"}, {"label": "other"}, {"extra": True}):
        extract.write_text(json.dumps([{**records[0], **change}, *records[1:]]))
        with pytest.raises(ValueError):
            score.read_votes(extract, dev)


def test_lock_ignores_held_and_binds_exact_development_votes():
    rows, votes = synthetic()
    dev = {r["id"]: votes[r["id"]] for r in rows if r["group"] == "development"}
    frozen = score.lock(rows, dev, dev, "key")
    assert frozen == score.lock(rows, votes, votes, "key")
    assert frozen["threshold_numerators"] == {"T": 41, "S": 40}
    with pytest.raises(ValueError, match="replay"):
        score.evaluate(rows, votes, votes, "new-key", frozen)
    changed = {**votes, next(iter(dev)): PHOTO}
    with pytest.raises(ValueError, match="replay"):
        score.evaluate(rows, votes, changed, "key", frozen)


def test_paired_bootstrap_and_gates():
    rows, votes = synthetic()
    frozen = score.lock(rows, votes, votes, "key")
    result = score.evaluate(rows, votes, votes, "key", json.loads(json.dumps(frozen)))
    assert result["decision"]["verdict"] == "ADOPT"
    assert result["repeatability"]["sonnet"] == {"matches": 4, "pairs": 4}
    held = result["primary"]
    assert held["S"]["diversions"] == 28
    assert held["T"]["precision"]["undefined_draws"] == 10_000
    assert held["S_minus_T"]["capture"]["bootstrap95"] == [1, 1]
    assert 0 < result["decision"]["photo_false_diversion_upper"] < 0.05
    held["S_minus_T"]["capture"]["bootstrap95"][0] = 0
    assert stats.decision(held, True)["verdict"] == "REJECT"
    held["S"]["precision"]["valid_draws"] = 9499
    assert stats.decision(held, True)["verdict"] == "UNDERPOWERED"


def test_no_class_and_secondary_reader_cannot_change_decision(monkeypatch):
    rows, votes = synthetic()
    monkeypatch.setattr(stats, "DRAWS", 100)
    all_photos = dict.fromkeys(votes, PHOTO)
    frozen = score.lock(rows, all_photos, votes, "key")
    report = score.evaluate(rows, all_photos, votes, "key", frozen, third=votes)
    assert frozen["threshold_numerators"] == {"S": 41, "T": 41}
    assert report["decision"]["verdict"] == "UNDERPOWERED"
    assert report["primary"]["S"]["capture"]["bootstrap95"] is None
    assert report["sensitivity_only"]["S"]["capture"]["value"] == 0
    assert score.agreement(rows, all_photos, all_photos)["kappa"] is None


@pytest.mark.parametrize("high,low,verdict", [
    (14, 0, "UNDERPOWERED"),
    (15, 0, "REJECT"),
    (16, 0, "ADOPT"),
    (15, 1, "REJECT"),
])
def test_perfect_sample_can_fail_support_or_effective_precision_bound(high, low, verdict):
    """A zero-width bootstrap at 100% cannot replace the weighted Wilson bound."""
    rows, _ = synthetic()
    left = {"high": high, "low": low}
    held = [r for r in rows if r["group"] == "held"]
    truth = {}
    for row in held:
        h = row["stratum"]
        is_document = left[h] > 0
        left[h] -= int(is_document)
        row["S"] = float(is_document)
        truth[row["id"]] = DOC if is_document else PHOTO
    report = stats.rates(held, truth, {"T": 41, "S": 40}, bootstrap=True)
    precision = report["S"]["precision"]
    assert precision["bootstrap95"] == [1, 1]
    assert precision["effective_n"] == pytest.approx((high + 3 * low) ** 2 / (high + 9 * low))
    result = stats.decision(report, True)
    assert result["verdict"] == verdict
    if verdict == "REJECT":
        assert result["gates"] == dict(precision=False, photo_false_diversion=True, capture=True, capture_gain=True)
