# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Enumerate all interleavings of two channels under a completion-order key join."""

from __future__ import annotations

from itertools import combinations

from sequential_analysis import KeyJoin, Observation, Run, difference
from sequential_analysis.procedures import SPRT, Gaussian


def compare(order, a2):
    a = [Observation("a", 5.0, seq=0, key=1), Observation("a", a2, seq=1, key=2)]
    b = [Observation("b", 0.0, seq=0, key=2), Observation("b", 0.0, seq=1, key=1)]
    test = Run(SPRT(Gaussian(1.0), 0.0, 1.0), topology=KeyJoin(("a", "b")).map(difference("a", "b", out="x")))
    recorder = KeyJoin(("a", "b")).map(difference("a", "b", out="x"))
    word = []
    for ch in order:
        msg = (a if ch == "A" else b).pop(0)
        word.extend(r["x"] for r in recorder.push(msg))
        test.offer(msg)
    assert test.t == 1 and test.terminal
    return word, test.state.llr, test.state.decision


if __name__ == "__main__":
    for a2 in (-5.0, 5.0):
        print("A(key 2) =", a2)
        for ii in combinations(range(4), 2):
            order = "".join("A" if i in ii else "B" for i in range(4))
            print(order, *compare(order, a2))
