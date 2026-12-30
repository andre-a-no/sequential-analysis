# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Check five Python to TypeScript round trips, including stops, gaps and random state."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from sequential_analysis import Delivery, Observation, Run
from sequential_analysis.procedures import SPRT, BootstrapParticleFilter, Gaussian

CLI = Path(__file__).resolve().parents[2] / "ts/dist/src/cli.js"


def compare(x, y):
    if type(x) in (float, int) and type(y) in (float, int):
        if type(x) is int and type(y) is int:
            assert x == y
        assert math.isclose(x, y, rel_tol=1e-12, abs_tol=1e-12), (x, y)
    elif isinstance(x, dict):
        assert x.keys() == y.keys()
        for k in x:
            compare(x[k], y[k])
    elif isinstance(x, (list, tuple)):
        assert len(x) == len(y)
        for a, b in zip(x, y):
            compare(a, b)
    else:
        assert x == y, (x, y)


def equal_runs(a, b):
    assert (a.t, a.terminal, a.rng_state, a.history_digest) == (b.t, b.terminal, b.rng_state, b.history_digest)
    compare(a.procedure.encode_state(a.state), b.procedure.encode_state(b.state))
    assert a.delivery.state() == b.delivery.state()


def sprt():
    return SPRT(Gaussian(1.0), 0.0, 1.0)


def particles():
    return BootstrapParticleFilter(q=0.01, r=1.0, particles=32)


def check(name, factory, start, middle, suffix, policy="arrival", seed=None):
    def run():
        return Run(factory(), delivery=Delivery(policy), seed=seed, run_id="comparison")

    def outputs(r, batch):
        return [
            dict(t=e.t, output=r.procedure.encode_output(e.output), terminal=e.terminal)
            for m in batch
            for e in r.offer(m)
        ]

    first, ref = run(), run()
    outputs(first, start)
    # The reference receives the original input once. For the gap case
    # the hybrid path must resupply the uncommitted item after restore.
    outputs(ref, start)
    expected = outputs(ref, middle[-1:] if name.startswith("gap") else middle)
    if name.startswith("gap"):
        assert first.delivery.pending() == 1
    with TemporaryDirectory() as d:
        cp, data, cp2, out = [Path(d) / n for n in ["in.json", "data.jsonl", "out.json", "events.jsonl"]]
        cp.write_text(json.dumps(first.checkpoint()))
        data.write_text("".join(json.dumps(m.to_json()) + "\n" for m in middle))
        subprocess.run(
            ["node", str(CLI), "continue", str(cp), str(data), "--checkpoint", str(cp2), "--outputs", str(out)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        got = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
        compare(expected, got)
        resumed = Run.restore(factory(), json.loads(cp2.read_text()), delivery=Delivery(policy))
        resumed.start()
        equal_runs(ref, resumed)
        at_switch = resumed.t
        if name == "particles":
            assert first.rng_state != resumed.rng_state and resumed.rng_state is not None
        else:
            assert resumed.terminal and got[-1]["terminal"] is True
        compare(outputs(ref, suffix), outputs(resumed, suffix))
        equal_runs(ref, resumed)
        if name != "particles":
            assert resumed.t == at_switch
        print(
            name,
            "t at return =",
            at_switch,
            "final t =",
            resumed.t,
            "result =",
            getattr(ref.state, "decision", "filter"),
            "digest and RNG match, states and outputs pass",
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O.")
    for label, x in [("upper", 5.0), ("lower", -5.0)]:
        check(label, sprt, [Observation("x", 0.5, seq=0)], [Observation("x", x, seq=1)], [Observation("x", -x, seq=2)])
    m0, m1 = Observation("x", 1.0, seq=0), Observation("x", 3.0, seq=1)
    check("gap", sprt, [m1], [m1, m0], [Observation("x", -8.0, seq=2)], "sequence")
    m0, m1 = Observation("x", 5.0, seq=0), Observation("x", -5.0, seq=1)
    check("gap_early", sprt, [m1], [m1, m0], [Observation("x", -8.0, seq=2)], "sequence")
    data = [Observation("y", y, seq=i) for i, y in enumerate([1.0, 1.5, 3.0, -0.5, 0.25, 2.0])]
    check("particles", particles, data[:2], data[2:4], data[4:], seed=13)
