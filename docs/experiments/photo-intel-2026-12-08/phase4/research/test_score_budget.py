"""Synthetic regression tests. No study files are required."""

from __future__ import annotations

import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np

import score_budget as scorer


def fixture():
    # Reverse both the presentation order and the serialized key order. The
    # smallest photo indices win all L ties and come last in the first pass.
    rows = []
    for i in range(180):
        size = 180 - i
        rows.append({"file": f"synthetic-{i}", "bbox": [0, 0, 2 * size, size / 2],
                     "size": size, "L": 0})
    order = list(reversed(range(180))) + list(range(12))
    codes = {f"Z{j:03d}": i for j, i in enumerate(order, start=1)}
    codes = dict(reversed(list(codes.items())))

    def arm():
        return {
            "ratings": {code: {"r": 2 if i < 36 else 4, "tags": []}
                        for code, i in codes.items()},
            "comments": "private fixture comment",
        }

    return {"rows": rows, "codes": codes, "counts": {"eligible": 200}}, arm(), arm()


def set_grades(trial, arm, grades):
    for code, i in trial["codes"].items():
        arm["ratings"][code]["r"] = grades[i]


class TestEstimates(unittest.TestCase):
    def test_seeded_intervals_against_independent_scalar_reselection(self):
        trial, a, b = fixture()
        rows = trial["rows"]
        for i, row in enumerate(rows):
            size = 10 + (i * 11) % 37
            row.update(L=(i * 59) % 23, size=size, bbox=[0, 0, size, size])
        hard = [i % 3 == 0 or i % 13 < 2 for i in range(180)]
        for arm in (a, b):
            set_grades(trial, arm, [1 if flag else 4 for flag in hard])

        report = scorer.score(trial, a, b)
        self.assertEqual(report["bootstrap"]["replicates"], 10_000)
        self.assertEqual(report["bootstrap"]["seed"], 20261213)
        samples = np.random.default_rng(20261213).integers(180, size=(10_000, 180))
        diffs = {"l_minus_random": [], "l_minus_size": [], "size_minus_random": []}
        for draw in samples.tolist():
            def yield_pct(metric):
                chosen = sorted(draw, key=lambda i: (rows[i][metric], i))[:36]
                return 100 * sum(hard[i] for i in chosen) / 36

            left, small = yield_pct("L"), yield_pct("size")
            expected = 100 * sum(hard[i] for i in draw) / 180
            diffs["l_minus_random"].append(left - expected)
            diffs["l_minus_size"].append(left - small)
            diffs["size_minus_random"].append(small - expected)

        for key, values in diffs.items():
            values.sort()
            for q, actual in zip((0.025, 0.975), report["primary"][key]["ci95_pp"]):
                index = (len(values) - 1) * q
                lo = math.floor(index)
                expected = values[lo] + (index - lo) * (values[lo + 1] - values[lo])
                self.assertAlmostEqual(actual, expected, msg=key)

    def test_draws_keep_copies_and_reselect_past_the_original_cutoff(self):
        draws = np.array([list(reversed(range(180))), [90] * 145 + list(range(35))])
        picks = scorer._select(np.zeros(180), draws)
        self.assertEqual(sorted(picks[0]), list(range(36)))
        self.assertEqual(sorted(picks[1]), list(range(35)) + [90])
        repeated = scorer._select(np.zeros(180), np.array([[7] * 180]))
        self.assertEqual(repeated.tolist(), [[7] * 36])

    @patch.object(scorer, "REPLICATES", 64)
    def test_exact_counts_random_expectation_and_tie_order(self):
        report = scorer.score(*fixture())
        result = report["primary"]
        self.assertEqual(report["both_selected"], 0)
        self.assertEqual(result["hard"], 36)
        self.assertEqual(result["l_hits"], 36)
        self.assertEqual(result["size_hits"], 0)
        self.assertEqual(result["random_expected_hits"], 7.2)
        self.assertEqual(result["yield_pct"], {"l": 100, "size": 0, "random": 20})
        self.assertEqual(result["fraction_of_hard_recovered"], {"l": 1, "size": 0})
        self.assertEqual(result["l_minus_random"]["estimate_pp"], 80)
        self.assertEqual(result["l_minus_size"]["estimate_pp"], 100)
        self.assertEqual(result["random_probability"]["at_least_l"], 1 / math.comb(180, 36))
        self.assertEqual(report["agreement"]["spearman"], 1)
        self.assertEqual(report["decision"]["vs_random"], "support_further_validation")
        self.assertTrue(report["decision"]["advantage_over_size"])
        for secondary in report["secondary"].values():
            self.assertEqual(secondary, result)

    @patch.object(scorer, "REPLICATES", 16)
    def test_hidden_repeats_only_affect_repeat_agreement(self):
        trial, a, b = fixture()
        grades = {0: (1, 3), 35: (2, 2), 36: (3, 1), 148: (2, 3), 149: (2, 2), 179: (4, 1)}
        for position, code in enumerate(sorted(trial["codes"])):
            i = trial["codes"][code]
            left, right = a["ratings"][code], b["ratings"][code]
            left["r"], right["r"] = grades.get(i, (4, 4))
            if position >= 180:
                left["r"] = {0: 3, 1: 1, 2: 3}.get(i, 4)
                right["r"] = 2 if i == 0 else (1 if i <= 3 else 4)
                left["tags"] = right["tags"] = ["grain/halftone", "damage over face"]
            else:
                left["tags"] = {0: ["grain/halftone"], 35: ["damage over face"]}.get(i, [])
                right["tags"] = {0: ["damage over face"], 36: ["grain/halftone"]}.get(i, [])

        report = scorer.score(trial, a, b)
        self.assertEqual(report["agreement"]["reader_a_within_one"], 10)
        self.assertEqual(report["agreement"]["reader_b_within_one"], 9)
        self.assertIn("reader_b_repeats", report["decision"]["descriptive_reasons"])
        self.assertEqual(report["decision"]["vs_random"], "descriptive_only")
        self.assertIsNone(report["decision"]["advantage_over_size"])
        primary, other = report["primary"], report["secondary"]
        self.assertEqual(primary["hard"], 4)
        self.assertEqual(primary["l_misses"], 2)
        self.assertEqual(primary["missed_by_both"], 1)
        self.assertEqual(primary["l_misses_found_by_size"], 1)
        self.assertEqual(other["reader_a_le_2"]["l_hits"], 2)
        self.assertEqual(other["reader_b_le_2"]["l_hits"], 1)
        self.assertEqual(other["both_le_2"]["hard"], 2)

        groups = report["subgroups"]
        self.assertEqual(groups["grade_gap_ge_2"]["photos"], 3)
        self.assertEqual(groups["grade_gap_ge_2"]["mean_le_2"]["l_misses"], 1)
        self.assertEqual(groups["grain_either"]["photos"], 2)
        self.assertEqual(groups["damage_either"]["photos"], 2)
        union = groups["grain_or_damage_either"]
        self.assertEqual(union["photos"], 3)
        self.assertEqual(union["l_selected"], 2)
        self.assertEqual(union["size_selected"], 0)
        self.assertEqual(union["mean_le_2"]["hard"], 3)
        self.assertEqual(groups["size_lt_32"]["photos"], 31)
        self.assertEqual(groups["size_lt_32"]["reader_a_le_2"]["hard"], 1)
        self.assertEqual(groups["size_lt_32"]["reader_b_le_2"]["l_misses"], 2)
        for group in groups.values():
            for field in group.values():
                values = field.values() if isinstance(field, dict) else [field]
                self.assertTrue(all(type(value) is int for value in values))

    @patch.object(scorer, "REPLICATES", 16)
    def test_zero_hard_and_identical_lists(self):
        trial, a, b = fixture()
        for row in trial["rows"]:
            row["L"] = row["size"]
        set_grades(trial, a, [5] * 180)
        result = scorer.score(trial, a, b)
        self.assertEqual(result["both_selected"], 36)
        self.assertIsNone(result["agreement"]["spearman"])
        self.assertEqual(result["decision"]["descriptive_reasons"],
                         ["too_few_hard", "spearman_undefined"])
        self.assertEqual(result["primary"]["random_probability"], {"equal_l": 1, "at_least_l": 1})
        self.assertIsNone(result["primary"]["fraction_of_hard_recovered"]["l"])
        self.assertEqual(result["secondary"]["reader_b_le_2"]["l_minus_size"]["ci95_pp"], [0, 0])
        json.dumps(result, allow_nan=False)

    def test_midrank_correlation_and_hypergeometric_tail(self):
        a, b = np.array([1, 1, 2, 3]), np.array([1, 2, 2, 3])
        self.assertAlmostEqual(scorer._spearman(a, b), 5 / 6)
        self.assertEqual(scorer._spearman(a, 5 - a), -1)
        chance = scorer._random_chance(2, 1)
        self.assertAlmostEqual(chance["equal_l"], 2 * 36 * 144 / (180 * 179))
        self.assertAlmostEqual(chance["at_least_l"], 1 - 144 * 143 / (180 * 179))
        self.assertEqual(scorer._random_chance(180, 36)["at_least_l"], 1)

    def test_decision_boundaries(self):
        def decide(gain=10, low=0.1, high=12, size_low=0, hard=10, a=10, b=10, rho=0.60):
            primary = {"hard": hard,
                       "l_minus_random": {"estimate_pp": gain, "ci95_pp": [low, high]},
                       "l_minus_size": {"ci95_pp": [size_low, 12]}}
            return scorer._decision(primary, a, b, rho)

        self.assertEqual(decide()["vs_random"], "support_further_validation")
        self.assertFalse(decide()["advantage_over_size"])
        self.assertTrue(decide(size_low=0.01)["advantage_over_size"])
        self.assertEqual(decide(low=0)["vs_random"], "inconclusive")
        self.assertEqual(decide(gain=9.99, high=10)["vs_random"], "inconclusive")
        self.assertEqual(decide(gain=9, high=9.99)["vs_random"], "rule_out_target_for_sample")
        for change in ({"hard": 9}, {"a": 9}, {"b": 9}, {"rho": 0.599}, {"rho": None}):
            with self.subTest(change=change):
                decision = decide(size_low=1, **change)
                self.assertEqual(decision["vs_random"], "descriptive_only")
                self.assertIsNone(decision["advantage_over_size"])


class TestValidation(unittest.TestCase):
    def test_malformed_trial(self):
        for change in (
            lambda t: t.pop("counts"),
            lambda t: t["counts"].update(eligible=179),
            lambda t: t["rows"].pop(),
            lambda t: t["rows"][1].update(file=t["rows"][0]["file"]),
            lambda t: t["rows"][0].update(file=""),
            lambda t: t["rows"][0].pop("L"),
            lambda t: t["rows"][0].update(L=True),
            lambda t: t["rows"][0].update(L=float("nan")),
            lambda t: t["rows"][0].update(L=-1),
            lambda t: t["rows"][0].update(size=0),
            lambda t: t["rows"][0].update(size=float("inf")),
            lambda t: t["rows"][0].update(size=100),
            lambda t: t["rows"][0].update(bbox=[1, 2, 3]),
            lambda t: t["rows"][0].update(bbox=[0, 0, -180, -180]),
            lambda t: t["codes"].popitem(),
            lambda t: t["codes"].update(extra=1),
            lambda t: t["codes"].update({min(t["codes"]): False}),
            lambda t: t["codes"].update({min(t["codes"]): -1}),
            lambda t: t["codes"].update({min(t["codes"]): 180}),
            # Remove a singleton, or turn a repeat into a third view.
            lambda t: t["codes"].update({min(t["codes"]): 120}),
            lambda t: t["codes"].update({max(t["codes"]): 0}),
        ):
            with self.subTest(line=change.__code__.co_firstlineno):
                trial, _, _ = fixture()
                change(trial)
                with self.assertRaises(scorer.InvalidInput):
                    scorer._deck(trial)

    def test_malformed_arms_including_repeats(self):
        trial, a, _ = fixture()
        deck = scorer._deck(trial)
        ratings = a["ratings"]
        last = max(ratings)
        for invalid in (None, [], {}, {"r": 2}, {"tags": []}, {"r": 2, "tags": [], "extra": 0},
                        *({"r": grade, "tags": []} for grade in (0, 6, True, 3.0, "3")),
                        *({"r": 2, "tags": tags} for tags in
                          ("blur", None, ["blur", "blur"], ["other"], [[]]))):
            with self.subTest(entry=invalid):
                ratings[last] = invalid
                with self.assertRaises(scorer.InvalidInput):
                    scorer._reader(a, deck)
        ratings.pop(last)
        for arm in (a, {"ratings": dict(ratings, extra={"r": 1, "tags": []})}, {}, []):
            with self.assertRaises(scorer.InvalidInput):
                scorer._reader(arm, deck)

    @patch.object(scorer, "REPLICATES", 16)
    def test_cli_aggregate_only_and_fail_closed(self):
        def run(paths):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                status = scorer.main([str(path) for path in paths])
            return status, out.getvalue(), err.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            trial, a, b = fixture()
            paths = [Path(tmp) / name for name in ("trial.json", "a.json", "b.json")]
            for path, data in zip(paths, (trial, a, b)):
                path.write_text(json.dumps(data), encoding="utf-8")
            status, output, error = run(paths)
            self.assertEqual((status, error), (0, ""))
            self.assertEqual(json.loads(output)["primary"]["hard"], 36)
            self.assertEqual(run(paths)[1], output)
            self.assertNotIn("synthetic-", output)
            self.assertNotIn("private fixture comment", output)
            self.assertFalse(any(code in output for code in trial["codes"]))
            self.assertNotEqual(run(paths[:2])[0], 0)
            self.assertNotEqual(run([paths[0], paths[1], paths[1]])[0], 0)

            original = json.dumps(b)
            for bad in (
                "{",
                '{"ratings": {},' + original[1:],
                original.replace('"r": 2', '"r": 1, "r": 2', 1),
                original.replace('"r": 2', '"r": NaN', 1),
                original.replace('"r": 2', '"r": 1e999', 1),
                original.replace('"r": 2', '"r": false', 1),
            ):
                paths[2].write_text(bad, encoding="utf-8")
                status, output, error = run(paths)
                self.assertNotEqual(status, 0)
                self.assertEqual(output, "")
                self.assertNotIn(tmp, error)
                self.assertNotIn("private fixture comment", error)
            paths[2].unlink()
            self.assertNotEqual(run(paths)[0], 0)


if __name__ == "__main__":
    unittest.main()
