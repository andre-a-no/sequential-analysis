# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""One run, three executors in turn: Python, then the TypeScript executor, then Python again.

The run is checkpointed by Python, continued by the TypeScript executor
(ts/, through its command line) from that checkpoint, and its checkpoint
restored by Python, which finishes the run.  The history digest must be
the one of the uninterrupted Python run, bit for bit, and the state and
outputs equal (to the last bit where the arithmetic is +, -, *, /, sqrt;
within 1e-12 where exp and log are involved, whose last bits the two
platforms' libraries may round differently; a Neumaier compensation term,
the low-order part of a sum, is compared on the scale of that sum).

Skipped unless node is installed and the executor is built
(cd ts && npm ci && npm run build); with REQUIRE_TYPESCRIPT set it fails instead.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sequential_analysis import (
    AsOfJoin,
    Delivery,
    Independent,
    KeyJoin,
    Observation,
    Recorder,
    Run,
    checkpoint_id,
    equivalent,
    load_checkpoint,
    run_sync,
)
from sequential_analysis.canonical import loads
from sequential_analysis.procedures import (
    SPRT,
    ABTest,
    Bernoulli,
    BettingConfidenceSequence,
    BoundedABTest,
    DynamicRegression,
    Gaussian,
    MeanEDetector,
    NormalMixtureSPRT,
    TwoProportionTest,
)
from sequential_analysis.sources import ObservationLog, from_values

from .helpers import ab_units, bars_and_news

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "ts" / "dist" / "src" / "cli.js"
NODE = os.environ.get("NODE") or shutil.which("node")


def cases():
    values = [((i * 7919) % 101) / 101 for i in range(120)]
    last = Observation("x", 2.5, source="A", seq=2**53 - 1, key=2**53)
    return [
        *((f"last sequence number, {policy}", lambda: SPRT(Gaussian(1.0), 0.0, 1.0), Independent,
           lambda policy=policy: Delivery(policy, start=2**53 - 1),
           [last, last, Observation("x", -5.0, source="B", seq=2**53 - 1)])
          for policy in ("arrival", "sequence", "strict")),
        ("Gaussian SPRT, large real in TypeScript", lambda: SPRT(Gaussian(1.0), 0.0, 1.0), Independent, Delivery,
         list(from_values("x", [0.5, 1e17, -5.0]))),
        ("mixture SPRT", lambda: NormalMixtureSPRT(1.0, 0.5, stop_on_reject=False), Independent, Delivery,
         list(from_values("x", [v - 0.3 for v in values]))),
        ("Bernoulli SPRT, sequence policy", lambda: SPRT(Bernoulli(), 0.3, 0.6, 1e-6, 1e-6), Independent,
         lambda: Delivery("sequence"), list(from_values("x", [int(v < 0.45) for v in values]))),
        ("two proportions, joined events", lambda: TwoProportionTest(alpha=1e-9), lambda: KeyJoin(("arm", "y")),
         Delivery, [o for o in ab_units(120, seed=5) if o.input != "x"]),
        ("A/B test with covariate", lambda: ABTest(covariate=True, start=20), lambda: KeyJoin(("arm", "y", "x")),
         Delivery, ab_units(120, seed=6)),
        ("betting interval across the old midpoint failure", lambda: BettingConfidenceSequence(
            -5, 3, grid=32, backend="python"), Independent, Delivery, list(from_values("x", [1.0] * 600))),
        ("bounded effect interval", lambda: BoundedABTest(grid=32, backend="python"),
         lambda: KeyJoin(("arm", "y")), Delivery, [o for o in ab_units(120, seed=7) if o.input != "x"]),
        ("e-detector", lambda: MeanEDetector(0.5, arl=1e9), Independent, Delivery, list(from_values("x", values))),
        ("news as of bars, decayed", lambda: DynamicRegression(("news_count", "news_sum", "news_decayed",
                                                                "news_decayed_count"), input="r", discount=0.99),
         lambda: AsOfJoin("r", "news", half_life=2.0), Delivery, bars_and_news(60)),
    ]


def normalized(value):
    return json.loads(json.dumps(value))


@unittest.skipUnless((NODE and CLI.exists()) or os.environ.get("REQUIRE_TYPESCRIPT"),
                     "node or the built TypeScript executor (ts/dist) is missing")
class PythonTypeScriptPython(unittest.TestCase):
    def test_a_run_moves_between_executors(self):
        for label, make, topology, delivery, observations in cases():
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                full_rec = Recorder()
                full = Run(make(), topology=topology(), delivery=delivery(), consumers=[full_rec], run_id="r",
                           clock=lambda: 0.0)
                run_sync(full, observations, stop_on_terminal=False)

                a, b = len(observations) // 3, 2 * len(observations) // 3
                rec = Recorder()
                first = Run(make(), topology=topology(), delivery=delivery(), consumers=[rec], run_id="r",
                            clock=lambda: 0.0)
                run_sync(first, observations[:a], stop_on_terminal=False)
                (tmp / "cp.json").write_text(json.dumps(first.checkpoint()))
                (tmp / "obs.jsonl").write_text("".join(json.dumps(o.to_json()) + "\n" for o in observations[a:b]))
                done = subprocess.run(
                    [NODE, str(CLI), "continue", str(tmp / "cp.json"), str(tmp / "obs.jsonl"),
                     "--checkpoint", str(tmp / "cp2.json"), "--outputs", str(tmp / "out.jsonl")],
                    capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(done.returncode, 0, done.stderr)
                ts_outputs = [loads(line)["output"] for line in (tmp / "out.jsonl").read_text().splitlines()]

                second = Run.restore(make(), json.loads((tmp / "cp2.json").read_text()), topology=topology(),
                                     delivery=delivery(), consumers=[rec], clock=lambda: 0.0)
                run_sync(second, observations[b:], stop_on_terminal=False)

                proc = full.procedure
                self.assertEqual(second.history_digest, full.history_digest)
                self.assertEqual(second.t, full.t)
                self.assertEqual(second.counters, full.counters)
                self.assertEqual(second.delivery.state(), full.delivery.state())
                self.assertTrue(equivalent(normalized(proc.encode_state(second.state)),
                                           normalized(proc.encode_state(full.state)), abs_tol=1e-12, rel_tol=1e-12))
                expected = normalized([proc.encode_output(o) for o in full_rec.outputs])
                got = normalized([proc.encode_output(o) for o in rec.outputs[:first.t]]) + ts_outputs + normalized(
                    [proc.encode_output(o) for o in rec.outputs[first.t:]])
                self.assertEqual(len(got), len(expected))
                self.assertTrue(equivalent(got, expected, abs_tol=1e-12, rel_tol=1e-12))
                events = [e["event"] for e in second.provenance["events"]]
                self.assertEqual(events.count("restore"), 2)  # once in TypeScript, once in Python

    def test_large_reals_in_a_shared_log_and_checkpoint(self):
        # The CLI intentionally detaches the log. Use the executor API to
        # append a real measurement and return the log position to Python.
        script = """
          import { readFileSync, writeFileSync } from "node:fs";
          import { checkpointId, restoreFromCheckpoint } from "./ts/dist/src/index.js";
          const path = process.argv[1];
          const run = restoreFromCheckpoint(JSON.parse(readFileSync(path, "utf8")));
          run.start();
          run.offer({input: "x", value: 1e17 + 16, seq: 1, key: 2 ** 53, time: 1e17});
          const cp = run.checkpoint();
          run.close();
          writeFileSync(path, JSON.stringify(cp));
          console.log(checkpointId(cp));
        """
        make = lambda: SPRT(Gaussian(1.0), 0.0, 1.0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cp.json"
            observations = list(from_values("x", [0.5, 1e17 + 16, -5.0]))
            with ObservationLog(Path(tmp) / "rows.jsonl") as log:
                first = Run(make(), log=log)
                first.offer(observations[0])
                path.write_text(json.dumps(first.checkpoint()))
                done = subprocess.run([NODE, "--input-type=module", "-e", script, str(path)], cwd=ROOT,
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
                cp = load_checkpoint(path)
                self.assertEqual(checkpoint_id(cp), done.stdout.strip())
                resumed = Run.restore(make(), cp, log=log)
                resumed.start()
                resumed.offer(observations[2])
                recorded = list(log)
            self.assertEqual(len(recorded), 3)
            self.assertEqual((recorded[1].value, recorded[1].time), (observations[1].value, 1e17))
            self.assertIs(type(recorded[1].value), float)
            self.assertIs(type(recorded[1].key), int)
            self.assertEqual(recorded[1].key, 2**53)
            live, replay = Run(make()), Run(make())
            live.offer_batch(observations)
            replay.offer_batch(recorded)
            for run in (resumed, replay):
                self.assertEqual((run.t, run.state.decision, run.counters["invalid_skipped"]), (2, "reject_h0", 0))
                self.assertEqual(run.state, live.state)
                self.assertEqual(run.history_digest, live.history_digest)


if __name__ == "__main__":
    unittest.main()
