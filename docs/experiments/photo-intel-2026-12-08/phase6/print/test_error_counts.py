import pytest

from error_counts import table


def test_kept_cross_tab():
    held = {("a", "b"): "x", ("a", "c"): "y"}
    predictions = [dict(a="b", b="a", m2=True, m3=False, score=0.4),
                   dict(a="a", b="c", m2=True, m3=True, score=0.1)]
    a = {"x": "SAME_SITTING", "y": "UNSURE"}
    b = {"x": "SAME_PRINT", "y": "DIFFERENT"}
    cells = table(held, predictions, a, b, 0.4)["kept"]
    assert cells["m2"][1][0] == cells["dense"][1][0] == cells["m3"][3][2] == 1
    assert cells["m3"][1][0] == cells["dense"][3][2] == 0
    with pytest.raises(ValueError):
        table(held, predictions + predictions, a, b, 0.4)
