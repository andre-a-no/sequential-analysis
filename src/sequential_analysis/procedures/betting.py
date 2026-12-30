# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Nonparametric anytime-valid tests by betting.

Testing by betting (Shafer 2021; Waudby-Smith and Ramdas 2024) needs no
model for the data.  For observations Y_i in [0, 1] and the null
hypothesis E[Y_i | past] = m, a gambler who starts with wealth 1 and
stakes a fraction lambda_i, chosen before Y_i is seen, ends with

    K_n = prod_{i<=n} (1 + lambda_i (Y_i - m)).

Under the null K_n is a non-negative martingale with mean one, whatever
the distribution of the Y_i, so by Ville's inequality
P(sup_n K_n >= 1/alpha) <= alpha.  Rejecting when the wealth reaches
1/alpha is a level-alpha test that may be monitored after every
observation and stopped at any time; 1 / max_k K_k is an always-valid
p-value.  The only assumption is boundedness (for the mean test) or
P(X > m) = P(X < m) (for the sign test); no distribution family is involved.

Bets follow the aGRAPA rule: lambda = (mu - m) / (s2 + (mu - m)^2) from
predictable estimates mu, s2 of the mean and variance, truncated to
[0, c/m] for bets on a larger mean and [0, c/(1 - m)] for bets on a
smaller one (c = 1/2), so that the wealth stays positive.  A two-sided
test averages the two one-sided wealth processes.

Cost per step (PERFORMANCE.md): the tests take 3 µs and a constant state;
BettingConfidenceSequence updates two wealths per grid cell, 0.2 ms with
numpy and 0.5 ms in Python for grid=1000, and checkpoints 40 kB.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .. import backend as _backend
from ..contracts import InputContract
from ..core import Procedure, decode_fields, require_state
from ..numerics import require_finite
from .sprt import REJECT_H0

ALTERNATIVES = ("two-sided", "greater", "less")
_TRUNCATION = 0.5
_LOG2 = math.log(2.0)


@dataclass(frozen=True)
class BettingState:
    n: int = 0
    mean: float = 0.0  # running mean of the scaled observations
    m2: float = 0.0  # running sum of squared deviations
    log_up: float = 0.0  # log wealth betting on a larger mean
    log_down: float = 0.0  # log wealth betting on a smaller mean
    max_log_wealth: float = 0.0
    ties: int = 0  # sign test: observations equal to the median, not bet on
    decision: str | None = None


@dataclass(frozen=True)
class BettingOutput:
    n: int
    estimate: float
    log_wealth: float
    p_value: float
    decision: str | None


def _log_add(a: float, b: float) -> float:
    m = max(a, b)
    return m + math.log(math.exp(a - m) + math.exp(b - m))


class _Betting(Procedure):
    """Shared wealth process; subclasses map an input to a value in [0, 1]."""

    def _setup(self, m: float, alpha: float, alternative: str, stop_on_reject: bool) -> None:
        if not 0 < m < 1:
            raise ValueError("the null value must lie strictly inside the range of the data")
        if not 0 < alpha < 1:
            raise ValueError("alpha must lie in (0, 1)")
        if alternative not in ALTERNATIVES:
            raise ValueError(f"alternative must be one of {ALTERNATIVES}")
        self.m, self.alpha, self.alternative, self.stop_on_reject = m, float(alpha), alternative, stop_on_reject
        self._log_level = math.log(1.0 / self.alpha)

    def initial_state(self) -> BettingState:
        return BettingState()

    def _bets(self, state: BettingState) -> tuple[float, float]:
        t = state.n
        mu = (0.5 + t * state.mean) / (t + 1)  # shrunk towards 1/2: predictable, defined at t = 0
        s2 = (0.25 + state.m2) / (t + 1)
        d = mu - self.m
        lam = d / (s2 + d * d)
        up = min(max(lam, 0.0), _TRUNCATION / self.m) if self.alternative != "less" else 0.0
        down = min(max(-lam, 0.0), _TRUNCATION / (1.0 - self.m)) if self.alternative != "greater" else 0.0
        return up, down

    def _log_wealth(self, log_up: float, log_down: float) -> float:
        if self.alternative == "greater":
            return log_up
        if self.alternative == "less":
            return log_down
        return _log_add(log_up, log_down) - _LOG2

    def _bet(self, state: BettingState, y: float, ties: int) -> tuple[BettingState, BettingOutput]:
        up, down = self._bets(state)
        log_up = state.log_up + math.log1p(up * (y - self.m))
        log_down = state.log_down + math.log1p(-down * (y - self.m))
        n = state.n + 1
        delta = y - state.mean
        mean = state.mean + delta / n
        m2 = state.m2 + delta * (y - mean)
        log_wealth = require_finite(self._log_wealth(log_up, log_down), "log wealth")
        max_log_wealth = max(state.max_log_wealth, log_wealth)
        decision = state.decision or (REJECT_H0 if log_wealth >= self._log_level else None)
        new = BettingState(n, mean, m2, log_up, log_down, max_log_wealth, ties, decision)
        return new, self._output(new, log_wealth)

    def _output(self, state: BettingState, log_wealth: float) -> BettingOutput:
        return BettingOutput(state.n, state.mean, log_wealth, min(1.0, math.exp(-state.max_log_wealth)), state.decision)

    def is_terminal(self, state: BettingState) -> bool:
        return self.stop_on_reject and state.decision is not None

    def decode_state(self, data) -> BettingState:
        state = decode_fields(BettingState, data)
        require_state(state.m2 >= 0, "negative sum of squares")
        return state


class BettingMeanTest(_Betting):
    """Anytime-valid test of E[X] = mean0 for observations bounded in [lower, upper].

    Valid for every distribution on [lower, upper] -- including skewed,
    discrete and heavy-tailed-but-bounded ones -- and for dependent data
    whose conditional mean given the past equals mean0.
    """

    name = "betting_mean_test"
    guarantee = "exact"
    e_value_field = "log_wealth"  # an e-process: usable by MultipleTests
    version = "1"

    def __init__(
        self,
        mean0: float,
        lower: float = 0.0,
        upper: float = 1.0,
        alpha: float = 0.05,
        *,
        alternative: str = "two-sided",
        stop_on_reject: bool = True,
        input: str = "x",
    ):
        if not (math.isfinite(lower) and math.isfinite(upper) and lower < upper):
            raise ValueError("need finite bounds lower < upper")
        self.mean0, self.lower, self.upper, self.input = float(mean0), float(lower), float(upper), input
        self._setup((self.mean0 - self.lower) / (self.upper - self.lower), alpha, alternative, stop_on_reject)

    def config(self) -> dict:
        return {
            "mean0": self.mean0,
            "lower": self.lower,
            "upper": self.upper,
            "alpha": self.alpha,
            "alternative": self.alternative,
            "stop_on_reject": self.stop_on_reject,
            "input": self.input,
        }

    def inputs(self):
        return {self.input: InputContract(self.input, lower=self.lower, upper=self.upper)}

    def step(self, state: BettingState, x, rng=None):
        y = (x[self.input] - self.lower) / (self.upper - self.lower)
        new, out = self._bet(state, y, state.ties)
        estimate = self.lower + new.mean * (self.upper - self.lower)
        return new, BettingOutput(out.n, estimate, out.log_wealth, out.p_value, out.decision)


class SequentialSignTest(_Betting):
    """Anytime-valid sign test of the median: H0 says P(X > median0) = P(X < median0).

    Only the signs of X - median0 are used, so the test is valid for every
    distribution with P(X > median0) = P(X < median0), with no moment
    assumptions at all (Cauchy data are fine).  Observations equal to
    median0 carry no sign; they are counted as ties and skipped.

    Without an atom at median0 that hypothesis says median0 is the median.
    With one -- discrete data, paired differences that are often zero -- a
    distribution can have median median0 and still more mass above it than
    below (0 with probability 0.5, 1 with 0.3, -1 with 0.2), and the test
    then rightly rejects H0, which is about the signs, not the median.  For paired data, test the
    differences against 0: pair the inputs with PositionalPair and map
    them with `difference`.

    `estimate` is the fraction of positive signs among the non-tied
    observations.
    """

    name = "sequential_sign_test"
    guarantee = "exact"
    e_value_field = "log_wealth"  # an e-process: usable by MultipleTests
    version = "1"

    def __init__(
        self,
        median0: float = 0.0,
        alpha: float = 0.05,
        *,
        alternative: str = "two-sided",
        stop_on_reject: bool = True,
        input: str = "x",
    ):
        if not math.isfinite(median0):
            raise ValueError("median0 must be finite")
        self.median0, self.input = float(median0), input
        self._setup(0.5, alpha, alternative, stop_on_reject)

    def config(self) -> dict:
        return {
            "median0": self.median0,
            "alpha": self.alpha,
            "alternative": self.alternative,
            "stop_on_reject": self.stop_on_reject,
            "input": self.input,
        }

    def inputs(self):
        return {self.input: InputContract(self.input)}

    def step(self, state: BettingState, x, rng=None):
        v = x[self.input]
        if v == self.median0:
            new = BettingState(
                state.n, state.mean, state.m2, state.log_up, state.log_down,
                state.max_log_wealth, state.ties + 1, state.decision,
            )
            return new, self._output(new, self._log_wealth(state.log_up, state.log_down))
        return self._bet(state, 1.0 if v > self.median0 else 0.0, state.ties)


@dataclass(frozen=True)
class BettingCSState:
    n: int = 0
    total: float = 0.0  # sum of the scaled observations
    squares: float = 0.0  # sum of (y_i - predicted mean_i)^2, for the plug-in variance
    log_up: tuple[float, ...] = ()  # one log wealth per cell, betting up at the right endpoint
    log_down: tuple[float, ...] = ()  # betting down at the left endpoint
    lower: float | None = None  # running intersection, in the units of the data
    upper: float | None = None


@dataclass(frozen=True)
class BettingCSOutput:
    n: int
    mean: float
    lower: float
    upper: float


class BettingConfidenceSequence(Procedure):
    """Confidence sequence for the mean of observations bounded in [lower, upper] (Waudby-Smith and Ramdas 2024).

    For bounded data with a constant conditional mean, the interval
    covers that mean at all times with probability at least 1 - alpha.
    This is an exact-arithmetic guarantee. Both backends use floating
    point. Set lower=0 and upper=1 for a conversion rate.

    On the unit scale the predictable stake lambda_i is common to all
    candidate means m. The two products start at one and use factors

        K+ : 1 + min(lambda_i, 0.5/m) (y_i - m)
        K- : 1 - min(lambda_i, 0.5/(1-m)) (y_i - m).

    A cap with zero denominator is infinite. The plus factor is
    nonincreasing in m (on its capped branch it is
    0.5 + y_i/(2m)). The minus factor is nondecreasing by symmetry. Thus for
    every m in a closed cell [l, r] the mixture (K+(m) + K-(m))/2 is
    at least (K+(r) + K-(l))/2. Discard a cell only if this lower
    bound reaches 1/alpha. At the true mean the mixture is a mean-one
    martingale, so Ville's inequality protects its cell at all times.

    Intersect the hull of surviving cells with the previous interval.
    An empty intersection leaves that interval unchanged. This fallback
    is never needed on the simultaneous coverage event. The state holds
    two log wealths per cell (grid defaults to 1000).
    """

    name = "betting_confidence_sequence"
    version = "2"  # version 1 stored both log wealths at the midpoint
    guarantee = "exact"

    def __init__(
        self, lower: float = 0.0, upper: float = 1.0, alpha: float = 0.05, *, grid: int = 1000,
        backend: str = "auto", input: str = "x",
    ):
        if not (math.isfinite(lower) and math.isfinite(upper) and lower < upper):
            raise ValueError("need finite bounds lower < upper")
        if not 0 < alpha < 1:
            raise ValueError("alpha must lie in (0, 1)")
        if type(grid) is not int or grid < 10:
            raise ValueError("grid must be an int, at least 10")
        self.lower, self.upper, self.alpha = float(lower), float(upper), float(alpha)
        self.grid, self.input = grid, input
        self._edges = tuple(j / grid for j in range(grid + 1))
        self._log_level = -math.log(self.alpha)
        self._c = _LOG2 + self._log_level
        self.backend = _backend.resolve(backend)

    def config(self) -> dict:
        return {"lower": self.lower, "upper": self.upper, "alpha": self.alpha, "grid": self.grid,
                "backend": self.backend, "input": self.input}

    def inputs(self):
        return {self.input: InputContract(self.input, lower=self.lower, upper=self.upper)}

    def initial_state(self) -> BettingCSState:
        zeros = (0.0,) * self.grid
        return BettingCSState(log_up=zeros, log_down=zeros)

    def _scale(self, y: float) -> float:
        # In floating point lower + (upper - lower) need not equal upper.
        if y <= 0.0:
            return self.lower
        if y >= 1.0:
            return self.upper
        width = self.upper - self.lower
        value = self.lower + y * width if math.isfinite(width) else (1.0 - y) * self.lower + y * self.upper
        return max(self.lower, min(self.upper, value))

    def step(self, state: BettingCSState, x, rng=None):
        value, width = x[self.input], self.upper - self.lower
        if math.isfinite(width):
            y = (value - self.lower) / width
        else:  # finite bounds can have an overflowing difference
            y = (value / 2 - self.lower / 2) / (self.upper / 2 - self.lower / 2)
        i = state.n + 1
        mu = (0.5 + state.total) / i
        s2 = (0.25 + state.squares) / i
        stake = math.sqrt(2.0 * self._c / (s2 * i * math.log1p(i)))
        # Every right endpoint is positive and every left endpoint is below one.
        if self.backend == "numpy":
            np = _backend.np
            edges = np.asarray(self._edges)
            left, right = edges[:-1], edges[1:]
            up_a = np.array(state.log_up) + np.log1p(np.minimum(stake, _TRUNCATION / right) * (y - right))
            down_a = np.array(state.log_down) + np.log1p(np.minimum(stake, _TRUNCATION / (1.0 - left)) * (left - y))
            kept = np.flatnonzero(np.logaddexp(up_a, down_a) - _LOG2 < self._log_level).tolist()
            log_up, log_down = up_a.tolist(), down_a.tolist()
        else:
            log_up, log_down, kept = [], [], []
            for j in range(self.grid):
                left_edge, right_edge = self._edges[j], self._edges[j + 1]
                up = state.log_up[j] + math.log1p(min(stake, _TRUNCATION / right_edge) * (y - right_edge))
                down = state.log_down[j] + math.log1p(min(stake, _TRUNCATION / (1.0 - left_edge)) * (left_edge - y))
                log_up.append(up)
                log_down.append(down)
                if _log_add(up, down) - _LOG2 < self._log_level:
                    kept.append(j)

        lo = self.lower if state.lower is None else state.lower
        hi = self.upper if state.upper is None else state.upper
        if kept:
            floor = max(lo, self._scale(self._edges[kept[0]]))
            ceiling = min(hi, self._scale(self._edges[kept[-1] + 1]))
            if floor <= ceiling:
                lo, hi = floor, ceiling
        total = state.total + y
        new = BettingCSState(i, total, state.squares + (y - mu) ** 2, tuple(log_up), tuple(log_down), lo, hi)
        return new, BettingCSOutput(i, self._scale(total / i), lo, hi)

    def encode_state(self, state: BettingCSState):
        return {"n": state.n, "total": state.total, "squares": state.squares, "log_up": list(state.log_up),
                "log_down": list(state.log_down), "lower": state.lower, "upper": state.upper}

    def decode_state(self, data) -> BettingCSState:
        state = decode_fields(BettingCSState, data)
        require_state(len(state.log_up) == len(state.log_down) == self.grid, "two wealths per grid cell")
        require_state(0 <= state.squares <= state.n and 0 <= state.total <= state.n, "running sums out of range")
        if state.n == 0:
            require_state(state == self.initial_state(), "invalid initial confidence sequence state")
        else:
            require_state(state.lower is not None and state.upper is not None
                          and self.lower <= state.lower <= state.upper <= self.upper, "invalid confidence interval")
        return state
