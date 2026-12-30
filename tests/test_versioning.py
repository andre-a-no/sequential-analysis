# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Exercise checkpoints written by 0.4.0, including an unchanged procedure.

Regenerate the fixture in an empty directory on CPython 3.12.16 with
PYTHONPATH=/path/to/sequential_analysis-0.4.0-py3-none-any.whl
python -BS /path/to/tests/test_versioning.py --emit-040 > checkpoints-040.json
The PyPI wheel SHA-256 is 4886a8913b79507f2ed3284598e2162ee9c472a3e79c3c9c65bcd1379a3562c3.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

from sequential_analysis import IncompatibleCheckpoint, Run, __version__
from sequential_analysis.procedures import BettingConfidenceSequence, BoundedABTest, LocalLevelKalman

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "checkpoints-040.json"


def cases():
    yield LocalLevelKalman(q=0.01, r=1.0), lambda i: {"y": float(i % 3)}
    yield BettingConfidenceSequence(-5.0, 3.0, grid=32, backend="python", input="y"), lambda i: {"y": 1.0}
    yield BoundedABTest(allocation=0.5, grid=32, backend="python", stop_on_reject=False), (
        lambda i: {"arm": i % 2, "y": 0.75 if i % 2 else 0.25}
    )


def prefix(proc, row):
    run = Run(proc, run_id=proc.name, seed=13, clock=lambda: 0.0)
    for i in range(348):
        run.step(row(i))
    return run


class Versioning(unittest.TestCase):
    def test_published_checkpoints(self):
        old = json.loads(FIXTURE.read_text(encoding="utf-8"))
        for proc, row in cases():
            with self.subTest(procedure=proc.name):
                saved = old[proc.name]
                self.assertEqual(saved["provenance"]["sequential_analysis"], "0.4.0")
                self.assertEqual(saved["format"], "sequential-analysis.checkpoint/2")
                self.assertEqual(saved["t"], 348)
                current = prefix(proc, row)
                self.assertEqual(current.history_digest, saved["history_digest"])
                self.assertEqual(current.checkpoint()["format"], saved["format"])
                self.assertEqual(current.provenance["sequential_analysis"], __version__)
                if isinstance(proc, LocalLevelKalman):
                    restored = Run.restore(proc, saved)
                    self.assertEqual(restored.provenance["sequential_analysis"], "0.4.0")
                    restored.start()
                    for i in range(348, 352):
                        self.assertEqual(restored.step(row(i)).output, current.step(row(i)).output)
                    self.assertEqual(restored.state, current.state)
                    self.assertEqual(restored.history_digest, current.history_digest)
                else:
                    self.assertEqual(saved["procedure"]["version"], "1")
                    self.assertEqual(proc.version, "2")
                    self.assertEqual(saved["procedure"]["config"], current.checkpoint()["procedure"]["config"])
                    with self.assertRaisesRegex(IncompatibleCheckpoint, "procedure mismatch"):
                        Run.restore(proc, saved)
                    target = 0.5 if isinstance(proc, BoundedABTest) else 1.0
                    for i in range(348, 352):
                        out = current.step(row(i)).output
                        self.assertLessEqual(out.lower, target)
                        self.assertLessEqual(target, out.upper)

    @unittest.skipUnless((ROOT / "pyproject.toml").exists(), "source distribution or checkout required")
    def test_package_metadata(self):
        citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn(f"version: {__version__}\n", citation)
        date = re.search(r'^date-released: "(\d{4}-\d{2}-\d{2})"$', citation, re.MULTILINE)
        self.assertIsNotNone(date)
        log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {__version__} — {date[1]}\n", log)

    @unittest.skipUnless((ROOT / "ts").is_dir() and (ROOT / "pyproject.toml").exists(), "checkout required")
    def test_executor_metadata(self):
        package = json.loads((ROOT / "ts/package.json").read_text(encoding="utf-8"))
        lock = json.loads((ROOT / "ts/package-lock.json").read_text(encoding="utf-8"))
        for data in (package, lock, lock["packages"][""]):
            self.assertEqual(data["version"], __version__)
        executor = (ROOT / "ts/src/version.ts").read_text(encoding="utf-8")
        self.assertIn(f'export const VERSION = "{__version__}";', executor)


if __name__ == "__main__":
    if sys.argv[1:] == ["--emit-040"]:
        if __version__ != "0.4.0":
            sys.exit("Generate from the published 0.4.0 wheel.")
        print(json.dumps({proc.name: prefix(proc, row).checkpoint() for proc, row in cases()}, indent=2))
    else:
        unittest.main()
