from evaluate import agreement, boot, components, rate, verdict


def test_component_resampling_counts_undefined_draws():
    graph = components([("a", "b"), ("c", "d"), ("b", "d"), ("p", "q")])
    assert graph["a"] == graph["c"] != graph["q"]
    rows = [dict(component=graph["a"], truth=True, keep=True),
            dict(component=graph["c"], truth=False, keep=True),
            dict(component=graph["q"], truth=False, keep=False)]
    result = boot(rows, "keep")
    assert result["precision95"] == [.5, .5] and result["components"] == 2
    assert 2300 < result["undefined"] < 2700
    assert boot([rows[2]], "keep")["undefined"] == 10_000


def test_decision_independent_gates():
    good = [rate(20, 20), rate(20, 24), rate(8, 10), 135, 0, 0]
    assert verdict(*good)["decision"] == "ADOPT"
    for i, value in enumerate([rate(17, 20), rate(20, 27), rate(7, 10), 134, 1, 1]):
        changed = good.copy()
        changed[i] = value
        assert verdict(*changed)["decision"] == "REJECT"
    assert verdict(rate(10, 10), *good[1:])["decision"] == "UNDERPOWERED"
    assert rate(0, 0)["p"] is None
    assert rate(0, 3000)["wilson95"][1] > 0


def test_binary_disagreement_differs_from_label_disagreement():
    a = {"x": "SAME_PRINT", "y": "DIFFERENT"}
    b = {"x": "SAME_PRINT", "y": "UNSURE"}
    result = agreement(set(a), a, b)
    assert result["binary_kappa"] == 1 and result["four_way_disagree"] == 1
    assert agreement({"x"}, a, b)["binary_kappa"] is None
