"""All synthetic image buffers stay in memory."""

import json
import stat
from hashlib import sha256
from io import BytesIO

import cv2
import numpy as np
import pytest
from PIL import Image

import border
from border import score


def test_synthetic_margin_comparisons():
    results = []
    for seed in range(5):
        rng = np.random.default_rng(seed)
        scene = np.clip(
            cv2.resize(rng.normal(115, 42, (40, 60)), (720, 480)) + rng.normal(0, 7, (480, 720)),
            0,
            255,
        ).astype(np.uint8)
        card = cv2.copyMakeBorder(scene, 27, 27, 27, 27, cv2.BORDER_CONSTANT, value=226)
        angle = cv2.getRotationMatrix2D((387, 267), 1.15, 1)
        skew = cv2.warpAffine(card, angle, card.shape[::-1], borderValue=43)
        mount = cv2.copyMakeBorder(card, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=50)
        positives = [card, skew, mount, card[17:, :-9]]
        negatives = [
            scene,
            np.full_like(card, 245),
            card[27:],
            np.clip(scene.astype(int) + 95, 0, 255).astype(np.uint8),
        ]
        p = np.array(list(map(score, positives)))
        n = np.array(list(map(score, negatives)))
        assert np.isfinite(p).all() and np.isfinite(n).all()
        assert np.allclose(score(np.rot90(card)), score(card))
        results.append((p[:, None, :] > n[None, :, :]).sum(axis=(0, 1)))
    assert np.sum(results, axis=0).tolist() == [80, 43]


def test_center_ignored():
    card = np.full((400, 600), 222, np.uint8)
    before = score(card)
    card[90:-90, 90:-90] = 0
    assert score(card) == before


def test_measured_bytes_verified(monkeypatch, tmp_path):
    buf = BytesIO()
    Image.new("L", (1600, 1000), 210).save(buf, "JPEG")
    path = tmp_path / "source"
    raw = buf.getvalue()
    monkeypatch.setattr(type(path), "read_bytes", lambda s: raw)
    monkeypatch.setattr(type(path), "is_file", lambda s: True)
    row = dict(base=path.name, sha=sha256(raw).hexdigest())
    assert np.isfinite(border.measure(row, tmp_path)).all()
    with pytest.raises(ValueError):
        border.measure(dict(row, sha="invalid"), tmp_path)
    with pytest.raises(ValueError):
        border.measure(dict(row, base="../escape"), tmp_path)


def test_private_replay_and_default_cli(tmp_path, monkeypatch, capsys):
    raw = tmp_path / "originals"
    raw.mkdir()
    records = {f"item{i}": dict(base=f"scan{i}", sha=f"{i:064x}") for i in reversed(range(42))}
    prior = dict(blind=["item0"], suffix=["item1"], ink=["item2"])
    eligible = tmp_path / "pool"
    exclusions = tmp_path / "prior"
    eligible.write_text(json.dumps(records))
    exclusions.write_text(json.dumps(prior))
    monkeypatch.setattr(border, "measure", lambda row, folder: (1.0, -int(row["sha"], 16)))
    args = ["--eligible", str(eligible), "--prior-lists", str(exclusions), "--raw", str(raw)]
    before = set(tmp_path.iterdir())
    border.main(args)
    first = capsys.readouterr().out
    assert "item" not in first and "scan" not in first and set(tmp_path.iterdir()) == before
    out = tmp_path / "result"
    border.main(args + ["--private-output", str(out)])
    assert first == capsys.readouterr().out
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert json.loads(first)["predictions_sha256"] == sha256(out.read_bytes()).hexdigest()
    payload = json.loads(out.read_bytes())
    assert payload["edge"] == payload["white"] == [f"item{i}" for i in range(3, 35)]
    assert len(set(payload["blind"])) == 32 and not set(payload["blind"]) & {"item0", "item1", "item2"}
    with pytest.raises(FileExistsError):
        border.run(eligible, exclusions, raw, out)
    with pytest.raises(ValueError):
        border.compare(records, dict(prior, ink=["unknown"]), raw)


def test_refuse_git_and_originals(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").touch()
    for parent in (raw, repo):
        with pytest.raises(ValueError):
            border.output_path(parent / "output", raw)
