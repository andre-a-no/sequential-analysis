# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Numerical cross-check of arXiv:2610.15824v1, Section 12 (normal example).

Requires NumPy and SciPy. Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1
for efficiency on small matrices. This is an independent computation, not a
rerun of the authors' simulator. Gaussian quadrature provides approximate values,
not rigorous error certificates.

The sufficient statistic is S_n = sum_{i=1}^n (X_i-1/4) with unit variance.
For 2-SPRT, continue at |S_n| < 4a-n/8. If both lines are crossed at once,
decide by the sign of S_n, choosing hypothesis 1 for S_n > 0. For the SPRT
the region is |S_n| < 2 log(19). At every step we propagate the subdensity of
the paths not yet stopped and calculate crossing probabilities by normal tails.

For the symmetric finite-horizon design, under theta=1/4 the Bellman cost at
stage n is min(g_n(s),1 + E[V_{n+1}(s+Z)]) with Z standard normal and
g_n(s)=lam*exp(-n/32-|s|/4); the terminal value V_H equals g_H. We solve
for the symmetric continuation boundaries. Outside the continuation interval
integrate g_{n+1} against normal tails analytically. Inside the interval
integrate V_{n+1} by Gauss-Legendre quadrature. Match the multiplier by forward
evaluation of the error probability. No claim is made for nonsymmetric models.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr, roots_legendre


@lru_cache(None)
def rn(M):
    return roots_legendre(M)


def evaluate_lr(a=None, theta=0.25, M=96):
    x, w = rn(M)
    s = np.array([0.0])
    p = np.array([1.0])
    mu = theta - 0.25
    e = v = reject = accept = ties = tiepos = tieneg = 0.0
    for n in range(1, 3000):
        N = p.sum()
        if N < 5e-16:
            break
        e += N
        v += N * (2 * n - 1)
        b = 2 * np.log(19.0) if a is None else 4 * a - n / 8
        m = s + mu
        reject += ndtr(m - max(b, 0)) @ p
        accept += ndtr(-m - max(b, 0)) @ p
        if b <= 0:
            tiepos = (ndtr(m) - ndtr(m + b)) @ p
            tieneg = (ndtr(-m) - ndtr(-m + b)) @ p
            ties = tiepos + tieneg
            break
        s = x * b
        k = np.exp(-0.5 * (s[:, None] - m) ** 2) / np.sqrt(2 * np.pi)
        p = w * b * (k @ p)
    return dict(
        E=e,
        SE=np.sqrt((v - e * e) / 20000),
        P_reject_H0=reject,
        P_accept_H0=accept,
        check=reject + accept - 1,
        ties=ties,
        tiepos=tiepos,
        tieneg=tieneg,
        n=n,
    )


c0 = 1 / np.sqrt(2 * np.pi)


def design(lam, H=120, M=96):
    x, w = rn(M)
    bds = np.zeros(H + 1)
    b = 0.0
    s = np.zeros(0)
    weighted = np.zeros(0)
    for n in range(H - 1, 0, -1):
        m = lam * np.exp(-n / 32)
        if m <= 1:
            continue

        def cont(t):
            t = np.atleast_1d(t)
            c = m * (np.exp(-0.25 * t) * ndtr(t - 0.25 - b) + np.exp(0.25 * t) * ndtr(-t - 0.25 - b))
            return 1 + c + c0 * (np.exp(-0.5 * (t[:, None] - s) ** 2) @ weighted)

        def diff(t):
            return m * np.exp(-0.25 * t) - cont(t)[0]

        if diff(0.0) <= 0:
            b = 0.0
            s = np.zeros(0)
            weighted = np.zeros(0)
            continue
        z = brentq(diff, 0.0, 4 * np.log(m))
        new_s = x * z
        new_weighted = cont(new_s) * w * z
        b = z
        s = new_s
        weighted = new_weighted
        bds[n] = z
    cost = 1 + 2 * lam * ndtr(-0.25 - b) + c0 * (np.exp(-0.5 * s**2) @ weighted)
    return bds, cost


def evaluate(bds, theta=0.25, M=96):
    x, w = rn(M)
    s = np.array([0.0])
    p = np.array([1.0])
    mu = theta - 0.25
    e = reject = accept = 0.0
    for n in range(1, len(bds)):
        N = p.sum()
        e += N
        b = bds[n]
        m = s + mu
        reject += ndtr(m - b) @ p
        accept += ndtr(-m - b) @ p
        if b <= 0:
            break
        s = x * b
        k = np.exp(-0.5 * (s[:, None] - m) ** 2) / np.sqrt(2 * np.pi)
        p = w * b * (k @ p)
    return dict(E=e, P_reject_H0=reject, P_accept_H0=accept, check=reject + accept - 1, n=n)


def match(target=0.05, H=120, M=96):
    a = brentq(lambda lam: evaluate(design(lam, H, M)[0], 0.0, M)["P_reject_H0"] - target, 60, 350, xtol=1.0e-10)
    bds, L = design(a, H, M)
    stats0 = evaluate(bds, 0.0, M)
    stats = evaluate(bds, 0.25, M)
    print(
        "nodes",
        M,
        "horizon",
        H,
        "target",
        target,
        "λ",
        a,
        "b1",
        bds[1],
        "L",
        L,
        "E",
        stats["E"],
        "E_0",
        stats0["E"],
        "Δ",
        L - stats["E"] - 2 * a * stats0["P_reject_H0"],
        "stop",
        stats["n"],
    )
    return bds


if __name__ == "__main__":
    for M in [80, 128]:
        print("Number of nodes:", M, flush=True)
        for a in [None, np.log(20), 2.456, 2.16]:
            for t in [0, 0.25]:
                print(
                    "a (None = Wald):",
                    a,
                    "theta:",
                    t,
                    " ".join(f"{k}={v:.10g}" for k, v in evaluate_lr(a, t, M).items()),
                )
        for alpha in [evaluate_lr(None, 0, M)["P_reject_H0"], 0.05]:
            a = brentq(lambda a: evaluate_lr(a, 0, M)["P_reject_H0"] - alpha, 2.0, 2.6, xtol=1.0e-10)
            print(
                "2-SPRT matched alpha",
                alpha,
                "a",
                a,
                "E_mid",
                evaluate_lr(a, 0.25, M)["E"],
                "E_0",
                evaluate_lr(a, 0, M)["E"],
            )
        match(0.05, M=M)
