# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Regression tests for the paired Gaussian operating-characteristic study."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "04_kiefer_weiss_oc.py"


class Recorder:
    """Collect all observations for a procedure with a fixed stopping time."""

    def __init__(self, limit):
        self.limit = limit
        self.paths = []

    def initial_state(self):
        self.paths.append([])
        return SimpleNamespace(n=0, decision=None)

    def is_terminal(self, state):
        return state.n == self.limit

    def step(self, state, x, rng):
        self.paths[-1].append(x["x"])
        return SimpleNamespace(n=state.n + 1, decision=None), None


@unittest.skipUnless(EXAMPLE.is_file(), "Source examples unavailable in wheel-only test tree")
class TestOCExample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("oc_example", EXAMPLE)
        cls.oc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.oc)

    def test_integrated_calibration_without_simulation(self):
        with patch.object(self.oc, "SplitMix64", None):
            target = self.oc.error_probability()
            a = self.oc.matched_threshold(target)
        # Independent check using scipy.special.roots_legendre and ndtr, 128 nodes.
        self.assertAlmostEqual(target, 0.0378584933243, places=10)
        self.assertAlmostEqual(a, 2.43515728170638, places=9)
        self.assertAlmostEqual(self.oc.error_probability(a, order=64), target, places=10)
        with self.assertRaises(ValueError):
            self.oc.matched_threshold(0.9)

    def test_paths_stay_paired_after_unequal_stops_and_reordering(self):
        short, long = Recorder(2), Recorder(5)
        for proc in (short, long, long, short):
            self.oc.evaluate(proc, 0.25, 4)
        self.assertEqual(short.paths, [path[:2] for path in long.paths])
        self.assertEqual(long.paths[:4], long.paths[4:])
        self.assertEqual(len({tuple(path) for path in short.paths}), 4)

    def test_standard_error_of_differences(self):
        self.assertEqual(self.oc.mean_se([-2, 0]), (-1.0, 1.0))
        with self.assertRaises(ValueError):
            self.oc.main(1)
