import hashlib

import numpy as np
from PIL import Image

from scripts.rehearsals.archive_album.tile_edge import internal_edge, score_case


def test_margin_uses_source_pixels_short_side_and_only_internal_edges():
    size = (1000, 1000)
    corner = (0, 0, 600, 600)
    assert not internal_edge((0, 0, 100, 100), corner, size)
    assert internal_edge((295, 200, 595, 500), corner, size)  # 5 px < 2% of 300.
    assert not internal_edge((295, 200, 595, 210), corner, size)  # Short side 10.
    assert internal_edge((300, 585, 400, 598), corner, size)
    assert internal_edge((300, 585, 400, 605), corner, size)
    opposite = (400, 400, 1000, 1000)
    assert internal_edge((402, 500, 410, 510), opposite, size)
    assert internal_edge((500, 399, 510, 410), opposite, size)
    assert not internal_edge((900, 900, 1000, 1000), opposite, size)


def test_preserves_whole_and_filters_only_final_incumbent_tile_winners(tmp_path):
    path = tmp_path / "fixture.jpg"
    Image.new("RGB", (100, 100), "gray").save(path)
    # The lower-scoring top-right proposal maps to (50, 10, 60, 30) and loses
    # normal tile NMS to the top-left proposal. It must not return after filtering.
    batches = iter(
        [
            [[56, 45, 60, 50, 0.80]],
            [[45, 10, 59, 30, 0.95], [0, 0, 10, 10, 0.85]],
            [[10, 10, 20, 30, 0.85]],
            [],
            [],
        ]
    )

    class Detector:
        def detect(self, image, **kwargs):
            return np.array(next(batches), dtype=float).reshape(-1, 5), None

    case = ("generated", path, hashlib.sha256(path.read_bytes()).hexdigest(), (100, 100), [], "control")
    page = score_case(Detector(), case, tmp_path / "crops")
    assert page["whole"]["indices"] == [0]
    assert page["tiles"]["indices"] == [0, 1, 2]
    assert page["edge"]["indices"] == [0, 2]
    assert page["cards"][1]["window"] == (0, 0, 60, 60)
    assert not page["edge"]["invalid_crop"]


def test_fold_one_numeric_class_zero_serialization(tmp_path):
    from scripts.rehearsals.archive_album.archival_faces import truth_boxes

    label = tmp_path / "annotation.txt"
    label.write_text("0.000000 0.5 0.5 0.2 0.2 " + " ".join(["0"] * 15))
    assert truth_boxes(label, 100, 100) == [[40, 40, 60, 60]]
