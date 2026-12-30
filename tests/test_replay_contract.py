# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Replay across changes in JSON field order and gaps in source sequences."""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from functools import partial
from pathlib import Path

from sequential_analysis import (
    Delivery,
    KeyJoin,
    Observation,
    PositionalPair,
    Run,
    TimeAlign,
    load_checkpoint,
    run_async,
    run_sync,
    save_checkpoint,
)
from sequential_analysis.procedures import ACCEPT_H0, REJECT_H0, SPRT, Gaussian
from sequential_analysis.sources import ObservationLog, skip_to


def procedure():
    return SPRT(Gaussian(1.0), 0.0, 1.0)


def first_field(row):
    # Intentionally sensitive to object enumeration. A different field reverses the decision.
    return {"x": next(iter(row["a"][0].values())) - row["b"]}


class ObservationFields(unittest.TestCase):
    def test_buffered_objects_have_one_order_at_every_cut(self):
        for factory in (PositionalPair, KeyJoin, partial(TimeAlign, tolerance=0.0)):
            # UTF-16 orders U+10000 before U+E000, unlike json.dump(sort_keys=True).
            for fields in ({"z": 5.0, "a": -5.0}, {"\ue000": 5.0, "\U00010000": -5.0}):
                with self.subTest(factory=factory, fields=fields):
                    self.check_buffer(factory, fields)

    def check_buffer(self, factory, fields):
        def topology():
            return factory(("a", "b")).map(first_field, "first")

        log = ObservationLog()
        live = Run(procedure(), topology=topology(), log=log)
        original = list(fields)
        live.offer(Observation("a", [fields], seq=0, key="p", time=1.0))
        checkpoint = live.checkpoint()
        self.assertEqual(list(fields), original)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            save_checkpoint(path, checkpoint)
            saved = load_checkpoint(path)
        reordered = json.loads(json.dumps(checkpoint), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
        partner = Observation("b", 0.0, seq=0, key="p", time=1.0)
        live.offer(partner)
        self.assertEqual((live.t, live.state.llr, live.state.decision), (1, -5.5, ACCEPT_H0))
        for cut in (checkpoint, reordered, saved):
            resumed = Run.restore(procedure(), cut, topology=topology(), log=None)
            run_sync(resumed, [partner])
            self.assertEqual((resumed.state, resumed.history_digest), (live.state, live.history_digest))
        replayed = Run(procedure(), topology=topology())
        run_sync(replayed, log)
        self.assertEqual((replayed.state, replayed.history_digest), (live.state, live.history_digest))

    def test_async_snapshot_preserves_named_fields_and_array_order(self):
        async def producer():
            fields = {"z": 5.0, "a": -5.0}
            yield Observation("a", [fields, {"z": -5.0}], seq=0)
            fields.clear()
            yield Observation("b", 0.0, seq=0)

        topology = PositionalPair(("a", "b")).map(lambda row: {"x": row["a"][0]["z"] - row["b"]}, "named")
        run = Run(procedure(), topology=topology)
        asyncio.run(run_async(run, [producer()]))
        self.assertEqual((run.state.llr, run.state.decision), (4.5, REJECT_H0))

    def test_invalid_objects_still_follow_the_invalid_input_policy_at_delivery(self):
        run = Run(procedure(), delivery=Delivery("sequence"), log=ObservationLog())
        bad = [{"a": 0, 1: 1}, {"a": 0, "\ud800": 1}, {"a": 0, "b": (1,)}]
        for seq, fields in enumerate(bad, 1):
            run.offer(Observation("x", fields, seq=seq))
        self.assertEqual(run.counters["invalid_skipped"], 0)
        with self.assertLogs("sequential_analysis", "WARNING"):
            run.offer(Observation("x", 0.5, seq=0))
        self.assertEqual((run.t, run.counters["invalid_skipped"]), (1, len(bad)))
        self.assertEqual(run.delivery.pending(), 0)


class ReleaseOrder(unittest.TestCase):
    def test_replay_includes_held_arrivals_before_the_suffix(self):
        a1 = Observation("x", 5.0, source="A", seq=1)
        a0 = Observation("x", 0.5, source="A", seq=0)
        b0 = Observation("x", -5.0, source="B", seq=0)
        arrivals = [a1, a0, b0]
        live = Run(procedure(), delivery=Delivery("sequence"), log=ObservationLog())
        live.offer(a1)
        self.assertEqual(live.delivery.pending(), 1)
        cut = json.loads(json.dumps(live.checkpoint()))
        self.assertEqual(cut["log"]["count"], 0)
        live.offer_batch([a0, b0])
        self.assertEqual((live.t, live.state.llr, live.state.decision), (2, 4.5, REJECT_H0))

        resumed = Run.restore(procedure(), cut, delivery=Delivery("sequence"), log=None)
        self.assertEqual(resumed.delivery.pending(), 0)
        run_sync(resumed, skip_to(arrivals, resumed.delivery), stop_on_terminal=False)
        self.assertEqual((resumed.state, resumed.history_digest), (live.state, live.history_digest))
        self.assertEqual((resumed.delivery.state(), resumed.counters), (live.delivery.state(), live.counters))

        # Per-source sequence numbers alone permit a different release order.
        other = Run.restore(procedure(), cut, delivery=Delivery("sequence"), log=None)
        run_sync(other, [a0, b0, a1], stop_on_terminal=False)
        self.assertEqual(other.delivery.positions(), live.delivery.positions())
        self.assertEqual((other.t, other.state.llr, other.state.decision), (2, -5.5, ACCEPT_H0))
        self.assertNotEqual(other.history_digest, live.history_digest)
