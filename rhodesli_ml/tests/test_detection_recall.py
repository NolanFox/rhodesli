import numpy as np
from rhodesli_ml.evaluation import detection_recall as dr


def test_width_bins():
    assert dr.width_bin(10) == "<32" and dr.width_bin(32) == "32-48"
    assert dr.width_bin(47.9) == "32-48" and dr.width_bin(48) == "48-96" and dr.width_bin(500) == ">=96"


def test_tile_windows_cover_and_overlap():
    w = dr.tile_windows(1000, 800, 0.25)
    assert len(w) == 4
    assert w[0][0] == 0 and w[0][1] == 0
    assert max(t[2] for t in w) == 1000 and max(t[3] for t in w) == 800
    tw = w[0][2] - w[0][0]
    assert abs((w[0][2] - w[1][0]) - 0.25 * tw) <= 2


def test_tile_to_full_mapping():
    b = tile_b = np.array([[10, 20, 30, 60, 0.9]])
    out = dr.tile_to_full(b, (100, 200, 500, 600), 2.0)
    assert np.allclose(out[0], [105, 210, 115, 230, 0.9])


def test_nms_merges_duplicates():
    boxes = [[0, 0, 10, 10, 0.9], [1, 1, 11, 11, 0.8], [50, 50, 60, 60, 0.7]]
    k = dr.nms(boxes, 0.4)
    assert len(k) == 2 and k[0][4] == 0.9


def test_match_stored_iou():
    stored = [[0, 0, 10, 10], [100, 100, 110, 110]]
    dets = [[0, 0, 10, 10, .9], [200, 200, 210, 210, .9]]
    assert dr.match_stored(stored, dets, 0.4) == {0}


def test_new_detections():
    stored = [[0, 0, 10, 10]]
    dets = [[1, 1, 10, 10, .9], [50, 50, 60, 60, .9]]
    assert len(dr.new_detections(stored, dets)) == 1


def test_stratified_sample_deterministic():
    ph = {f"p{i}": {"collection": "A" if i % 3 else "B", "n_faces": 7 if i < 10 else 1} for i in range(60)}
    s1 = dr.stratified_sample(ph, 30, 17); s2 = dr.stratified_sample(ph, 30, 17)
    assert s1 == s2 and len(s1) == 30 and len(set(s1)) == 30
    assert all(f"p{i}" in s1 for i in range(10))
