# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""The portability workflow exchanges JSON checkpoints between installed executors.

Run baseline under PyPI 0.4.0, prepare under the candidate, then transfer
on each target with the npm archive installed under consumer/. Return the
seven returned.json files in replies/return-3.X/ for verify on the sender.
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

from sequential_analysis import IncompatibleCheckpoint, Observation, Run, __version__
from sequential_analysis.procedures import (
    BettingConfidenceSequence,
    BoundedABTest,
    GroupSequentialTest,
    GroupSequentialTwoMeans,
)

BUNDLE = Path("bundle")
PACKAGE = Path("consumer/node_modules/sequential-analysis")
# Two binary64 boundaries two ulps apart. The statistic lies strictly between them.
BOUNDARY = {"lower": 2.963131595794305, "higher": 2.963131595794306}
VALUES = [1.4815657978971528] * 4 + [-4.0] * 2


def write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def group(limit: float) -> GroupSequentialTest:
    return GroupSequentialTest(1.0, [2, 4, 6], [4.33, limit, 2.36], futility=[0.08, 0.86, 1.47])


def intervals():
    yield BettingConfidenceSequence(-5, 3, grid=32, backend="python"), {"x": 1.0}
    yield BoundedABTest(grid=32, backend="python", stop_on_reject=False), {"arm": 0, "y": 0.25}


def baseline() -> None:
    assert __version__ == "0.4.0"
    BUNDLE.mkdir(exist_ok=True)
    records = {}
    for key, limit in BOUNDARY.items():
        run = Run(group(limit))
        for value in VALUES[:2]:
            run.offer(Observation("x", value))
        records[key] = run.checkpoint()
    for proc, row in intervals():
        run = Run(proc)
        run.step(row)
        records[proc.name] = run.checkpoint()
    write(BUNDLE / "baseline.json", records)


def prepare() -> None:
    from sequential_analysis.plans import freeze_group_plan, load_group_plan

    plans = {key: freeze_group_plan(group(limit)) for key, limit in BOUNDARY.items()}
    # Also transport evaluated t cutoffs. Only the sender converts Z limits to t.
    proc = GroupSequentialTwoMeans(analyses=[40, 80, 120], sigma=None, bounds=[4.33, BOUNDARY["higher"], 2.36])
    plans["student"] = freeze_group_plan(proc)
    run = Run(load_group_plan(plans["student"]))
    advance_student(run, 40)
    write(BUNDLE / "student.json", run.checkpoint())
    write(BUNDLE / "plans.json", plans)


def advance_student(run: Run, end: int) -> None:
    while run.t < end and not run.terminal:
        arm = run.t % 2
        y = (1.0 if (run.t // 2) % 2 else -1.0) + arm * (0.6926725646420054 if run.t < 80 else -2.0)
        run.step({"arm": arm, "y": y})


def node_step(run: Run) -> dict:
    with tempfile.TemporaryDirectory() as work:
        cp = Path(work) / "cp.json"
        obs = Path(work) / "obs.jsonl"
        write(cp, run.checkpoint())
        obs.write_text(json.dumps(Observation("x", VALUES[3]).to_json()) + "\n", encoding="utf-8")
        command = ["node", str(PACKAGE / "dist/src/cli.js"), "continue", str(cp), str(obs)]
        subprocess.run(command, check=True, timeout=30)
        return read(cp)


def compare(actual: Run, reference: Run) -> None:
    assert actual.t == reference.t and actual.terminal == reference.terminal
    assert actual.history_digest == reference.history_digest and actual.state == reference.state


def check(records: dict) -> None:
    from sequential_analysis.plans import load_group_plan

    plans = read(BUNDLE / "plans.json")
    assert set(records) == set(plans) == {"lower", "higher", "student"}
    for key, plan in plans.items():
        proc = load_group_plan(plan)
        run = Run.restore(proc, records[key], log=None)
        reference = Run(proc)
        if key == "student":
            advance_student(reference, 80)
            compare(run, reference)
            if not run.terminal:
                run.start()
                advance_student(run, 120)
                advance_student(reference, 120)
        else:
            for value in VALUES[:4]:
                reference.offer(Observation("x", value))
            compare(run, reference)
            if key == "higher":
                run.start()
                for value in VALUES[4:]:
                    run.offer(Observation("x", value))
                    reference.offer(Observation("x", value))
            assert (run.t, run.state.decision) == ((4, "reject_h0") if key == "lower" else (6, "accept_h0"))
        compare(run, reference)
        assert run.terminal
        print(key, run.t, run.state.decision, run.history_digest)


def transfer() -> None:
    from sequential_analysis.plans import load_group_plan

    assert read(PACKAGE / "package.json")["version"] == __version__
    old = read(BUNDLE / "baseline.json")
    for proc, _ in intervals():
        cp = old[proc.name]
        assert cp["procedure"]["version"] == "1" and proc.version == "2"
        try:
            Run.restore(proc, cp, log=None)
        except IncompatibleCheckpoint as exc:
            assert "procedure mismatch" in str(exc)
        else:
            raise AssertionError(f"{proc.name}: version 1 should be rejected")
    records = {}
    plans = read(BUNDLE / "plans.json")
    for key in BOUNDARY:
        run = Run.restore(load_group_plan(plans[key]), old[key], log=None)
        run.start()
        run.offer(Observation("x", VALUES[2]))
        records[key] = node_step(run)
    run = Run.restore(load_group_plan(plans["student"]), read(BUNDLE / "student.json"), log=None)
    run.start()
    advance_student(run, 80)
    records["student"] = run.checkpoint()
    check(records)
    write(Path("returned.json"), records)


def verify() -> None:
    for minor in range(8, 15):
        reply = Path(f"replies/return-3.{minor}/returned.json")
        print(reply)
        check(read(reply))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    commands = {"baseline": baseline, "prepare": prepare, "transfer": transfer, "verify": verify}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=commands)
    print(platform.system(), platform.machine(), sys.version, "sequential-analysis", __version__)
    commands[parser.parse_args().command]()
