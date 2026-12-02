import numpy as np
import pytest

from scripts.rehearsals.archive_album.whole_resolution import CheckedSession, additions


def test_checks_actual_1280_input_and_each_output_grid():
    class Session:
        def __init__(self):
            self.wrong = False

        def run(self, outputs, feed):
            side = next(iter(feed.values())).shape[2]
            anchors = [2 * (side // stride) ** 2 for stride in (8, 16, 32)]
            result = [np.empty((n, width)) for width in (1, 4, 10) for n in anchors]
            if self.wrong:
                result[-1] = np.empty((anchors[-1] // 4, 10))
            return result

    session = Session()
    checked = CheckedSession(session)
    checked.expected = 1280
    # Broadcast a single zero since the mock needs only the shape.
    feed = {"bgr": np.broadcast_to(np.float32(0), (1, 3, 1280, 1280))}
    checked.run([], feed)
    assert checked.feeds == [1280]
    with pytest.raises(ValueError, match="requested detector input"):
        checked.run([], {"bgr": np.broadcast_to(np.float32(0), (1, 3, 640, 640))})
    session.wrong = True
    with pytest.raises(ValueError, match="output grids"):
        checked.run([], feed)


def test_higher_resolution_preserves_incumbent_and_deduplicates_additions():
    whole = [{"bounds": [0, 0, 10, 10], "score": 0.55}]
    overlapping = {"bounds": [0, 0, 10, 10], "score": 0.98}
    new = {"bounds": [25, 25, 40, 40], "score": 0.85}
    lower = {"bounds": [26, 26, 41, 41], "score": 0.80}
    assert additions(whole, [overlapping, lower, new]) == [new]
    assert whole == [{"bounds": [0, 0, 10, 10], "score": 0.55}]
