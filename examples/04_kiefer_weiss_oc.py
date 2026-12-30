# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Operating characteristics of the SPRT and the 2-SPRT in the Gaussian example.

Test N(0, 1) against N(0.5, 1). Compare Wald's SPRT (nominal errors 0.05)
with two symmetric 2-SPRTs: one uses the conservative threshold log(20),
the other matches the SPRT's actual error probability by numerical integration.
Calibration uses no simulated data. Evaluation uses paired sample paths.

Usage: python examples/04_kiefer_weiss_oc.py [replications]

The default is 20000 replications per cell. Pass e.g. 500 for a quick look.
"""
from __future__ import annotations

import math
import sys

from sequential_analysis import SplitMix64
from sequential_analysis._compat import zip_strict
from sequential_analysis.procedures import REJECT_H0, SPRT, Gaussian, TwoSPRT

SEED = 20261003
THETA0, THETA1 = 0.0, 0.5
THETAS = (0.0, 0.25, 0.5)


def gauss_legendre(order):
    """Nodes and weights on [-1, 1] from Newton iteration on the Legendre polynomial."""
    for j in range(order):
        x = math.cos(math.pi * (j + 0.75) / (order + 0.5))
        for _ in range(12):
            previous, p = 0.0, 1.0
            for k in range(1, order + 1):
                previous, p = p, ((2 * k - 1) * x * p - (k - 1) * previous) / k
            derivative = order * (previous - x * p) / (1.0 - x * x)
            if abs(p / derivative) < 1e-15:
                break
            x -= p / derivative
        else:
            raise ArithmeticError("Legendre root did not converge")
        yield x, 2.0 / ((1.0 - x * x) * derivative**2)


def error_probability(a=None, order=48):
    """Numerical type I error for Wald's SPRT (a=None) or the symmetric 2-SPRT.

    Under H0, S_n = sum(X_i - 0.25) has N(-0.25, 1) increments. Propagate
    the surviving mass on |S_n| < b_n and accumulate upper exits. Once
    b_n <= 0 the larger excess rule rejects exactly when S_n > 0.
    Type II error agrees by symmetry. The residual mass cutoff controls
    truncation only, not quadrature error.
    """
    rule = list(gauss_legendre(order))
    live = [(0.0, 1.0)]
    error = 0.0
    for n in range(1, 3001):
        b = 2 * math.log(19) if a is None else 4 * a - n / 8
        shifted = [(s - 0.25, mass) for s, mass in live]
        error += sum(mass * 0.5 * math.erfc((max(b, 0.0) - mu) / math.sqrt(2)) for mu, mass in shifted)
        if b <= 0:
            return error
        live = []
        for x, weight in rule:
            s = b * x
            density = sum(mass * math.exp(-0.5 * (s - mu) ** 2) for mu, mass in shifted) / math.sqrt(2 * math.pi)
            live.append((s, b * weight * density))
        if sum(mass for _, mass in live) < 1e-14:
            return error
    raise ArithmeticError("Residual stopping-time mass above tolerance")


def matched_threshold(target):
    """Bisect a sign-changing bracket for the difference in integrated errors."""
    lo, hi = 2.0, 2.6
    if not error_probability(lo) >= target >= error_probability(hi):
        raise ValueError("Target outside calibration bracket")
    for _ in range(35):
        mid = (lo + hi) / 2
        if error_probability(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def evaluate(proc, theta, reps):
    """Restart each path at its own seed, independent of procedure and stopping time."""
    ns, rejects = [], 0
    for i in range(reps):
        rng = SplitMix64.for_role(SEED, f"simulation/theta={theta}/replicate={i}")
        state = proc.initial_state()
        while not proc.is_terminal(state):
            state, _ = proc.step(state, {"x": rng.normal(theta, 1.0)}, None)
        ns.append(state.n)
        rejects += state.decision == REJECT_H0
    return ns, rejects / reps


def mean_se(values):
    count = len(values)
    mean = sum(values) / count
    se = math.sqrt(sum((value - mean) ** 2 for value in values) / (count - 1) / count)
    return mean, se


def main(reps=20_000):
    if reps < 2:
        raise ValueError("At least two replications are needed for standard errors")
    family = Gaussian(1.0)
    sprt = SPRT(family, THETA0, THETA1, alpha=0.05, beta=0.05)
    bound = TwoSPRT(family, THETA0, THETA1, alpha0=0.05, alpha1=0.05)
    target = error_probability()
    a = matched_threshold(target)
    matched = TwoSPRT(family, THETA0, THETA1, thresholds=(a, a))
    print(f"replications per cell: {reps}, seed {SEED}")
    print(f"SPRT thresholds: {sprt.lower:.4f}, {sprt.upper:.4f}; integrated error {target:.10f}")
    for label, proc in (("bound", bound), ("matched", matched)):
        print(f"2-SPRT, {label}: a = {proc.a0:.10f}, theta* = {proc.theta_star}, n_max = {proc.max_sample_size()}")

    print(f"\n{'test':16s} {'theta':>6s} {'E[N]':>9s} {'s.e.':>8s} {'max N':>6s} {'P(reject H0)':>13s} {'s.e.':>8s}")
    sizes = {}
    for name, proc in (("SPRT", sprt), ("2-SPRT, bound", bound), ("2-SPRT, matched", matched)):
        for theta in THETAS:
            ns, reject = evaluate(proc, theta, reps)
            sizes[name, theta] = ns
            mean, se = mean_se(ns)
            reject_se = math.sqrt(reject * (1 - reject) / (reps - 1))
            print(f"{name:16s} {theta:6.2f} {mean:9.5f} {se:8.5f} {max(ns):6d} {reject:13.5f} {reject_se:8.5f}")

    print("\nPaired differences in N (matched 2-SPRT minus SPRT)")
    for theta in THETAS:
        pairs = zip_strict(sizes["2-SPRT, matched", theta], sizes["SPRT", theta])
        mean, se = mean_se([m - s for m, s in pairs])
        print(f"theta = {theta:.2f}: mean {mean:.5f}, s.e. {se:.5f}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20_000)
