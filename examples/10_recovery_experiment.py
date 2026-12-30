# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Paired-stream recovery, mutable inputs and local CPU costs.

Run with PYTHONPATH=src python -S examples/10_recovery_experiment.py. To compare
revisions, use the same script and point PYTHONPATH at each checkout's src.
The 20 schedules exhaust the order-preserving merges of two length-3 streams.
Counts describe this design only. Timings include no disk or network I/O.
"""

from __future__ import annotations

import gc
import hashlib
import json
import platform
import random
import statistics
import struct
import time
from itertools import combinations
from pathlib import Path

from sequential_analysis import Observation, PositionalPair, Run, core, delivery, difference, run_sync, runtime
from sequential_analysis.procedures import SPRT, BootstrapParticleFilter, Gaussian
from sequential_analysis.sources import ObservationLog
from sequential_analysis.version import __version__

ORDERS = ["".join("a" if j in a else "b" for j in range(6)) for a in combinations(range(6), 3)]
SEED = 13
BATCHES = 11
ORDER_SEED = 41


def sprt():
    return SPRT(Gaussian(1.0), 0.0, 1.0)


def particles():
    return BootstrapParticleFilter(q=0.01, r=1.0, particles=32)


def bits(x):
    """Preserve container and scalar types and distinguish both signs of zero."""
    if isinstance(x, float):
        return struct.pack(">d", x)
    if isinstance(x, dict):
        return {k: bits(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(bits(v) for v in x)
    return type(x), x


def state(run):
    return bits((run.t, run.procedure.encode_state(run.state), run.rng_state, run.terminal, run.history_digest))


def output(run, event):
    return bits((event.run_id, event.t, run.procedure.encode_output(event.output), event.terminal))


def dump(run):
    return json.dumps(run.checkpoint(), separators=(",", ":"), allow_nan=False).encode()


def recovery(procedure, key, seed):
    def topology():
        return PositionalPair(("a", "b")).map(difference("a", "b", out=key))

    # Bypass delivery, pairing, mapping and recovery for the reference.
    direct = Run(procedure(), seed=seed, run_id="trial")
    states, outputs = [state(direct)], []
    for value in (1.0, 1.5, 3.0):
        outputs.append(output(direct, direct.step({key: value})))
        states.append(state(direct))

    values = {"a": (1.0, 2.0, 3.0), "b": (0.0, 0.5, 0.0)}
    passed = {"resume": 0, "redeliver_prefix": 0}
    duplicates = 0
    for order in ORDERS:
        messages = []
        steps = [0]
        counts = {"a": 0, "b": 0}
        for source in order:
            seq = counts[source]
            messages.append(Observation(source, values[source][seq], seq=seq))
            counts[source] += 1
            steps.append(min(counts.values()))
        for cut in range(7):
            for mode in passed:
                run = Run(procedure(), topology=topology(), seed=seed, run_id="trial")
                run.start()
                for i in range(7):
                    where = (key, order, cut, mode, i)
                    if i == cut:
                        before = bits((run.topology.state(), run.delivery.state()))
                        run = Run.restore(procedure(), json.loads(dump(run)), topology=topology())
                        run.start()
                        assert bits((run.topology.state(), run.delivery.state())) == before, where
                        assert state(run) == states[steps[i]], where
                        if mode == "redeliver_prefix":
                            repeated = run.offer_batch(messages[:cut])
                            assert not repeated and run.delivery.duplicates == cut, where
                            duplicates += run.delivery.duplicates
                    assert state(run) == states[steps[i]], where
                    if i < 6:
                        events = run.offer(messages[i])
                        assert [output(run, e) for e in events] == outputs[steps[i] : steps[i + 1]], where
                passed[mode] += 1
    return {"passed": passed, "duplicates_suppressed": duplicates, "final_digest": direct.history_digest}


def vector_topology():
    return PositionalPair(("a", "b")).map(lambda row: {"x": row["a"][0] - row["b"]}, "delta")


def vector_run(log=None):
    return Run(sprt(), topology=vector_topology(), log=log, run_id="cost", clock=lambda: 0.0)


def reuse(copy_at_entry):
    """Overwrite the first producer buffer immediately after offer returns."""
    mismatches = []
    for order in ORDERS:
        log = ObservationLog()
        live = vector_run(log)
        counts = {"a": 0, "b": 0}
        for source in order:
            seq = counts[source]
            if source == "a":
                buffer = [5.0]
                live.offer(Observation(source, buffer.copy() if copy_at_entry else buffer, seq=seq))
                if seq == 0:
                    buffer[0] = -5.0
            else:
                live.offer(Observation(source, 0.0, seq=seq))
            counts[source] += 1
        replay = vector_run()
        run_sync(replay, log, stop_on_terminal=False)
        assert replay.terminal and live.terminal and replay.t == live.t == 1
        assert replay.state.llr == 4.5
        if live.state.decision != replay.state.decision:
            assert live.state.llr == -5.5
            mismatches.append(order)
        else:
            assert state(live) == state(replay)
    if copy_at_entry:
        assert not mismatches
    return {"orders": len(ORDERS), "decision_mismatches": mismatches}


def measure(cases):
    """Shuffle cases within each round to spread clock-speed drift across conditions."""
    order_rng = random.Random(ORDER_SEED)
    for batch in range(BATCHES + 1):
        order_rng.shuffle(cases)
        for function, n, result in cases:
            start = time.process_time_ns()
            for _ in range(n):
                function()
            elapsed = time.process_time_ns() - start
            if batch:  # discard one warm-up batch for each condition
                result["samples"].append(elapsed / (1000 * n))
    for _, _, result in cases:
        q1, median, q3 = statistics.quantiles(result["samples"])
        result.update(median=median, q1=q1, q3=q3)


def register(cases, function, n):
    result = {"batch_size": n, "samples": []}
    cases.append((function, n, result))
    return result


def recovery_cost(cases, size):
    run = vector_run()
    run.start()
    for i in range(size):
        run.offer(Observation("a", [float(i)], seq=i))
    payload = dump(run)

    def restore():
        return Run.restore(sprt(), json.loads(payload), topology=vector_topology(), clock=lambda: 0.0)

    restored = restore()
    assert bits(restored.topology.state()) == bits(run.topology.state())
    assert bits(restored.delivery.state()) == bits(run.delivery.state())
    n = max(3, 60 // (1 + size // 12))
    return {
        "unpaired": size,
        "bytes": len(payload),
        "save": register(cases, lambda: dump(run), n),
        "restore": register(cases, restore, n),
    }


def offer_cost(cases, width):
    value = [float(j) for j in range(width)]

    def batch(copy_at_entry):
        run = vector_run()
        for i in range(100):
            run.offer(Observation("a", value.copy() if copy_at_entry else value, seq=i))

    return {
        "width": width,
        "reuse": register(cases, lambda: batch(False), 5),
        "adapter_copy": register(cases, lambda: batch(True), 5),
    }


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so that recovery checks are enabled.")
    # Source fingerprints distinguish a patch from its base even at the same version.
    report = {
        "source_sha256": {
            module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
            for module in (core, delivery, runtime)
        },
        "sequential_analysis": __version__,
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "machine": platform.machine(),
        "system": platform.system(),
        "particle_seed": SEED,
        "benchmark_order_seed": ORDER_SEED,
        "sprt": recovery(sprt, "x", None),
        "particle_filter": recovery(particles, "y", SEED),
        "reuse": reuse(False),
        "adapter_copy": reuse(True),
    }
    cases = []
    report["checkpoint_cpu_us"] = [recovery_cost(cases, n) for n in (0, 1, 16, 256, 1024)]
    report["run_and_100_offers_cpu_us"] = [offer_cost(cases, d) for d in (1, 16, 256)]
    enabled = gc.isenabled()
    gc.disable()
    try:
        measure(cases)
    finally:
        if enabled:
            gc.enable()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
