# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Separate numerical design accuracy from exact execution of a carried plan."""
from __future__ import annotations

import hashlib
import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from sequential_analysis import IncompatibleCheckpoint, Run
from sequential_analysis.canonical import canonical_json
from sequential_analysis.group_sequential import group_sequential_design
from sequential_analysis.plans import GROUP_PLAN_FORMAT, freeze_group_plan, load_group_plan
from sequential_analysis.procedures import (
    GroupSequentialLogRank,
    GroupSequentialMonitor,
    GroupSequentialProportions,
    GroupSequentialTest,
    GroupSequentialTwoMeans,
)


def resign(plan):
    data = {"format": plan["format"], "procedure": plan["procedure"]}
    plan["sha256"] = hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()
    return plan


def wire(value):
    return json.loads(json.dumps(value, allow_nan=False))


class GroupPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "conformance" / "procedures.json"
        cls.vectors = {v["case"]: v for v in json.loads(path.read_text(encoding="utf-8"))}

    def test_design_accuracy_separately_from_execution(self):
        design = group_sequential_design(0.025, [0.25, 0.5, 0.75, 1.0], "obrien-fleming",
                                         futility="pocock", power=0.85)
        for key, proc in (("group_sequential_logrank", GroupSequentialLogRank.from_design(design, 80)),
                          ("group_sequential_two_means_t", GroupSequentialTwoMeans.from_design(design, 160, None))):
            want = wire(self.vectors[key]["procedure"])
            got = proc.identity()
            for field in ("bounds", "futility"):
                actual, expected = got["config"].pop(field), want["config"].pop(field)
                self.assertEqual(len(actual), len(expected))
                for i, x in enumerate(actual):
                    self.assertTrue(math.isclose(x, expected[i], rel_tol=1e-12, abs_tol=1e-12))
            self.assertEqual(got, want)

    def test_checkpoint_round_trip_and_threshold_identity(self):
        for key, cls in (("group_sequential_logrank", GroupSequentialLogRank),
                         ("group_sequential_two_means_t", GroupSequentialTwoMeans)):
            v = self.vectors[key]
            for second_bound in (2.963131595794306, 2.963131595794305):
                config = wire(v["procedure"]["config"])
                config["bounds"][1] = second_bound
                original = cls(**config)
                plan = wire(freeze_group_plan(original))
                self.assertEqual(plan["format"], GROUP_PLAN_FORMAT)
                self.assertEqual(plan, resign(wire(plan)))
                live = Run(load_group_plan(plan))
                for row in v["inputs"][:12]:
                    live.step(row)
                checkpoint = wire(live.checkpoint())
                with patch("sequential_analysis.procedures.group_sequential.t_isf_log", side_effect=AssertionError):
                    resumed = Run.restore(load_group_plan(plan), checkpoint)
                resumed.start()
                for row in v["inputs"][12:]:
                    self.assertEqual(live.step(row).output, resumed.step(row).output)
                self.assertEqual(live.state, resumed.state)
                self.assertEqual(resumed.history_digest, v["history_digest"])
                self.assertEqual(resumed.terminal, v["terminal"])
                if cls is GroupSequentialTwoMeans:
                    changed = wire(plan)
                    changed["procedure"]["config"]["t_limits"]["bounds"][1] += 1e-14
                    with self.assertRaises(IncompatibleCheckpoint):
                        Run.restore(load_group_plan(resign(changed)), checkpoint)
                    with self.assertRaises(IncompatibleCheckpoint):
                        Run.restore(original, checkpoint)

    def test_two_ulps_can_change_a_decision(self):
        result = []
        for b in (2.963131595794306, 2.963131595794305):
            proc = GroupSequentialTest(1.0, [2, 4, 6, 8], [4.33, b, 2.36, 2.01],
                                       futility=[0.08, 0.86, 1.47, 2.01])
            plan = freeze_group_plan(proc)
            run = Run(load_group_plan(plan))
            for x in [1.4815657978971528] * 3:
                run.step({"x": x})
            run = Run.restore(load_group_plan(wire(plan)), wire(run.checkpoint()))
            run.start()
            for x in (1.4815657978971528, -4.0, -4.0):
                event = run.step({"x": x})
                if event.terminal:
                    result.append((run.t, event.output.decision))
                    break
        self.assertEqual(result, [(6, "accept_h0"), (4, "reject_h0")])

    def test_load_uses_detached_thresholds_for_both_means_procedures(self):
        for cls in (GroupSequentialTest, GroupSequentialTwoMeans):
            original = cls(None, [10, 20], [3, 2], futility=[0.2, 1.5])
            plan = freeze_group_plan(original)
            with patch.object(cls, "_converted", side_effect=AssertionError):
                proc = load_group_plan(wire(plan))
            self.assertEqual(freeze_group_plan(proc), plan)
            self.assertEqual(proc.bound_at(1), original.bound_at(1))
            self.assertEqual(proc._futility, original._futility)
            plan["procedure"]["config"]["t_limits"]["bounds"][1] = 100
            self.assertEqual(proc.bound_at(1), original.bound_at(1))

    def test_proportions_and_unsupported_monitor(self):
        p = GroupSequentialProportions([50, 100], [3, 2], arms=(4, 2), alternative="less")
        self.assertEqual(load_group_plan(wire(freeze_group_plan(p))).identity(), p.identity())
        with self.assertRaises(ValueError):
            freeze_group_plan(GroupSequentialMonitor(0.05, 100.0))

    def test_format_integrity_and_reconstruction_checks(self):
        plan = freeze_group_plan(GroupSequentialTest(None, [10], [2]))
        with self.assertRaises(ValueError):
            load_group_plan({**plan, "format": "sequential-analysis.group-plan/2"})
        changed = wire(plan)
        changed["procedure"]["config"]["bounds"][0] += 1e-14
        with self.assertRaisesRegex(ValueError, "checksum"):
            load_group_plan(changed)
        for field in ("name", "version"):
            changed = wire(plan)
            changed["procedure"][field] = "unknown"
            with self.assertRaises(ValueError):
                load_group_plan(resign(changed))
        for limits in (None, {}, {"bounds": [], "futility": None}, {"bounds": [2], "futility": [3]}):
            changed = wire(plan)
            changed["procedure"]["config"]["t_limits"] = limits
            with self.assertRaises(ValueError):
                load_group_plan(resign(changed))
        for field in ("label", "t_limits"):
            changed = wire(plan)
            del changed["procedure"]["config"][field]
            with self.assertRaises(ValueError):
                load_group_plan(resign(changed))
