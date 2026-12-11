"""CPU-only synthetic controls for the frozen challenge."""
import random
import unittest

import numpy as np

from quality_challenge import pairs, resize, scores


class ChallengeControls(unittest.TestCase):
    def test_constant_has_no_signal(self):
        self.assertEqual(scores(resize(np.zeros((28, 36)))), dict.fromkeys(("G", "L", "trace", "smooth"), 0))

    def test_vertical_step_has_one_gradient_direction(self):
        image = np.zeros((112, 112), dtype=float)
        image[:, 56:] = 100
        result = scores(image)
        self.assertGreater(result["G"], 0)
        self.assertAlmostEqual(result["trace"], result["G"])
        self.assertGreater(result["L"], result["smooth"])
        self.assertAlmostEqual(result["G"], scores(image.T)["G"])

    def test_biaxial_gradients_have_positive_minor_strength(self):
        rng = np.random.default_rng(20261211)
        result = scores(resize(rng.uniform(0, 255, (300, 200))))
        self.assertGreater(result["trace"], result["G"])

    def test_selects_discordant_same_octave_only_without_reuse(self):
        rows = [{"L": i, "G": 20 - i, "size": 64 + 32 * (i % 2)} for i in range(20)]
        rows.append({"L": 100, "G": -100, "size": 128})
        chosen = pairs(rows, random.Random(4), maximum=5)
        self.assertEqual(chosen, pairs(rows, random.Random(4), maximum=5))
        self.assertEqual(len(chosen), 5)
        self.assertEqual(len({idx for pair in chosen for idx in pair}), 10)
        for high_l, high_g in chosen:
            self.assertNotIn(20, (high_l, high_g))
            self.assertGreaterEqual(high_l, 10)
            self.assertGreaterEqual(high_l - high_g, 3)

    def test_agreement_and_ties_excluded(self):
        rows = [{"L": i, "G": i, "size": 50} for i in range(8)]
        self.assertEqual(pairs(rows, random.Random(2)), [])
        self.assertEqual(pairs(rows[:1] * 3, random.Random(3)), [])
        self.assertEqual(pairs([], random.Random(3)), [])
