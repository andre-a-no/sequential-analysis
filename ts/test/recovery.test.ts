// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
// Commercial licenses for use outside the AGPL: see COMMERCIAL.md
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  IncompatibleCheckpoint,
  KeyJoin,
  NumericalError,
  PositionalPair,
  Run,
  TimeAlign,
  procedures,
  restoreFromCheckpoint,
} from "../src/index.js";

const gaussian = () => new procedures.SPRT(new procedures.Gaussian(), 0, 1);
const limit = 2 ** 53;

test("reusing a checkpoint after restore cannot reverse the first decision", () => {
  const live = new Run(gaussian(), { consumers: [() => { throw new Error("offline"); }] });
  live.step({ x: 2.5 });
  const cp = JSON.parse(JSON.stringify(live.checkpoint()));
  const resumed = Run.restore(gaussian(), cp);
  cp.state.llr = -2;
  cp.consumer_errors[0].error = "edited";
  assert.deepEqual(resumed.consumerErrors, live.consumerErrors);
  resumed.start();
  for (const x of [2.5, -5]) {
    live.step({ x });
    resumed.step({ x });
  }
  assert.deepEqual([resumed.t, resumed.state.decision], [2, "reject_h0"]);
  assert.deepEqual(resumed.state, live.state);
  assert.equal(resumed.historyDigest, live.historyDigest);
});

test("restored topology buffers own nested values in the checkpoint", () => {
  const inputs = ["a", "b"];
  for (const topology of [new PositionalPair(inputs), new KeyJoin(inputs), new TimeAlign(inputs, 0)]) {
    const live = new Run(gaussian(), { topology });
    live.offer({ input: "a", value: { readings: [5] }, key: "pair", time: 0 });
    const cp = JSON.parse(JSON.stringify(live.checkpoint()));
    const resumed = restoreFromCheckpoint(cp);
    const state = cp.topology.state;
    const value = topology instanceof KeyJoin ? state[0][1].a
      : topology instanceof TimeAlign ? state.queues.a[0][1] : state.a[0];
    value.readings[0] = -5;
    assert.deepEqual(resumed.topology.state(), live.topology.state());
  }
});

test("a reconstructed procedure owns the arrays of its input contract", () => {
  const cp = JSON.parse(JSON.stringify(new Run(new procedures.PlanTest([[0, 0]])).checkpoint()));
  const resumed = restoreFromCheckpoint(cp);
  cp.procedure.config.contract.shape.push(1);
  resumed.start();
  resumed.step({ x: 1 });
  assert.deepEqual([resumed.t, resumed.state.decision, resumed.counters.invalid_skipped], [1, "reject_h0", 0]);
});

test("rate counts that overflow or round back to the limit fail before commit", () => {
  for (const increment of [1, limit]) {
    const run = new Run(new procedures.RateRatioTest());
    run.step({ arm: 1, count: limit - 1, exposure: 1 });
    run.step({ arm: 1, count: 1, exposure: 1 });
    const cp = run.checkpoint();
    assert.deepEqual(run.state.counts, [limit, 0]);
    assert.throws(() => run.step({ arm: 1, count: increment, exposure: 1 }), NumericalError);
    assert.equal(run.status, "failed");
    assert.equal(run.t, 2);
    assert.equal(run.historyDigest, cp.history_digest);
    assert.deepEqual(run.state, cp.state);
    const resumed = restoreFromCheckpoint(cp);
    resumed.start();
    resumed.step({ arm: 0, count: 0, exposure: 1 });
    assert.deepEqual(resumed.state.pair_counts, [1, 0]);
    assert.deepEqual(restoreFromCheckpoint(resumed.checkpoint()).state, resumed.state);
  }
});

test("both arm counts contribute even when their sum rounds away one event", () => {
  const run = new Run(new procedures.RateRatioTest(0.05, 2, "two-sided", [1, 0], true, 0.5, 0));
  run.step({ arm: 1, count: limit, exposure: 1 });
  run.step({ arm: 0, count: 1, exposure: 1 });
  const treatment = limit * (Math.log(0.5) - Math.log(2 / 3));
  const control = Math.log1p(-0.5) - Math.log1p(-2 / 3);
  assert.equal(run.state.log_e, treatment + control);
  assert.deepEqual(run.state.pair_counts, [limit, 1]);
  assert.deepEqual(restoreFromCheckpoint(run.checkpoint()).state, run.state);
});

test("a pending rate count must satisfy the integer contract on restore", () => {
  const run = new Run(new procedures.RateRatioTest());
  run.step({ arm: 1, count: limit, exposure: 1 });
  const cp = JSON.parse(JSON.stringify(run.checkpoint()));
  for (const invalid of [-1, limit + 2]) {
    cp.state.pending[1] = invalid;
    assert.throws(() => restoreFromCheckpoint(cp), IncompatibleCheckpoint);
  }
});
