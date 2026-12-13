"""Synthetic hourly closes and OOS forecasts. No market or strategy evidence."""

import math
import unittest

import numpy as np

from sigforge.layer2_forecast.volatility import WalkForwardPoint
from sigforge.layer7_evolution.research import ai_model_benchmark as bench


class HarProbabilityTest(unittest.TestCase):
    def test_dataset_identity_includes_clock(self):
        prices = np.full(850, 100.0)
        a = bench.evaluate_har_rv_benchmark(prices, start_ts_ms=0)
        b = bench.evaluate_har_rv_benchmark(prices, start_ts_ms=3_600_000)
        self.assertNotEqual(a["input_lineage"]["logical_dataset_hash"], b["input_lineage"]["logical_dataset_hash"])
        self.assertEqual(a["input_lineage"]["clock_source"], "ASSUMED_HOURLY")
        self.assertEqual(a["probability_comparison"]["status"], "INSUFFICIENT_DATA")
        self.assertIsNone(a["probability_comparison"]["brier_skill_vs_naive"])

    def test_bad_clocks_and_parameters(self):
        prices = np.full(850, 100.0)
        stamps = [i * 3_600_000 for i in range(850)]
        for kwargs in ({"horizon": False}, {"refit_every": 0}, {"start_ts_ms": 1.4},
                       {"close_ts_ms": stamps[1:]}, {"close_ts_ms": stamps[:-1] + [stamps[-2]]},
                       {"close_ts_ms": stamps[:-1] + [stamps[-1] + 1]},
                       {"close_ts_ms": stamps, "start_ts_ms": 100}):
            with self.subTest(kwargs=tuple(kwargs)), self.assertRaises(ValueError):
                bench.evaluate_har_rv_benchmark(prices, **kwargs)

    def test_current_outcome_is_not_in_its_forecast(self):
        past = [WalkForwardPoint(i, 0., 0., 0., 0.) for i in range(20)]
        # Prior residuals are zero. For the forecast at 20 only HAR exceeds monthly.
        for y in (-1., 1.):
            rows = past + [WalkForwardPoint(20, y, 1., 0., 0.)]
            result = bench._oos_risk_probabilities(rows, horizon=1)
            self.assertEqual(result["har"]["n_obs"], 1)
            self.assertAlmostEqual(result["har"]["mean_predicted_prob"], 21 / 22, places=6)
            self.assertAlmostEqual(result["naive"]["mean_predicted_prob"], 1 / 22, places=6)
            self.assertAlmostEqual(result["har"]["log_loss"], -math.log((21 if y > 0 else 1) / 22))
        with self.assertRaises(ValueError):
            bench._oos_risk_probabilities(past, horizon=2)

    def test_real_benchmark_path_with_hourly_fixture(self):
        rng = np.random.default_rng(20261213)
        prices = np.exp(np.cumsum(rng.normal(0, 0.01, 1_500)))
        stamps = np.arange(len(prices)) * 3_600_000
        report = bench.evaluate_har_rv_benchmark(prices, close_ts_ms=stamps, horizon=4, refit_every=24)
        cmp = report["probability_comparison"]
        self.assertEqual(report["input_lineage"]["clock_source"], "SUPPLIED_HOURLY")
        self.assertEqual(cmp["status"], "EVALUATED")
        self.assertFalse(cmp["authorizes_orders"])
        self.assertEqual(cmp["naive"]["n_obs"], report["metrics"]["n"] - 20)
        self.assertEqual(cmp["har"]["n_obs"], cmp["naive"]["n_obs"])
        self.assertAlmostEqual(cmp["brier_skill_vs_naive"],
                               1 - cmp["har"]["brier_score"] / cmp["naive"]["brier_score"], places=6)

    def test_invalid_probability_is_not_clipped_to_perfection(self):
        for labels, scores in (([1], [1.2]), ([0.7], [1]), ([0], [-0.1])):
            with self.assertRaises(ValueError):
                bench.compute_probability_calibration(labels, scores)
