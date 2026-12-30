// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
// Commercial licenses for use outside the AGPL: see COMMERCIAL.md
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { IncompatibleCheckpoint, procedures, restoreFromCheckpoint, Run } from "../src/index.js";

test("the executor accepts only compatible checkpoints written by Python 0.4.0", () => {
  const saved = JSON.parse(readFileSync(new URL("../../../tests/checkpoints-040.json", import.meta.url), "utf8"));
  for (const cp of [saved.betting_confidence_sequence, saved.bounded_ab_test]) {
    assert.equal(cp.procedure.version, "1");
    assert.throws(() => restoreFromCheckpoint(cp), (err: unknown) =>
      err instanceof IncompatibleCheckpoint && /version 1/.test(err.message));
  }
  const continued = restoreFromCheckpoint(saved.local_level_kalman);
  const control = new Run(new procedures.LocalLevelKalman(0.01, 1));
  assert.equal(continued.t, 348);
  for (let i = 0; i < continued.t; i++) control.step({ y: i % 3 });
  continued.start();
  for (let i = 348; i < 352; i++) {
    assert.deepEqual(continued.step({ y: i % 3 })!.output, control.step({ y: i % 3 })!.output);
  }
  assert.deepEqual(continued.state, control.state);
  assert.equal(continued.historyDigest, control.historyDigest);
});
