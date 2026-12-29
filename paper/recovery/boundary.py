# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""A direct likelihood ratio and a plan can round differently near a tie."""

from __future__ import annotations

from sequential_analysis import trajectory
from sequential_analysis.procedures import Gaussian, PlanTest, TwoSPRT


def boundary():
    test = TwoSPRT(Gaussian(1.0), 0.0, 0.5)
    plan = PlanTest(test.as_plan())
    for last in [0.25, 0.250000000000001]:
        xs = [{"x": 0.25}] * 95 + [{"x": last}]
        print("last", last, "TwoSPRT and PlanTest:", *[trajectory(p, xs)[-1][0] for p in (test, plan)])


if __name__ == "__main__":
    boundary()
