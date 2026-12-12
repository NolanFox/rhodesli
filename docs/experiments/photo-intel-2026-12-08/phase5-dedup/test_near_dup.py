"""Synthetic-only tests for P5-DEDUP (no archive images)."""
import random

import cv2
import numpy as np

import near_dup as nd
import score


def _scene(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.full((600, 800), 128, np.uint8)
    for _ in range(40):
        x, y = rng.integers(0, 760), rng.integers(0, 560)
        cv2.rectangle(img, (int(x), int(y)), (int(x + rng.integers(10, 80)), int(y + rng.integers(10, 80))),
                      int(rng.integers(0, 255)), -1)
        cv2.circle(img, (int(rng.integers(0, 800)), int(rng.integers(0, 600))), int(rng.integers(5, 40)),
                   int(rng.integers(0, 255)), 2)
    return cv2.GaussianBlur(img, (3, 3), 0)


def test_identical_is_flagged_and_hash_equal():
    g = _scene(1)
    f = nd.orb_features(g)
    assert nd.verify(f, f)[0]
    assert nd.hamming(nd.phash(g), nd.phash(g)) == 0


def test_rescan_is_flagged_and_hash_close():
    g = _scene(2)
    r = nd.rescan(g, random.Random(5))
    flag, inliers, _ = nd.verify(nd.orb_features(g), nd.orb_features(r))
    assert flag and inliers >= nd.MIN_INLIERS
    assert nd.hamming(nd.phash(g), nd.phash(r)) <= nd.M2_LOOSE


def test_different_scenes_not_flagged():
    a, b = _scene(3), _scene(4)
    assert not nd.verify(nd.orb_features(a), nd.orb_features(b))[0]
    assert nd.hamming(nd.phash(a), nd.phash(b)) > nd.M1_T


def test_featureless_images_are_rejected_not_crashing():
    flat = np.full((200, 200), 90, np.uint8)
    assert nd.verify(nd.orb_features(flat), nd.orb_features(flat)) == (False, 0, 0.0)


def test_wilson_and_kappa():
    assert score.wilson(36, 60) == (0.474, 0.714)
    assert score.wilson(0, 0) == (0.0, 0.0)
    assert score.kappa([True, False, True], [True, False, True]) == 1.0
