import json
from pathlib import Path

import numpy as np
import pytest

from scripts.evaluate_owner_review import digest, replay
from scripts.score_owner_vectors import approved_rank, file_hash, rank
from tests.test_evaluate_owner_review import ranked_panel


def fixture(tmp_path):
    panel, _, approval = ranked_panel()
    regs = {
        r["id"]: {"source_sha256": r["sha256"], "box_xyxy": r["box_xyxy"], "status": "available"}
        for r in panel["gallery"] + panel["probes"]
    }
    regs["A03:R01"]["status"] = "no_detection"
    spec = {
        "schema": "rhodesli-region-vectors/1",
        "scorer_version": "generated-unit-fixture/1",
        "model_sha256": "d" * 64,
        "training_exposure": "generated",
        "panel_sha256": digest(panel),
        "regions": regs,
    }
    mapf = tmp_path / "features.json"
    mapf.write_text(json.dumps(spec))
    vf = tmp_path / "features.npz"
    left = np.zeros(512, np.float32)
    left[0] = 1.0
    right = np.zeros(512, np.float32)
    right[1] = 1.0
    np.savez(vf, **{"A01:R01": left, "A02:R01": right, "A04:R01": left})
    approval.update(
        review_sha256="r", panel_sha256=digest(panel), feature_map_sha256=file_hash(mapf), vectors_sha256=file_hash(vf)
    )
    return panel, spec, approval, mapf, vf


def test_missing_feature_and_incorrect_mate_still_count(tmp_path):
    panel, spec, approval, table, vec = fixture(tmp_path)
    scores = approved_rank(panel, approval, table, vec, "m", "r")
    approval["scores_sha256"] = digest(scores)
    assert scores["probes"]["A04:R01"]["ranked"][0] == ["A01:R01", 0.0]
    result = replay(panel, scores, approval, "m", "r")["overall"]
    assert result["recall_at_1"] == 1 and result["mate_absent"] == 1 and result["empty_shortlists"] == 1
    spec["regions"]["A01:R01"]["status"] = "no_crop"
    with np.load(vec, allow_pickle=False) as source:
        scores = rank(panel, spec, {k: source[k] for k in source if k != "A01:R01"})
    assert scores["gallery_without_feature"] == 1 and scores["probes"]["A04:R01"]["ranked"][0][0] == "A02:R01"


def test_unapproved_or_empty_panel_cannot_open_vectors(tmp_path):
    panel, spec, approval, table, vec = fixture(tmp_path)
    del approval["rights_ref"]
    missing = tmp_path / "absent"
    with pytest.raises(ValueError, match="authorization"):
        approved_rank(panel, approval, missing, missing, "m", "r")
    with pytest.raises(ValueError, match="not opened"):
        approved_rank({"gallery": [], "probes": []}, approval, missing, missing, "m", "r")
    approval["rights_ref"] = "local fixture clearance"
    table.write_text(table.read_text() + " ")
    with pytest.raises(ValueError, match="changed"):
        approved_rank(panel, approval, table, vec, "m", "r")


def test_region_geometry_and_extra_vector_members_are_rejected(tmp_path):
    panel, spec, _, table, vec = fixture(tmp_path)
    with np.load(vec, allow_pickle=False) as arrays:
        spec["regions"]["A01:R01"]["box_xyxy"] = [0, 0, 3, 3]
        with pytest.raises(ValueError, match="geometry"):
            rank(panel, spec, arrays)
        with pytest.raises(ValueError, match="members"):
            rank(panel, spec, {**arrays, "other": arrays["A01:R01"]})
