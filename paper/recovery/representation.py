# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Compare named and positional object access, and recovery from two input sources."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from sequential_analysis import Delivery, Observation, PositionalPair, Run, run_sync
from sequential_analysis.persistence import load_checkpoint, save_checkpoint
from sequential_analysis.procedures import SPRT, Gaussian
from sequential_analysis.sources import ObservationLog


def test():
    return SPRT(Gaussian(1.0), 0.0, 1.0)


def record(label, run):
    print(label, run.t, run.state.llr, run.state.decision)


def json_keys(by_name):
    def top():
        def convert(row):
            a = row["a"]
            selected = a["z"] if by_name else next(iter(a.values()))
            return {"x": selected - row["b"]}

        return PositionalPair(("a", "b")).map(convert, "named" if by_name else "first")

    print("JSON object:", "explicit field" if by_name else "first field by iteration")
    log = ObservationLog()
    live = Run(test(), topology=top(), log=log)
    live.offer(Observation("a", {"z": 5.0, "a": -5.0}, seq=0))
    cp = live.checkpoint()
    with TemporaryDirectory() as d:
        path = Path(d) / "cp.json"
        save_checkpoint(path, cp)
        disk = load_checkpoint(path)
    b = Observation("b", 0.0, seq=0)
    live.offer(b)
    record("live", live)
    expected = 4.5 if by_name else -5.5
    for label, saved, llr in [("JSON unsorted", json.loads(json.dumps(cp)), expected), ("save/load", disk, expected)]:
        resumed = Run.restore(test(), saved, topology=top(), log=None)
        resumed.start()
        resumed.offer(b)
        record(label, resumed)
        assert resumed.state.llr == llr
    replayed = Run(test(), topology=top())
    run_sync(replayed, log)
    record("replay", replayed)
    assert live.state.llr == replayed.state.llr == expected


def release_order():
    print("Two sources feeding the same input")
    a1 = Observation("x", 5.0, source="A", seq=1)
    a0 = Observation("x", 0.5, source="A", seq=0)
    b0 = Observation("x", -5.0, source="B", seq=0)
    run = Run(test(), delivery=Delivery("sequence"))
    run.offer(a1)
    cp = json.dumps(run.checkpoint())
    run.offer_batch([a0, b0])
    record("live A1 | A0 B0", run)
    assert run.state.llr == 4.5
    for order, expected in [([a1, a0, b0], 4.5), ([a0, a1, b0], 4.5), ([a0, b0, a1], -5.5)]:
        r = Run.restore(test(), json.loads(cp), delivery=Delivery("sequence"))
        r.start()
        r.offer_batch(order)
        record("restore " + " ".join(f"{m.source}{m.seq}" for m in order), r)
        assert r.t == 2 and r.state.llr == expected


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O.")
    json_keys(False)
    json_keys(True)
    release_order()
