// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
// Commercial licenses for use outside the AGPL: see COMMERCIAL.md
import assert from "node:assert/strict";
import { test } from "node:test";
import { fromIdentity, identity } from "../src/procedure.js";
import { GroupSequentialTest, GroupSequentialTwoMeans } from "../src/procedures/group_sequential.js";

const common = {
  sigma: null, analyses: [80, 120], bounds: [2.963131595794306, 2.359044287810816],
  two_sided: false, futility: [0.867177207063375, 1.4702253112575834], label: "",
};

test("a frozen plan carries the effective thresholds through the procedure identity", () => {
  for (const [name, version, fields] of [
    ["group_sequential_test", "4", { input: "x", theta0: 0.0 }],
    ["group_sequential_two_means", "1", { input: "y", alternative: "greater", arms: [1, 0], arm_input: "arm" }],
  ] as const) {
    const t_limits = { bounds: [3.058759224792105, 2.392296629325716], futility: [0.87, 1.48] };
    const source = { name, version, config: { ...common, ...fields, t_limits } };
    const p = fromIdentity(JSON.parse(JSON.stringify(source)));
    assert(p instanceof GroupSequentialTest || p instanceof GroupSequentialTwoMeans);
    assert.deepEqual(identity(p), source);
    assert.equal(p.boundAt(0), t_limits.bounds[0]);
    const bad = JSON.parse(JSON.stringify(source));
    bad.config.t_limits.futility[1] = 4;
    assert.throws(() => fromIdentity(bad), /inconsistent t limits/);
    bad.config.t_limits = { bounds: [1], futility: null };
    assert.throws(() => fromIdentity(bad), /inconsistent t limits/);
  }
});

test("the carried two-means t threshold decides an exact boundary crossing", () => {
  for (const [upper, tUpper, decision] of [
    [2.963131595794306, 3.058759224792106, null],
    [2.963131595794305, 3.058759224792105, "reject_h0"],
  ] as const) {
    const p = fromIdentity({
      name: "group_sequential_two_means", version: "1",
      config: {
        ...common, input: "y", alternative: "greater", arms: [1, 0], arm_input: "arm",
        bounds: [upper, 2.359044287810816],
        t_limits: { bounds: [tUpper, 2.392296629325716], futility: [0.8720732931480297, 1.4801405757513093] },
      },
    });
    let state = p.initialState();
    for (let i = 0; i < 80; i++) {
      const arm = i % 2, y = (i % 4 < 2 ? -1 : 1) + arm * 0.6926725646420054;
      const [next, output] = p.step(state, { arm, y }, null);
      state = next;
      if (i === 79) {
        assert.equal(output.z, 3.058759224792105);
        assert.equal(output.bound, tUpper);
        assert.equal(output.decision, decision);
      }
    }
  }
});
