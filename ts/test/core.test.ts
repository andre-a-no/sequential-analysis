// SPDX-License-Identifier: AGPL-3.0-only
// Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
// Commercial licenses for use outside the AGPL: see COMMERCIAL.md
// The executor's core against values computed by the Python library.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import {
  AsOfJoin,
  ContractViolation,
  Delivery,
  IncompatibleCheckpoint,
  InputContract,
  KeyJoin,
  ObservationLog,
  OrderingError,
  Run,
  SplitMix64,
  TimeAlign,
  canonicalJson,
  checkpointId,
  fromIdentity,
  procedures,
  restoreFromCheckpoint,
  topologyFromSpec,
} from "../src/index.js";

const mixture = (tau = 0.5) =>
  fromIdentity({ name: "normal_mixture_sprt", version: "1", config: { sigma: 1, tau, theta0: 0, alpha: 0.05, stop_on_reject: false, input: "x" } });
const make = () => mixture();

const root = new URL("../../../", import.meta.url);
const numbers = JSON.parse(readFileSync(new URL("conformance/numbers.json", root), "utf8")) as { bits: string; json: string }[];

test("canonical JSON: number formatting of 500 binary64 values, keys, escapes", () => {
  const view = new DataView(new ArrayBuffer(8));
  for (const { bits, json } of numbers) {
    view.setBigUint64(0, BigInt("0x" + bits));
    assert.equal(canonicalJson(view.getFloat64(0)), json, bits);
  }
  // the Python library's output for the same value
  assert.equal(
    canonicalJson({ b: [1.0, 2.5, 1e21, 1e-7, -0], a: "é \"", "\u{1F600}": null, z: true }),
    '{"a":"é \\"","b":[1,2.5,1e+21,1e-7,0],"z":true,"\u{1F600}":null}',
  );
  assert.throws(() => canonicalJson({ x: NaN }), RangeError);
  assert.throws(() => canonicalJson("\uD800"), RangeError);
});

test("SplitMix64 reproduces the Python generator", () => {
  const r = SplitMix64.forRole(12345, "statistical");
  assert.equal(r.hex(), "729cf85899dccae9");
  assert.deepEqual([r.nextU64(), r.nextU64(), r.nextU64()], [6339891518893877478n, 3130633060930783416n, 9839606651724196377n]);
  assert.deepEqual([r.random(), r.random(), r.random()], [0.8365473952036482, 0.30554751342492814, 0.00017197501380572522]);
  assert.ok(Math.abs(r.normal() - -2.002692249038914) <= 4e-16 * 2.0027);
  assert.equal(r.hex(), "6458c6249430ab91");
});

test("delivery policies", () => {
  const d = new Delivery("sequence");
  assert.deepEqual(d.push({ input: "x", value: 1, seq: 1 }), []);
  assert.deepEqual(d.push({ input: "x", value: 0, seq: 0 }).map((o) => o.seq), [0, 1]);
  assert.deepEqual(d.push({ input: "x", value: 0, seq: 0 }), []);
  assert.equal(d.duplicates, 1);
  assert.throws(() => new Delivery("strict").push({ input: "x", value: 0, seq: 3 }), OrderingError);
  const a = new Delivery();
  a.push({ input: "x", value: 0, seq: 0 });
  a.skipRange("x", 3, 10);
  a.push({ input: "x", value: 0, seq: 2 });
  a.push({ input: "x", value: 0, seq: 1 });
  assert.deepEqual(a.state(), { next: { x: 10 }, ahead: {}, duplicates: 0 });
});

test("the last numbered observation has an exact successor, even across a checkpoint", () => {
  const end = 2 ** 53, procedure = new procedures.SPRT(new procedures.Gaussian(), 0, 1);
  for (const policy of ["arrival", "sequence", "strict"] as const) {
    const last = { input: "x", value: 2.5, source: "A", seq: end - 1, key: end };
    const run = new Run(procedure, { delivery: new Delivery(policy, true, end - 1) });
    run.offer(last);
    const cp = JSON.parse(JSON.stringify(run.checkpoint()));
    assert.deepEqual(cp.delivery.state.next, { A: end });
    const resumed = restoreFromCheckpoint(cp);
    resumed.start();
    resumed.offer(last);
    resumed.offer({ input: "x", value: -5, source: "B", seq: end - 1 });
    assert.equal(resumed.delivery.duplicates, 1);
    assert.deepEqual([resumed.t, resumed.state.llr, resumed.state.decision], [2, -3.5, "accept_h0"]);
    cp.delivery.state.ahead = { A: [end] };
    assert.throws(() => restoreFromCheckpoint(cp), IncompatibleCheckpoint);

    const log = new ObservationLog(), rejected = new Run(procedure, { delivery: new Delivery(policy, true, end), log });
    const invalid = { ...last, seq: end };
    rejected.offerBatch([invalid, invalid, { ...invalid, source: "B", value: -5 }]);
    assert.deepEqual([rejected.t, rejected.counters.invalid_skipped, rejected.delivery.pending()], [0, 3, 0]);
    assert.deepEqual(rejected.delivery.state(), { next: {}, ahead: {}, duplicates: 0 });
    assert.deepEqual([...log], []);
    rejected.checkpoint();
    const d = new Delivery(policy, true, end - 2);
    assert.throws(() => d.push(invalid), RangeError);
    assert.equal(d.pending(), 0);
  }
  const d = new Delivery("arrival", true, end - 2);
  assert.throws(() => d.skip({ input: "x", value: 0, seq: end }), RangeError);
  assert.throws(() => d.skipRange("x", end - 1, end + 2), RangeError);
  d.skipRange("x", end - 1, end);
  d.skip({ input: "x", value: 0, seq: end - 2 });
  assert.deepEqual(d.positions(), { x: end });
  assert.equal(new Delivery("arrival", true, -end).push({ input: "x", value: 0, seq: -end }).length, 1);
});

test("reusing an observation cannot change pending delivery, the log or a partial join", () => {
  const topology = new KeyJoin(["x", "y"]);
  const log = new ObservationLog();
  const run = new Run(make(), { delivery: new Delivery("sequence"), topology, log });
  const obs = { input: "x", value: { v: [5] }, key: 1, seq: 1 };
  run.offer(obs);
  obs.key = obs.seq = 0;
  obs.value.v[0] = 0;
  run.offer(obs);
  obs.value.v[0] = -5;
  assert.deepEqual([...log].map((o) => [o.seq, o.value]), [[0, { v: [0] }], [1, { v: [5] }]]);
  assert.deepEqual(topology.state(), [[0, { x: { v: [0] } }], [1, { x: { v: [5] } }]]);
});

test("buffering preserves invalid numbers for validation at delivery", () => {
  const run = new Run(make(), { topology: new KeyJoin(["x", "y"]), onInvalid: "raise" });
  assert.throws(() => run.offer({ input: "x", value: { v: [NaN] }, key: 0 }), ContractViolation);
});

test("large binary64 observations reach a Gaussian SPRT through offer, step and log replay", () => {
  const makeTest = () => new procedures.SPRT(new procedures.Gaussian(), 0, 1);
  for (const value of [2 ** 53, 2 ** 53 + 2, 1e17, -1e17, 1e21]) {
    const log = new ObservationLog(), live = new Run(makeTest(), { log });
    const values = [0.5, value, value > 0 ? -5 : 5];
    live.offerBatch(values.map((v, seq) => ({ input: "x", value: v, seq })));
    assert.equal(live.t, 2);
    assert.equal(live.counters.invalid_skipped, 0);
    assert.equal(live.counters.after_terminal, 1);
    assert.equal(live.state.decision, value > 0 ? "reject_h0" : "accept_h0");
    assert.deepEqual([...log].map((o) => o.value), values);
    const direct = new Run(makeTest()), replay = new Run(makeTest());
    for (const x of values) direct.step({ x });
    replay.offerBatch(log);
    for (const run of [direct, replay]) {
      assert.deepEqual(run.state, live.state);
      assert.equal(run.historyDigest, live.historyDigest);
    }
  }
});

test("the integer limit applies to counts and identifiers, including in checkpoints", () => {
  const integer = new InputContract("x", "integer"), binary = new InputContract("x", "binary");
  for (const sign of [-1, 1]) {
    integer.validate(sign * 2 ** 53);
    for (const value of [sign * (2 ** 53 + 2), sign * 1e17, sign * 0.5, sign * Infinity, NaN]) {
      assert.throws(() => integer.validate(value), ContractViolation);
      assert.throws(() => binary.validate(value), ContractViolation);
    }
  }
  new InputContract("x", "real", [2]).validate([1e17, -1e17]);
  assert.throws(() => new InputContract("x", "real", [], 0, 1).validate(1e17), ContractViolation);
  const value = { v: [1e17, -1e17] }, key = 2 ** 53;
  const log = new ObservationLog(), run = new Run(make(), { topology: new KeyJoin(["x", "y"]), log });
  run.offer({ input: "x", value, seq: 0, key });
  run.offer({ input: "x", value, seq: 1e17, key: 1 });
  run.offer({ input: "x", value, seq: 1, key: 1e17 });
  assert.equal(run.counters.invalid_skipped, 2);
  assert.equal([...log].length, 2); // invalid seq was never delivered
  assert.deepEqual([...log][0].value, value);
  const cp = JSON.parse(JSON.stringify(run.checkpoint()));
  assert.deepEqual(restoreFromCheckpoint(cp, { log }).topology.state(), [[key, { x: value }]]);
  for (const change of [
    { t: 1e17 }, { counters: { invalid_skipped: 1e17 } }, { log: { ...cp.log, count: 1e17 } },
    { state: { ...cp.state, n: 1e17 } }, { topology: { ...cp.topology, state: [[1e17, { x: value }]] } },
    { delivery: { ...cp.delivery, state: { ...cp.delivery.state, next: { x: 1e17 } } } },
  ]) assert.throws(() => restoreFromCheckpoint({ ...cp, ...change }, { log: null }), IncompatibleCheckpoint);
});

test("delivery snapshots adapter getters and preserves absent fields", () => {
  class Adapter {
    buffer = [5];
    get input() { return "x"; }
    get source() { return "sensor"; }
    get seq() { return 1; }
    get key() { return "a"; }
    get time() { return 0; }
    get value() { return this.buffer; }
  }
  const d = new Delivery("sequence");
  const obs = new Adapter();
  assert.deepEqual(d.push(obs), []);
  obs.buffer[0] = -5;
  const first = { input: "x", source: "sensor", seq: 0, value: 0 };
  assert.deepEqual(d.push(first), [first, { input: "x", source: "sensor", seq: 1, key: "a", time: 0, value: [5] }]);
  assert.deepEqual(new Delivery().push({ input: "x", value: 0 }), [{ input: "x", value: 0 }]);
});

test("sparse arrays are invalid and leave a replayable log marker", () => {
  const v = [1, 2, 3];
  delete v[1];
  const obs = { input: "x", value: { v }, key: 0 };
  const log = new ObservationLog();
  const run = new Run(make(), { topology: new KeyJoin(["x", "y"]), onInvalid: "raise", log });
  assert.throws(() => run.offer(obs), ContractViolation);
  log.append(obs); // also exercise the log directly, without a delivery snapshot
  const records = [...log];
  assert.equal(records.length, 2);
  for (const record of records) assert.ok(Object.hasOwn(record.value as object, "$unrecordable"));
});

test("topologies", () => {
  const k = new KeyJoin(["arm", "y"]);
  assert.deepEqual(k.push({ input: "y", value: 1, key: "u1" }), []);
  assert.deepEqual(k.state(), [["u1", { y: 1 }]]);
  assert.deepEqual(k.push({ input: "arm", value: 0, key: "u1" }), [{ arm: 0, y: 1 }]);
  const t = new TimeAlign(["a", "b"], 0.5);
  t.push({ input: "a", value: 1, time: 0 });
  assert.deepEqual(t.push({ input: "b", value: 2, time: 0.3 }), [{ a: 1, b: 2 }]);
  t.push({ input: "a", value: 1, time: 1 });
  t.push({ input: "b", value: 2, time: 3 });
  assert.equal(t.unmatched, 1);
});

test("as-of join: what the events said up to each bar, as Python's AsOfJoin", () => {
  // the decayed sums come from portableExp2, bit for bit those of Python
  const close = (got: unknown[], want: Record<string, number>) => assert.deepEqual(got, [want]);
  const j = new AsOfJoin("bar", "news", 2.0);
  assert.deepEqual(j.push({ input: "news", value: 1.0, time: 0.5 }), []);
  close(j.push({ input: "bar", value: 10.0, time: 1.0 }),
    { bar: 10, news_count: 1, news_sum: 1, news_decayed: 0.8408964152537145, news_decayed_count: 0.8408964152537145 });
  j.push({ input: "news", value: 2.0, time: 0.75 }); // late: arrives after the bar at 1.0
  j.push({ input: "news", value: 4.0, time: 3.5 }); // waits for a bar at 3.5 or later
  const restored = topologyFromSpec(j.spec());
  restored.restore(JSON.parse(JSON.stringify(j.state())));
  assert.deepEqual(restored.state(), j.state());
  for (const t of [j, restored]) {
    close(t.push({ input: "bar", value: { p: 11.0 }, time: 3.0 }),
      { p: 11, news_count: 1, news_sum: 2, news_decayed: 1.3374522508315285, news_decayed_count: 0.8789502292291929 });
    close(t.push({ input: "bar", value: 12.0, time: 5.0 }),
      { bar: 12, news_count: 1, news_sum: 4, news_decayed: 3.0471403554212064, news_decayed_count: 1.034078672115957 });
    assert.equal((t as AsOfJoin).late, 1);
  }
  assert.deepEqual(new AsOfJoin("bar", "news", null, "ev").push({ input: "bar", value: 1, time: 0 }), [{ bar: 1, ev_count: 0, ev_sum: 0 }]);
  assert.deepEqual(j.spec(), { type: "as_of_join", bars: "bar", events: "news", half_life: 2, prefix: "news" });
  assert.throws(() => j.push({ input: "news", value: 1, time: 1 }), OrderingError);
  assert.throws(() => j.push({ input: "bar", value: 1 }), ContractViolation);
  assert.throws(() => j.push({ input: "bar", value: { news_count: 1 }, time: 9 }), ContractViolation);
  assert.throws(() => new AsOfJoin("a", "a"));
});

test("a run checkpoints, refuses a mismatched restore, and continues exactly", () => {
  const obs = Array.from({ length: 60 }, (_, i) => ({ input: "x", value: Math.sin(i) + 0.3, seq: i }));
  const full = new Run(make(), { runId: "r", clock: () => 0 });
  full.offerBatch(obs);
  const first = new Run(make(), { runId: "r", clock: () => 0 });
  first.offerBatch(obs.slice(0, 25));
  const cp = JSON.parse(JSON.stringify(first.checkpoint()));
  const second = restoreFromCheckpoint(cp, { clock: () => 0 });
  second.start();
  second.offerBatch(obs.slice(20)); // a source that rewinds too far: duplicates are dropped
  assert.equal(second.historyDigest, full.historyDigest);
  assert.deepEqual(second.state, full.state);
  assert.equal(second.delivery.duplicates, 5);
  assert.throws(() => Run.restore(mixture(0.6), cp), IncompatibleCheckpoint);
  const edited = { ...cp, t: 3 };
  assert.notEqual(checkpointId(edited), checkpointId(cp));
  assert.throws(() => restoreFromCheckpoint({ ...cp, format: "x" }), IncompatibleCheckpoint);
});

test("observation log: hash chain, verification and cut-back on restore", () => {
  const dir = mkdtempSync(join(tmpdir(), "sa-"));
  const path = join(dir, "log.jsonl");
  const run = new Run(make(), { runId: "r", log: new ObservationLog(path), clock: () => 0 });
  for (let i = 0; i < 10; i++) run.offer({ input: "x", value: i / 7, seq: i });
  const cp = run.checkpoint();
  for (let i = 10; i < 15; i++) run.offer({ input: "x", value: i / 7, seq: i });
  run.close();
  const restored = restoreFromCheckpoint(cp, { clock: () => 0 });
  assert.equal(restored.log!.state() && (restored.log!.state() as { count: number }).count, 10);
  const events = restored.provenance.events as { event: string; log_discarded?: number }[];
  assert.equal(events.at(-1)!.log_discarded, 5);
  writeFileSync(path, readFileSync(path, "utf8").replace('"value": 0', '"value": 9'));
  assert.throws(() => restoreFromCheckpoint(cp), IncompatibleCheckpoint);
});
