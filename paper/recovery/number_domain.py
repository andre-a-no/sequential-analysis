# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Check the real-valued observation domain across Python and TypeScript."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from sequential_analysis import Observation, Run
from sequential_analysis.procedures import SPRT, Gaussian

CLI = Path(__file__).resolve().parents[2] / "ts/dist/src/cli.js"


def procedure():
    return SPRT(Gaussian(1.0), 0.0, 1.0)


def check(value):
    rows = [Observation("x", x, seq=i) for i, x in enumerate((0.5, value, -5.0))]
    py = Run(procedure(), run_id="number")
    py.offer_batch(rows)
    a = Run(procedure(), run_id="number")
    a.offer(rows[0])
    with TemporaryDirectory() as d:
        path = Path(d)
        cp, data, cp2 = path / "a.json", path / "rows.jsonl", path / "b.json"
        cp.write_text(json.dumps(a.checkpoint()))
        data.write_text(json.dumps(rows[1].to_json()) + "\n")
        subprocess.run(
            ["node", str(CLI), "continue", str(cp), str(data), "--checkpoint", str(cp2)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        q = Run.restore(procedure(), json.loads(cp2.read_text()))
        ts_t = q.t
        skips = q.counters["invalid_skipped"]
        q.start()
        q.offer(rows[2])
    print(
        "value",
        value,
        "Python",
        py.t,
        py.state.decision,
        "TS step after 2 inputs",
        ts_t,
        "invalid_skipped",
        skips,
        "hybrid",
        q.t,
        q.state.decision,
        "digest match",
        q.history_digest == py.history_digest,
    )
    assert py.t == q.t == 2 and py.state.decision == "reject_h0"
    assert ts_t == 2 and skips == 0 and q.state.decision == py.state.decision
    assert q.history_digest == py.history_digest


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O.")
    for value in [5.0, float(2**53), float(2**53 + 2), 1e17]:
        check(value)
