// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
// Commercial licenses for use outside the AGPL: see COMMERCIAL.md
import assert from "node:assert/strict";
import { test } from "node:test";
import { fromIdentity, identity } from "../src/procedure.js";
import { BoundedABTest } from "../src/procedures/ab.js";
import { BettingConfidenceSequence } from "../src/procedures/betting.js";

test("a constant mean on a grid boundary survives the old midpoint failure and a restart", () => {
  const proc = new BettingConfidenceSequence(-5, 3, 0.05, 32);
  let state = proc.initialState();
  for (let i = 1; i <= 1000; i++) {
    if (i === 349) state = proc.decodeState(JSON.parse(JSON.stringify(state)));
    [state] = proc.step(state, { x: 1 });
    assert.ok(state.lower !== null && state.upper !== null && state.lower <= 1 && 1 <= state.upper);
  }
  assert.deepEqual([state.lower, state.upper], [0.75, 1.25]);
});

test("the bounded A/B interval covers a constant score on either arm", () => {
  const proc = new BoundedABTest(0, 1, 0.5, 0.05, 0, "two-sided", [1, 0], 32);
  let state = proc.initialState();
  for (let i = 0; i < 500; i++) {
    const [next, out] = proc.step(state, { arm: i % 2, y: i % 2 ? 0.75 : 0.25 });
    assert.ok(typeof out.lower === "number" && out.lower <= 0.5 && typeof out.upper === "number" && 0.5 <= out.upper);
    state = next;
  }
});

test("scaling preserves endpoints when subtraction rounds or overflows", () => {
  for (const [lower, upper] of [[-1, 0.2], [-Number.MAX_VALUE, Number.MAX_VALUE]]) {
    const proc = new BettingConfidenceSequence(lower, upper, 0.05, 32);
    const [state, out] = proc.step(proc.initialState(), { x: upper });
    assert.equal(out.upper, upper);
    assert.equal(out.mean, upper);
    assert.deepEqual(proc.decodeState(JSON.parse(JSON.stringify(state))), state);
  }
});

test("midpoint identities and malformed intervals cannot be restored as cell states", () => {
  const proc = new BettingConfidenceSequence(0, 1, 0.05, 32);
  for (const p of [proc, new BoundedABTest()]) {
    assert.equal(p.version, "2");
    assert.throws(() => fromIdentity({ ...identity(p), version: "1" }), /version 1/);
  }
  const [state] = proc.step(proc.initialState(), { x: 0.5 });
  assert.throws(() => proc.decodeState({ ...proc.initialState(), lower: 0, upper: 1 }), /invalid confidence interval/);
  const initial = proc.initialState();
  initial.log_up[1] = 2;
  assert.throws(() => proc.decodeState(initial), /invalid confidence interval/);
  for (const [lower, upper] of [[0.8, 0.7], [-0.1, 0.3], [0.1, 1.1], [null, 1], [0, null], [null, null]]) {
    assert.throws(() => proc.decodeState({ ...state, lower, upper }), /invalid confidence interval/);
  }
});
