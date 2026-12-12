"""Synthetic pixels, invented populations and mock readings only."""
from collections import Counter
import importlib.util
import itertools
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

spec = importlib.util.spec_from_file_location("misses_score", Path(__file__).with_name("score.py"))
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)
measure = score.measure


def test_reference_and_rescan(tmp_path):
    image = np.full((501, 1000), 100, np.uint8)
    path = tmp_path / "reference.png"
    assert cv2.imwrite(str(path), image)
    ref = measure.reference(path)
    assert ref.shape == (401, 800)
    derived = tmp_path / "rescan.jpg"
    derived.write_bytes(measure.rescan(ref))
    small = measure.reference(derived)
    assert small.shape == (289, 576)
    assert np.unique(small).tolist() == [int(255 * (100/255)**.9)]
    path.write_bytes(b"")
    with pytest.raises(ValueError):
        measure.reference(path)


def test_rootsift_and_abstention():
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    image = np.random.default_rng(7).integers(0, 256, (400, 480), dtype=np.uint8)
    feat = measure.features(image)
    np.testing.assert_allclose((feat[2] ** 2).sum(axis=1), 1, atol=1e-6)
    assert measure.fit(feat, feat)["candidate"]
    blank = measure.features(np.zeros_like(image))
    assert measure.fit(blank, feat) == dict(geometry=False, tiles=0, score=None, candidate=False)


@pytest.mark.parametrize("matrix,n,f,ok", [
    (np.eye(3), 40, .30, True), (np.eye(3), 39, .5, False), (np.eye(3), 90, .299, False),
    (np.diag([1, 1, 0]), 90, .9, False), (np.diag([1, .19, 1]), 90, .9, False),
    (np.diag([6, 1, 1]), 90, .9, False), (np.eye(3)*np.nan, 50, .8, False)])
def test_geometry(matrix, n, f, ok):
    assert measure.valid(matrix, n, f) is ok


@pytest.mark.parametrize("tiles,value,expected", [(7, 1., False), (8, .275, True),
                                                  (9, np.nextafter(.275, 0).item(), False)])
def test_unrounded_threshold(monkeypatch, tiles, value, expected):
    points = np.random.default_rng(2).random((50, 2), dtype=np.float32) * 100
    feat = (None, points, np.eye(50, dtype=np.float32))
    monkeypatch.setattr(measure.dense, "_aligned", lambda *args: dict(tiles=tiles, score=value))
    r = measure.fit(feat, feat)
    assert r["geometry"] and r["candidate"] is expected
    assert (r["score"] is None) == (tiles < 8)


def test_votes_and_agreement():
    labels = score.LABELS
    rows = [dict(id=str(i), label=label) for i, label in enumerate(labels)]
    ids = {r["id"] for r in rows}
    a = score.votes(rows[::-1], ids)
    b = {i: labels[0] for i in ids}
    for bad in (rows[:-1], rows + rows[:1], rows[:3] + rows[:1],
                rows[:3] + [dict(id="3", label="OTHER")], rows[:3] + [dict(id="4", label=labels[0])]):
        with pytest.raises(ValueError):
            score.votes(bad, ids)
    assert score.agreement(b, b, ids)["kappa"] is None
    assert score.agreement(a, a, ids)["kappa"] == 1
    stats = score.agreement(a, b, ids)
    assert stats["unsure"] == 1 and stats["kappa"] == 0 and stats["disagreements"] == 3


def test_exact_bounds_against_enumeration():
    for n in (0, 3, 6, 10):
        samples = list(itertools.combinations(range(10), n))
        distributions = [Counter(sum(i < k for i in s) for s in samples) for k in range(11)]
        for x in range(n+1):
            kept = [k for k, d in enumerate(distributions)
                    if 40*min(sum(d[j] for j in range(x+1)), sum(d[j] for j in range(x, n+1)))
                    >= len(samples)]
            assert score.bounds(10, n, x) == [min(kept), max(kept)]
    assert score.bounds(375, 125, 0)[1] > 0
    assert score.bounds(40, 1, 0) == [0, 39]


def study_row(i, census, selected, y):
    return dict(component=str(i % 10), largest=i % 10 == 0, y=y, m1=census, incumbent=False,
                candidate=selected, id=str(i), group="census" if census else "sample",
                weight=1 if census else 3)


def test_weights_denominators_and_discordance():
    study = [study_row(0, True, False, True), study_row(1, False, True, True),
             study_row(2, False, True, False)]
    full = study + [study_row(3, False, True, False)]*4
    p = score.points(study, full)
    assert p["queue"] == dict(candidate=6, m1=1, incumbent=0)
    assert p["estimates"]["missed"] == 4
    assert p["estimates"]["prevalence"] == 4/7
    assert p["estimates"]["delta_capture"] == .5
    assert p["estimates"]["delta_precision"] == -.5
    assert p["estimates"]["delta_yield"] == 2
    assert p["estimates"]["incumbent_precision"] is None
    assert p["estimates"]["incumbent_capture"] == 0
    assert p["discordant"]["gains"]["positive_components"] == 1
    assert p["discordant"]["losses"]["weighted_positives"] == 1
    exact = score.finite(study, full)
    assert exact["m1"]["precision"] == [1, 1]
    assert exact["incumbent"]["precision"] is None
    assert exact["candidate"]["total"] == score.bounds(6, 2, 1)
    assert exact["missed"]["total"] == [v+1 for v in score.bounds(6, 2, 1)]


def test_bootstrap_undefined_and_shared_draws():
    study = [study_row(i, i < 3, i < 3, i < 2) for i in range(7)]
    boot = score.component_intervals(study)
    assert boot == score.component_intervals(study[::-1])
    assert boot["delta_precision"]["interval"] == [0, 0]
    assert boot["delta_yield"] == dict(valid=10000, interval=[0, 0])
    assert boot["incumbent_precision"] == dict(valid=0, interval=None)
    assert 0 < boot["candidate_capture"]["valid"] < 10000
    assert boot["candidate_capture"]["interval"] == [1, 1]
    one = score.component_intervals(study[:1])
    assert one["missed"]["interval"] == [388, 388]


def panel():
    study = [study_row(i, i < 13, i >= 13, i >= 13) for i in range(138)]
    full = study + [study_row(i, False, True, True) for i in range(138, 388)]
    controls = [dict(group=g, candidate=g == "rescan", id=g+str(i), y=g == "rescan")
                for g in ("null", "rescan") for i in range(6)]
    rows = study + controls
    reading = {r["id"]: score.POSITIVE if r["y"] else "DIFFERENT" for r in rows}
    return rows, full, reading


def test_controls_power_and_decision():
    rows, full, read = panel()
    primary = score.evaluate(rows, full, [read, read], True)
    assert primary["decision"]["verdict"] == "PRIORITIZE_OFFLINE"
    assert primary["main"]["estimates"]["missed"] == 375
    assert primary["main"]["audited"]["audited"] == 138
    assert primary["outside_largest"]["audited"]["audited"] == 124
    assert primary["inside_largest"]["census"]["audited"] == 2
    primary["bootstrap"]["delta_yield"]["interval"][0] = 0
    args = [primary[k] for k in ("main", "finite", "bootstrap", "controls")]
    assert score.decision(*args)["verdict"] == "REJECT"
    primary["bootstrap"]["candidate_precision"]["valid"] = 9499
    assert score.decision(*args)["verdict"] == "UNDERPOWERED"
    rows[-1]["candidate"] = False
    assert score.controls(rows)["pass"]
    rows[-2]["candidate"] = False
    assert score.evaluate(rows, full, [read, read], True)["decision"]["verdict"] == "CONTROL_FAILURE"
    rows[-2]["candidate"] = True
    read["null0"] = score.POSITIVE
    assert score.evaluate(rows, full, [read, read], True)["decision"]["control_warning"]


def test_empty_sample_and_sensitivity():
    rows, full, read = panel()
    other = {r["id"]: "UNSURE" if r.get("weight") else read[r["id"]] for r in rows}
    for r in full:
        r["candidate"] = False
    primary = score.evaluate(rows, full, [read, other], True)
    assert primary["decision"]["verdict"] == "UNDERPOWERED"
    assert {"empty selection", "zero positives"} <= set(primary["decision"]["underpowered_reasons"])
    assert primary["main"]["estimates"]["incumbent_capture"] is None
    assert primary["finite"]["missed"]["total"][1] > 0
    secondary = score.evaluate(rows, full, [read, other, read], False)
    assert "decision" not in secondary and secondary["main"]["audited"]["positives"] == 125
    json.dumps([primary, secondary], allow_nan=False)


def test_private_replay_and_tamper_detection(tmp_path, monkeypatch):
    """Run the CLI's scoring path against synthetic data, including packet verification."""
    rows, full, read = panel()
    folder = tmp_path / "sheets"
    folder.mkdir()
    monkeypatch.setattr(score, "HERE", tmp_path)
    controls = rows[138:]
    for i, row in enumerate(full + controls):
        row.update(a=f"left{i}", b=f"right{i}", geometry=True, tiles=12, score=float(row["candidate"]))
    predictions = [{k: v for k, v in r.items() if k not in {"id", "weight", "y"}} for r in full + controls]
    measure.write(tmp_path / "predictions.json", predictions)
    pages, keys, readings = [], [], []
    image = measure.Image.new("RGB", (1600, 100), "white")
    for i, r in enumerate(rows):
        code = "".join(measure.packet.ALPHABET[(i // (10**j)) % 10] for j in range(8))
        sheet = f"sheet-{i//3+1:03d}.jpg"
        if i % 3 == 0:
            image.save(folder / sheet, quality=94)
            pages.append(dict(sheet=sheet, ids=[], sha256=measure.digest(folder / sheet)))
        pages[-1]["ids"].append(code)
        key = dict(a=r["a"], b=r["b"], id=code, group=r["group"], sheet=sheet, flipped=True)
        if "weight" in r:
            key["weight"] = r["weight"]
        keys.append(key)
        readings.append(dict(id=code, label=read[r["id"]]))
    measure.write(tmp_path / "key.json", keys)
    measure.write(tmp_path / "manifest.json", dict(mode="pair", sheets=pages))
    instructions = tmp_path / "INSTRUCTIONS.md"
    instructions.write_text(measure.INSTRUCTIONS)
    measure.write(tmp_path / "LOCK.json", measure.lock(tmp_path))
    paths = [tmp_path / f"reader{i}.json" for i in range(3)]
    for i, path in enumerate(paths):
        measure.write(path, readings[i:] + readings[:i])
    report = score.score(tmp_path, paths)
    assert report["primary"]["decision"]["verdict"] == "PRIORITIZE_OFFLINE"
    assert report["primary"]["main"] == report["sensitivity"]["main"]
    assert len(report["agreement"]) == 3
    output = json.dumps(report, allow_nan=False)
    assert all(k["id"] not in output and k["a"] not in output for k in keys)
    with pytest.raises(ValueError, match="Repeated reader"):
        score.score(tmp_path, [paths[0], paths[0]])
    with pytest.raises(ValueError, match="primaries"):
        score.score(tmp_path, paths[:1])
    instructions.write_text("changed")
    with pytest.raises(ValueError, match="Lock mismatch"):
        score.score(tmp_path, paths[:2])
    (folder / sheet).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Manifest mismatch"):
        measure.verify_packet(tmp_path)


def test_build_keeps_control_predictions_out_of_key(tmp_path, monkeypatch):
    """Prediction updates on controls must not mutate the draw used for packet construction."""
    raw, out = tmp_path / "raw", tmp_path / "private"
    raw.mkdir()
    out.mkdir()
    pixels = np.full((40, 40), 80, dtype=np.uint8)
    assert cv2.imwrite(str(raw / "first.png"), pixels)
    assert cv2.imwrite(str(raw / "second.png"), pixels)
    base = dict(a="first.png", b="second.png")
    study = [dict(base, hamming=9, component="block") for _ in range(138)]
    controls = [dict(base, group="null") for _ in range(6)]
    controls += [dict(a="first.png", group="rescan") for _ in range(6)]
    draw = [dict(r, group="census", weight=1) for r in study] + controls
    monkeypatch.setattr(measure.frame, "load", lambda *_: dict(census=study, sample_pool=[], largest="block"))
    monkeypatch.setattr(measure.frame, "draw", lambda _: draw)
    monkeypatch.setattr(measure.packet, "_sheet", lambda *_: measure.Image.new("RGB", (1600, 100)))
    measure.run(out, None, None, raw)
    key = measure.verify_packet(out)
    predictions = measure.read(out / "predictions.json")
    assert all("candidate" in r for r in predictions)
    assert all("candidate" not in r for r in key)
    assert sum(r["group"] in ("rescan", "null") for r in key) == 12
    key[0]["score"] = 0
    (out / "key.json").write_text(json.dumps(key))
    with pytest.raises(ValueError, match="Predictions must stay separate"):
        measure.verify_packet(out)
