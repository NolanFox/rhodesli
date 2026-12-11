"""Synthetic, in-memory checks for score_g. No trial files or images needed."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import score_g as sg


WIN = (5, 1, 5, 1)
LOSS = (1, 5, 1, 5)
TIE = (3, 3, 3, 3)


def code(i):
    return f"V{i + 1:03d}"


def fixture(comparisons=()):
    """Each input tuple is (A on G, A on L, B on G, B on L)."""
    rows, values = [], []

    def add(metrics, a, b):
        rows.append(dict(metrics, file=f"synthetic-source-{len(rows)}"))
        values.append((a, b))

    for i, (ag, al, bg, bl) in enumerate(comparisons):
        # Trace follows G, then L, then ties. Smoothed L always follows L.
        g = (dict(L=1, G=2, T=5 if i % 3 == 0 else 4, S=3), ag, bg)
        l = (dict(L=2, G=1, T=5 if i % 3 == 1 else 4, S=5), al, bl)
        for item in ((g, l) if i % 2 == 0 else (l, g)):
            add(*item)

    for i in range(24):
        r = 1 + i // 6
        original = dict(L=6 - r, G=r, T=2, S=6 - r)
        blurred = {k: x / 2 for k, x in original.items()}
        noisy = {k: x * (1.5, 1, 0.75)[i % 3] for k, x in original.items()}
        add(dict(original, blurred=blurred, noisy=noisy), r, r)

    order = list(range(len(rows))) + list(range(12))
    # Reverse the JSON key order so dict insertion order sees repeats first.
    codes = {code(i): order[i] for i in reversed(range(len(order)))}
    trial = {"pairs": len(comparisons), "rows": rows, "codes": codes,
             "counts": {"eligible": len(rows) + 10, "previous": 3, "ignored-private-key": 1}}

    def arm(j):
        return {"ratings": {c: {"r": values[i][j], "tags": []} for c, i in codes.items()},
                "comments": "private-comment"}

    return trial, arm(0), arm(1)


def cli(*texts):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(sg.Path, "read_text", side_effect=texts), \
            redirect_stdout(out), redirect_stderr(err):
        status = sg.main(["private-path"] * 3)
    return status, out.getvalue(), err.getvalue()


class TestChallenge(unittest.TestCase):
    def test_means_arms_harms_texture_and_ablations(self):
        # Mean gaps +3, -2, 0, +0.5, -0.5, +1.
        trial, a, b = fixture([(4, 1, 5, 2), (2, 4, 3, 5), (4, 3, 2, 3),
                               (3, 3, 4, 3), (2, 3, 1, 1), (3, 2, 4, 3)])
        a["ratings"][code(0)]["tags"] = ["grain/halftone"]
        b["ratings"][code(1)]["tags"] = ["damage over face"]
        b["ratings"][code(2)]["tags"] = ["grain/halftone"]  # L in reversed pair
        a["ratings"][code(4)]["tags"] = ["damage over face"]
        b["ratings"][code(7)]["tags"] = ["grain/halftone", "damage over face"]
        a["ratings"][code(8)]["tags"] = ["blur", "low-resolution", "exposure",
                                         "occlusion", "profile"]
        result = sg.score(trial, a, b)
        p = result["primary"]
        self.assertEqual((p["pairs"], p["rating_ties"], p["untied"]), (6, 1, 5))
        self.assertEqual((p["g_wins"], p["l_wins"], p["g_win"]["rate"]), (3, 2, 0.6))
        self.assertAlmostEqual(p["g_win"]["exact_95"][0], 0.146632799634673)
        self.assertAlmostEqual(p["g_win"]["exact_95"][1], 0.947255049473683)
        harms = p["g_harms"]
        self.assertEqual(harms["lower_rated"], 2)
        self.assertEqual(harms["at_least_two_points"], 1)
        self.assertEqual(harms["loss_by_points"]["0.5"], 1)
        self.assertEqual(result["sensitivity"]["a"]["g_harms"]["at_least_one_point"], 2)
        self.assertEqual(result["sensitivity"]["b"]["rating_ties"], 1)
        t = result["texture"]
        self.assertEqual([t[k]["pairs"] for k in ("clean", "one_tagged", "both_tagged")],
                         [2, 3, 1])
        self.assertEqual(t["one_tagged"]["untied"], 2)
        self.assertEqual(t["one_tagged_by_side"]["L"]["l_wins"], 1)
        self.assertEqual(t["one_tagged_by_side"]["G"]["rating_ties"], 1)
        self.assertTrue(t["descriptive_only"])
        trace = result["ablations"]["trace"]
        self.assertEqual((trace["score_ties"], trace["rating_ties"], trace["both_tied"]),
                         (2, 1, 1))
        self.assertEqual((trace["untied_on_both"], trace["wins"]), (4, 4))
        self.assertEqual(trace["g_vs_ablation_when_discordant"]["l_wins"], 2)
        smooth = result["ablations"]["smoothed_L"]
        self.assertEqual((smooth["wins"], smooth["losses"], smooth["score_ties"]), (2, 3, 0))

    def test_exact_endpoints_minimum_and_null_denominators(self):
        for pairs, expected in [
            ([WIN] * 35 + [TIE] * 37, "inconclusive"),
            ([LOSS] * 35, "inconclusive"),
            ([WIN] * 36, "further_validation"),
            ([LOSS] * 36, "target_ruled_out_in_sample"),
            ([WIN] * 36 + [LOSS] * 24, "inconclusive"),
            ([TIE] * 36, "inconclusive"),
            ([], "inconclusive"),
        ]:
            with self.subTest(n=len(pairs), expected=expected):
                result = sg.score(*fixture(pairs))
                self.assertTrue(result["quality"]["pass"])
                self.assertEqual(result["decision"], expected)
                p = result["primary"]
                if p["untied"] == 0:
                    self.assertEqual(p["g_win"], {"rate": None, "exact_95": None})
                elif p["untied"] == 36:
                    lo, hi = p["g_win"]["exact_95"]
                    boundary = 0.025 ** (1 / 36)
                    if p["g_wins"]:
                        self.assertAlmostEqual(lo, boundary)
                        self.assertEqual(hi, 1)
                    else:
                        self.assertEqual(lo, 0)
                        self.assertAlmostEqual(hi, 1 - boundary)

    def test_repeats_only_affect_quality(self):
        trial, a, b = fixture([WIN] * 36)
        first_repeat = len(trial["rows"])
        for i in range(3):
            a["ratings"][code(first_repeat + i)] = {
                "r": 4 if i == 0 else 3, "tags": ["grain/halftone"]}
        result = sg.score(trial, a, b)
        self.assertEqual(result["quality"]["first_codes_n"], 96)
        self.assertAlmostEqual(result["quality"]["spearman"], 1)
        self.assertEqual(result["quality"]["repeats"]["a"]["within_one"], 10)
        self.assertEqual(result["texture"]["clean"]["pairs"], 36)
        self.assertEqual(result["decision"], "further_validation")
        a["ratings"][code(first_repeat + 3)]["r"] = 3
        failed = sg.score(trial, a, b)
        self.assertEqual(failed["decision"], "descriptive_only")
        self.assertEqual(failed["primary"], result["primary"])
        self.assertEqual(failed["quality"]["repeats"]["b"]["within_one"], 12)

    def test_interleaved_deck_and_named_metrics_preserve_results(self):
        trial, a, b = fixture([WIN, LOSS, TIE])
        n = len(trial["rows"])
        a["ratings"][code(n)] = {"r": 2, "tags": ["grain/halftone"]}
        expected = sg.score(trial, a, b)
        # Move controls ahead of pairs and put each repeat next to its first view.
        order = []
        for i in reversed(range(n)):
            order.append(code(i))
            if i < 12:
                order.append(code(n + i))
        for obj, field in ((trial, "codes"), (a, "ratings"), (b, "ratings")):
            original = obj[field]
            obj[field] = {code(i): original[c] for i, c in enumerate(order)}
        for row in trial["rows"]:
            for scores in [row] + [row[k] for k in ("blurred", "noisy") if k in row]:
                scores["trace"] = scores.pop("T")
                scores["smoothed_L"] = scores.pop("S")
        self.assertEqual(sg.score(trial, a, b), expected)

    def test_spearman_threshold_with_ties(self):
        trial, a, b = fixture([WIN] * 8)  # 40 first codes
        for swaps, expected in ((4, True), (5, False)):
            for c, i in trial["codes"].items():
                value = 1 if i < 20 else 5
                a["ratings"][c]["r"] = value
                b["ratings"][c]["r"] = 6 - value if i % 20 < swaps else value
            quality = sg.score(trial, a, b)["quality"]
            self.assertAlmostEqual(quality["spearman"], 1 - swaps / 10)
            self.assertEqual(quality["pass"], expected)

    def test_constant_or_disagreeing_reader_is_descriptive(self):
        trial, a, b = fixture([WIN] * 36)
        for view in b["ratings"].values():
            view["r"] = 6 - view["r"]
        result = sg.score(trial, a, b)
        self.assertEqual(result["decision"], "descriptive_only")
        self.assertAlmostEqual(result["quality"]["spearman"], -1)
        self.assertEqual(result["sensitivity"]["a"]["g_wins"], 36)
        self.assertEqual(result["sensitivity"]["b"]["l_wins"], 36)
        for view in b["ratings"].values():
            view["r"] = 3
        result = sg.score(trial, a, b)
        self.assertIsNone(result["quality"]["spearman"])
        self.assertEqual(result["decision"], "descriptive_only")
        self.assertEqual(result["primary"]["g_wins"], 36)

    def test_texture_floor_uses_untied_pairs(self):
        for last, descriptive in [(TIE, True), (WIN, False)]:
            trial, a, b = fixture([WIN] * 19 + [last])
            for i in range(20):
                b["ratings"][code(2 * i)]["tags"] = ["damage over face"]
            texture = sg.score(trial, a, b)["texture"]
            self.assertEqual(texture["one_tagged"]["pairs"], 20)
            self.assertEqual(texture["descriptive_only"], descriptive)

    def test_random_controls_and_degradation_against_own_original(self):
        result = sg.score(*fixture([LOSS] * 10))
        real = result["random_controls"]
        self.assertEqual(real["n"], 24)
        self.assertAlmostEqual(real["spearman"]["G"]["mean"], 1)
        self.assertAlmostEqual(real["spearman"]["L"]["a"], -1)
        self.assertIsNone(real["spearman"]["trace"]["b"])
        artificial = result["degraded_vs_original"]
        for key in ("G", "L", "trace", "smoothed_L"):
            self.assertEqual(artificial["blurred"][key]["lower"], 24)
            noisy = artificial["noisy"][key]
            self.assertEqual((noisy["n"], noisy["higher"], noisy["tied"], noisy["lower"]),
                             (24, 8, 8, 8))
            self.assertAlmostEqual(noisy["outscores_original"]["rate"], 1 / 3)

    def test_reject_malformed_ratings_including_hidden_repeats(self):
        for entry in ([1], {"r": 3}, {"r": 3, "tags": "blur"},
                      {"r": 3, "tags": ["grain"]}, {"r": 3, "tags": ["blur", "blur"]},
                      {"r": 3, "tags": [[]]}, {"r": 3, "tags": [], "note": "ignored"},
                      *({"r": x, "tags": []} for x in [True, 3.0, None, 0, 6, "3"])):
            with self.subTest(entry=entry):
                trial, a, b = fixture()
                b["ratings"][code(35)] = entry
                with self.assertRaises(sg.InvalidInput):
                    sg.score(trial, a, b)

    def test_invalid_coverage_pair_and_control_fail_closed(self):
        for change in (
            lambda t, a: a["ratings"].pop(code(0)),
            lambda t, a: a["ratings"].update(V000={"r": 3, "tags": []}),
            lambda t, a: t["codes"].update(V001=False),
            lambda t, a: t["codes"].update(V001=26),
            lambda t, a: t["codes"].update(V001=1),  # triplicate
            lambda t, a: t["codes"].update(V026=24),  # missing unique row
            lambda t, a: t["codes"].pop(code(37)),
            lambda t, a: t.update(pairs=73),
            lambda t, a: t["rows"][1].update(file=t["rows"][0]["file"]),
            lambda t, a: t["rows"][0].update(G=1),
            lambda t, a: t["rows"][0].update(L=4),
            lambda t, a: t["rows"][0].update(G=True),
            lambda t, a: t["rows"][0].update(trace=9),
            lambda t, a: t["rows"][-1].pop("blurred"),
            lambda t, a: t["rows"][-1]["noisy"].update(S=float("nan")),
        ):
            with self.subTest(line=change.__code__.co_firstlineno):
                trial, a, b = fixture([WIN])
                change(trial, a)
                with self.assertRaises(sg.InvalidInput):
                    sg.score(trial, a, b)

    def test_cli_only_emits_aggregates_and_rejects_duplicate_json_keys(self):
        texts = [json.dumps(x) for x in fixture([TIE])]
        status, out, err = cli(*texts)
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(out)["sample"]["screening"]["previous"], 3)
        for marker in ("V001", "synthetic-source", "private", "NaN", "Infinity"):
            self.assertNotIn(marker, out)
        for invalid in (texts[1].replace('"V001":', '"V001": {}, "V001":'),
                        '{"ratings": NaN}', '{"private":', '{"ratings":{}}'):
            status, out, err = cli(texts[0], invalid, texts[2])
            self.assertNotEqual(status, 0)
            self.assertEqual(out, "")
            self.assertNotIn("private", err)
            self.assertNotIn("V001", err)


if __name__ == "__main__":
    unittest.main()
