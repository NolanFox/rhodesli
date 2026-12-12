"""Deterministic software checks using generated arrays and symbolic records only."""

from pathlib import Path
import random

import cv2
import numpy as np
import pytest

import alignment_stats as stats
from run import candidates
from transfer import CONDITIONS, METHODS, Estimator, back_project, corners, rescan, resize_reference


def test_selection_excludes_all_flagged_endpoints_and_prior_synthetic_sources():
    paths = [Path(str(i)) for i in range(720)]
    flags = [{"a": str(i), "b": str(i + 1)} for i in range(134)]
    prior = set(random.Random(20261212).sample(sorted(paths), 150))
    removed = prior | set(paths[:135])
    pool = candidates(paths, flags)
    assert len(pool) == len(paths) - len(removed)
    assert set(pool) == set(paths) - removed
    assert pool == candidates(paths[::-1], flags[::-1])
    assert len(pool) >= stats.RESERVE + stats.N
    with pytest.raises(ValueError):
        candidates(paths, flags[:-1] + [flags[0]])


@pytest.mark.parametrize("shape", [(240, 800), (640, 480), (800, 240)])
@pytest.mark.parametrize("condition", CONDITIONS)
def test_warp_corners_are_visible_reproducible_and_invertible(shape, condition):
    image = np.random.default_rng(22).integers(0, 256, shape, np.uint8)
    query, truth = rescan(image, 8, condition)
    second, targets = rescan(image, 8, condition)
    assert np.array_equal(second, query) and np.array_equal(targets, truth)
    h, w = shape
    assert np.all(truth >= 0) and np.all(truth <= [w - 1, h - 1])
    assert cv2.isContourConvex(truth)
    true_map = cv2.getPerspectiveTransform(truth, corners(query.shape))
    recovered = back_project(true_map, query.shape)
    np.testing.assert_allclose(recovered, truth, atol=1e-3, rtol=0)


@pytest.mark.parametrize("method", METHODS)
def test_estimators_accept_structured_identity_and_abstain_on_blank(method):
    image = np.random.default_rng(11).integers(0, 256, (600, 1000), np.uint8)
    reference = resize_reference(image)
    assert reference.shape == (480, 800)
    estimator = Estimator(method)
    features = estimator.features(reference)
    points = estimator.fit(features, features, reference.shape)
    np.testing.assert_allclose(points, corners(reference.shape), atol=1e-3, rtol=0)
    flat = estimator.features(np.zeros_like(reference))
    assert estimator.fit(features, flat, reference.shape) is None


def test_invalid_or_singular_inverse_abstains():
    assert back_project(None, (240, 300)) is None
    assert back_project(np.zeros((3, 3)), (240, 300)) is None
    assert back_project(np.full((3, 3), np.nan), (240, 300)) is None
    # Invertible map with an inverse pole at the upper left corner.
    pole = np.array([[0, 0, 1], [0, 1, 0], [1, 0, 0]], float)
    assert back_project(pole, (240, 300)) is None


def _row(i):
    shape = (301, 401)  # The diagonal between corner pixel centers is 500.
    expected = corners(shape).tolist()
    estimate = corners(shape)
    estimate[2, 0] -= 5
    pair = {"truth": expected, "orb": None, "sift": estimate.tolist()}
    return {"index": i, "shape": shape, "light": pair, "severe": pair, "null": {"orb": False, "sift": False}}


def test_maximum_error_is_inclusive_and_abstentions_stay_in_the_denominator():
    rows = [_row(i) for i in range(stats.N)]
    assert stats.error(rows[0], "light", "sift") == 0.01
    rows[0]["light"]["sift"][2][0] -= 0.1
    report = stats.summarize(rows)
    orb, sift = report["light"]["orb"], report["light"]["sift"]
    assert orb["abstain"] == 160 and orb["success"] == 0
    assert orb["median_p90_all"] == ["infinite", "infinite"]
    assert orb["median_p90_fitted"] == [None, None]
    assert sift["success"] == 159 and sift["accepted_failure"] == 1
    assert report["null"]["sift"]["wilson95"][1] > 0
    assert report["light"]["paired95"] == report["severe"]["paired95"]
    assert report["light"]["gain"] == 159 and report["decision"] == "ADOPT"
    assert stats.summarize(rows) == report
    with pytest.raises(ValueError):
        stats.summarize(rows[:-1])
    with pytest.raises(ValueError):
        stats.summarize(rows[:-1] + [rows[0]])


def test_nearest_rank_accounts_for_unavailable_tail():
    assert stats.ranks([1, 2, 3, 4, 5, 6, 7, 8, 9, np.inf]) == [5.0, 9.0]
    assert stats.ranks([1, 2, 3, 4, 5, 6, 7, 8, np.inf, np.inf]) == [5.0, "infinite"]


def test_paired_bootstrap_preserves_within_source_agreement():
    rows = [_row(i) for i in range(stats.N)]
    for i, row in enumerate(rows):
        for key in METHODS:
            row["light"][key] = row["light"]["truth"] if i % 2 else None
    result = stats.summarize(rows)
    assert result["light"]["paired95"] == [0.0, 0.0]
    assert result["light"]["orb"]["success"] == 80
    assert result["decision"] == "REJECT"


def test_every_adoption_gate_is_required():
    passing = [-4, 16, 0.000001, 120, 0]
    assert stats.decide(*passing) == "ADOPT"
    for index, bad in enumerate((-5, 15, 0, 119, 1)):
        args = passing.copy()
        args[index] = bad
        assert stats.decide(*args) == "REJECT"
