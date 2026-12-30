# sequential-analysis

[![PyPI](https://img.shields.io/pypi/v/sequential-analysis)](https://pypi.org/project/sequential-analysis/)
[![Python](https://img.shields.io/pypi/pyversions/sequential-analysis)](https://pypi.org/project/sequential-analysis/)
[![tests](https://github.com/andre-a-no/sequential-analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/andre-a-no/sequential-analysis/actions/workflows/tests.yml)
[![License: AGPL v3 or commercial](https://img.shields.io/badge/license-AGPL--3.0%20%7C%20commercial-blue)](https://github.com/andre-a-no/sequential-analysis/blob/main/COMMERCIAL.md)

**Sequential testing and online statistical inference in Python**: Wald's
SPRT and Kiefer–Weiss optimal tests, anytime-valid A/B tests and confidence
sequences (parametric and nonparametric: quantiles, two-sample tests,
heavy-tailed and bounded means), group sequential designs for clinical
trials, A/B testing (exact conversion tests, sample ratio mismatch,
covariate adjustment, many metrics with false discovery rate control),
change-point detection (CUSUM, Shiryaev–Roberts, nonparametric
e-detectors, Bayesian online change points), Kalman, particle and
hidden Markov filters with smoothing, forecasting with fixed or
continuously learnt parameters, several series at once (vector
autoregression, lead-lag and Granger tests, drifting regressions for
pairs) and streams of events (Hawkes processes, event studies, an as-of
join of news to price bars), and volatility (GARCH). Every procedure may be monitored
after each observation and stopped at any time, and a run is checkpointed
and resumed in Python or in the TypeScript executor. Bit-for-bit continuation
requires matching inputs, procedure configuration and arithmetic.
join of news to price bars), and volatility (GARCH). Runs can be inspected, checkpointed and resumed in Python or in the
TypeScript executor for supported procedures. Valid stopping rules and
error guarantees depend on the procedure and its assumptions.
Bit-for-bit continuation also requires matching inputs, configuration and arithmetic.

Documentation and tutorials: https://andre-a-no.github.io/sequential-analysis/

The [plain-language overview](docs/overview.md) explains use cases, inputs and
outputs, method selection and limits without requiring code. [llms.txt](llms.txt)
indexes source documentation; [AGENTS.md](AGENTS.md) gives development guidance.

New here? Start with the [user guide](https://andre-a-no.github.io/sequential-analysis/guide/).
It answers the common questions with code that runs: stopping an A/B test
early, confidence sequences, the SPRT, interim analyses of a trial and
change detection.

Sequential statistical inference, separated from the experimental runtime.

> **Procedure infers; consumers act.**

A sequential procedure — an SPRT, a change-point detector, a Kalman
filter, an optimal test from a design code — is a transition function

    (S_t, O_t, R_t) = F(S_{t-1}, X_t, R_{t-1})

and nothing else. sequential-analysis keeps everything around it in separate,
replaceable layers: where the observations come from (adapters), how inputs
are related (topology: pairing, key joins, time alignment), how they are
ordered and deduplicated (delivery), how they are acquired (a synchronous
loop or concurrent producers), how the run survives a crash (checkpoints),
and what is done with the results (consumers). The same procedure runs
unchanged on a file, a live instrument or a simulator, and a resumed run
can reproduce an uninterrupted one given the same statistical inputs,
checkpoint state and numerical environment. When buffering observations,
the runtime snapshots nested JSON values so a producer can reuse a list
after an offer returns.

The library is the reference implementation of the architecture described
in [`paper/main.tex`](https://github.com/andre-a-no/sequential-analysis/blob/main/paper/main.tex) ([PDF](https://github.com/andre-a-no/sequential-analysis/blob/main/paper/main.pdf)). It has no dependencies beyond the
Python standard library, and runs on Python 3.8 and later: an old system
Python is enough (see "Minimum versions" in CONTRIBUTING.md).

## Conceptual framework: the Sequentialist ecosystem

The ecosystem studies sequential decisions: observations arrive, evidence
changes, and a policy chooses whether to continue, act, wait or stop. It separates
three questions within the mathematical and cybernetic methods layer:

| Library | Central question | Responsibility |
|---|---|---|
| [sequential-analysis](https://github.com/andre-a-no/sequential-analysis) | What can we infer from the observations available so far? | Statistical tests, estimation, filtering, prediction and procedure-specific uncertainty guarantees. |
| [sequential-search](https://github.com/andre-a-no/sequential-search) | Which step should we explore next to reach an answer or a goal? | Search and reasoning over alternatives, experiments and rules, with explicit evidence, provenance and resource costs. |
| [sequential-games](https://github.com/andre-a-no/sequential-games) | How do participants pursue their own goals while their actions change a shared environment? | Interaction models for cooperation, competition and partially aligned interests, including asynchronous actions, local information and deliberate waiting. |

These are complementary responsibilities. A participant's policy can use search
to plan and statistical analysis to interpret observations; other participants
continue to act according to their own objectives. This describes how the
methods can be composed. Each package's implementation status is stated
separately below.

The naming convention expresses a further separation into three layers:

| Layer | Packages | Responsibility |
|---|---|---|
| Mathematical and cybernetic methods | `sequential-*`: analysis, search, games | Models, algorithms, explicit state and the assumptions under which a result holds. |
| Reusable engineering platform | `sequentialist-*`, including [core](https://github.com/andre-a-no/sequentialist-core) and [visuals](https://github.com/andre-a-no/sequentialist-visuals) | Durable application execution, storage, recovery, audit and presentation, according to each package's implemented scope. |
| Domain applications | `sequentialist-*`, including [ab](https://github.com/andre-a-no/sequentialist-ab), [quality](https://github.com/andre-a-no/sequentialist-quality), [monitor](https://github.com/andre-a-no/sequentialist-monitor), [clinical](https://github.com/andre-a-no/sequentialist-clinical) and [agentic](https://github.com/andre-a-no/sequentialist-agentic) | Subject-specific goals, workflows, adapters and user-facing decisions built from the methods and engineering components they need. |

Both the engineering platform and applications use the `sequentialist-*`
prefix. The platform is an open family of reusable packages; `core` currently
provides durable tasks built around `sequential-analysis` runs. This organization
does not imply that every combination already has an integration.

Across the ecosystem, state, information available to a decision, randomness,
costs and stopping reasons should be explicit. Evidence, resource expenditure
and real-world effects have separate meanings. Statistical validity, derivability
under supplied rules, properties of an interaction model and reliable execution
each require their own justification; a guarantee in one layer does not
automatically establish a guarantee in another.

## Installation

```
pip install sequential-analysis          # from PyPI
pip install .                            # from a checkout
pip install "sequential-analysis[fast]"  # with numpy: faster optimal designs
pip install "sequential-analysis[plot]"  # with matplotlib: plots of runs, designs and plans
```

The package is imported as `sequential_analysis`. Python 3.8 users need
a wheel. Building from a checkout or source distribution requires Python
3.9 or later because the build backend requires `setuptools>=77`.

**Upgrading to 0.5.0.** Before restoring a run, check the procedure
version. Saved version 1 states of `BettingConfidenceSequence` and
`BoundedABTest` require replay from the beginning under version 2.
See [migration and compatibility](SPEC.md#compatibility-and-migration-from-package-04).
The version in a source checkout may differ from the published package.

## A first run

```python
from sequential_analysis import Run, run_sync
from sequential_analysis.procedures import Gaussian, TwoSPRT
from sequential_analysis.sources import gaussian

test = TwoSPRT(Gaussian(sigma=1.0), theta0=0.0, theta1=0.5, alpha0=0.05, alpha1=0.05)
run = Run(test)
run_sync(run, gaussian("x", mean=0.5, sd=1.0, seed=7))
print(run.state.decision, "after", run.t, "observations")

checkpoint = run.checkpoint()          # plain JSON: state, random state, buffers, provenance
```

`examples/` has ten runnable scripts: offline use, paired data from
concurrent producers, checkpoint and resume, operating characteristics,
feedback control, executing a precomputed plan, designing an optimal plan,
nonparametric monitoring, a group sequential trial, and recovery under
different delivery orders. See the [experiment notes](paper/recovery/README.md)
for replication commands and a correction to the historical simulation table.

## Methods

<!-- --8<-- [start:methods] -->

Each procedure states what it promises in its `guarantee` attribute:
`exact` (error rates or coverage at every sample size, under the stated
assumptions), `asymptotic`, `model` (exact under a stated model or
prior), `approximate` or `none`. Where an exact procedure answers the
question, it is the one the documentation recommends first; the full
list is on the [which-method page](https://andre-a-no.github.io/sequential-analysis/choosing/).

| Kind | Procedures |
|---|---|
| Tests of simple hypotheses | `SPRT` (Wald), `TwoSPRT` (Lorden's 2-SPRT for the Kiefer–Weiss problem), `PlanTest` (executes any precomputed plan) |
| Group sequential trials | `GroupSequentialTest` (one mean), `GroupSequentialTwoMeans`, `GroupSequentialProportions`, `GroupSequentialLogRank` (two arms: continuous, binary and time-to-event endpoints; stratified log-rank), `GroupSequentialMonitor` (any statistic, alpha spent at the information actually reached); efficacy and non-binding futility boundaries; checked against rpact and R's survival package |
| Anytime-valid inference | `NormalMixtureSPRT` (mSPRT, known variance), `TMixtureSPRT` (unknown variance); both with always-valid p-value and confidence sequence |
| Nonparametric, anytime-valid | `QuantileTest`, `QuantileConfidenceSequence` (any quantile — median, 90th percentile — of any distribution, ties and atoms included; no moments), `KernelTwoSampleTest` (are A and B equally distributed? any difference: location, scale, shape; by betting), `BettingMeanTest`, `BettingConfidenceSequence` (mean of bounded data: conversion rates, scores), `SequentialSignTest` (P(X > m) = P(X < m); paired data via topology) |
| Means without normality | `CatoniConfidenceSequence` (exact, needs only a bound on the standard deviation; heavy tails and outliers), `AsymptoticConfidenceSequence` (estimated variance; coverage asymptotic, for long runs) |
| A/B tests | `BoundedABTest` (exact confidence sequence for an effect on any bounded metric), `RateRatioTest` (exact, events per unit of exposure, robust to a drifting common rate), `TwoProportionTest` (exact for any n, one- or two-sided; GROW e-values on blocks of units, 1.3–1.6 times the users of the asymptotic test; or universal inference for outcome-adaptive allocation), `SampleRatioMismatch` (is the traffic split as intended?), `ABTest` (difference of means with a pre-experiment covariate, CUPED-like, confidence sequence), `RatioABTest` (ratio metrics such as revenue per session or click-through rate, and relative lift: delta method on user totals, asymptotic confidence sequences for the difference and the lift), `MultipleTests` and `e_bh` (many metrics or arms, false discovery rate at any stopping time), `MultipleTests.versus_control`; `ThompsonAllocation` (redirects traffic to the arms likely to be best, with a floor and an optional reserve for the control; expected-loss deployment rule) with `BoundedABTest(propensity_input=...)`, exact under any allocation |
| Regression and survival | `AnytimeLinearModel` (anytime-valid F/t tests and confidence sequences for regression coefficients, covariate-adjusted effects; exact under Gaussian errors), `AnytimeLogRankTest` (anytime-valid log-rank test and hazard-ratio confidence sequence, any baseline hazard; stratified with `strata=`) |
| Experiment programmes and planning | `OnlineFDR` (e-LOND: false discovery rate over a series of experiments decided one by one), `sequential_analysis.planning.simulate` (power and stopping-time distribution of any procedure) |
| Change-point detection | `CUSUM`, `ShiryaevRoberts`; `MeanEDetector`, `QuantileEDetector` (nonparametric e-detectors: average run length to a false alarm at least the target for every distribution with the given mean or quantile) |
| Filtering and estimation | `KalmanFilter` (any linear Gaussian state-space model: trends, autoregressions, tracking, control input; exact likelihood), `RobustKalmanFilter` (Student-t observation noise: outliers discounted), `HiddenMarkovFilter` (which hidden regime now; categorical, Gaussian, Student-t, multivariate Gaussian or Poisson observations), `OnlineHMM` (the same while learning the transition and emission parameters on the stream: online EM), `ParticleFilter` (any model you can simulate: stochastic volatility, heavy tails; unbiased likelihood), `LocalLevelKalman`, `BootstrapParticleFilter`, `MeanDifference`, `EMA` |
| Smoothing and fitting (offline) | `sequential_analysis.smoothing`: `kalman_smoother` (Rauch–Tung–Striebel), `forward_backward` and `viterbi` for hidden Markov models; `sequential_analysis.hmm_fit.fit_hmm` (Baum–Welch with restarts; agrees with hmmlearn) |
| Forecasting | `ExponentialSmoothing` (ETS: level, additive or damped trend, additive season; forecasts and intervals agree with statsmodels), `AutoRegressive` (AR(p)), each with regressors known ahead (promotions, holidays, prices), an optional log scale, and fixed parameters from `sequential_analysis.forecasting.fit_ets` / `fit_ar` or learnt on the stream (Bayesian regression on the lags and regressors with forgetting; the noise level; the effects of regressors); `PoissonSmoothing` (counts: negative binomial forecasts with count intervals, `fit_counts`, `averaged_counts`); `ModelAveraging`, `averaged_smoothing` (weights forecasters by their predictive densities, with forgetting: learns the smoothing parameters); `ConformalForecast` (distribution-free intervals around any forecaster: long-run coverage for any data); `ForecastComparison` (anytime-valid: is forecaster A better than B?) |
| Several series | `VectorAutoRegressive` (VAR(p) with fixed coefficients from `fit_var`, which agrees with statsmodels, or learnt online with forgetting: multivariate Student t forecasts), `CrossCorrelation` (lead-lag correlations at lags -L..L), `Lagged` (feeds any procedure the past of its inputs; with `AnytimeLinearModel`, an anytime-valid Granger test), `DynamicRegression` (drifting coefficients with unknown variance: hedge ratios, time-varying betas, the spread's z-score) |
| Event streams | `HawkesProcess` (exact filter of a self-exciting process: intensity, likelihood, time-rescaled compensators, expected events; `fit_hawkes`, `simulate_hawkes`), `EventStudy` (cumulative reaction after events, with confidence sequences), the `AsOfJoin` topology (events attached to the bars that knew them, with decayed sums, no look-ahead) |
| Volatility | `GARCH` (GARCH(1,1) and GJR-GARCH(1,1), normal or Student t shocks: variance forecasts, value at risk, standardized residuals), `sequential_analysis.garch_fit.fit_garch` (maximum likelihood; agrees with the arch package) |
| Bayesian change points | `BayesianChangePoint` (Adams–MacKay run-length posterior; unknown parameters before and after the change; normal, Poisson, 0/1 data) |

Likelihood-ratio procedures take a family: `Gaussian` (known variance),
`Bernoulli`, `Poisson`, `Exponential`.

**Filters are checked against exact references.** The Kalman filter
agrees with exact Gaussian conditioning computed in rational arithmetic to
2·10⁻¹⁵; the hidden Markov filter and the change-point posterior agree with
enumeration of every hidden path or segmentation to 10⁻¹⁵; the particle
filter converges to the Kalman filter and to a filter by numerical
integration, and its likelihood estimate is unbiased (`tests/test_filters.py`).

**Which method for data that are not normal?** For a median or another
quantile — latencies, revenue per user, anything heavy-tailed — use the
quantile procedures: they assume nothing about the distribution. To ask
whether two groups differ at all, `KernelTwoSampleTest`. For a mean, the
data have to be bounded (`BettingConfidenceSequence`, exact) or have a known
bound on their variance (`CatoniConfidenceSequence`, exact); otherwise
`AsymptoticConfidenceSequence` is valid only approximately and for long
runs — no method can guarantee coverage of a mean of arbitrary unbounded
data. All of them may be monitored after every observation; each
docstring gives the simulated error rates on skewed, heavy-tailed and
discrete data.

**Design** (`sequential_analysis.design`), computed offline before the experiment:

- `operating_characteristic(plan, family, theta)` — error probabilities,
  stopping-time distribution and expected sample size of a plan, without
  simulation: exact for Bernoulli and Poisson data, on a fine lattice
  (error of order h²) for normal and exponential data;
- `kiefer_weiss_plan(theta0, theta1, alpha0, alpha1, horizon, family=...)` —
  the plan with a maximum sample size that minimises the expected sample
  size at θ* (modified Kiefer–Weiss problem), by backward induction, for
  Bernoulli, Poisson, normal and exponential data. With
  `theta_star="least-favourable"` it solves the Kiefer–Weiss problem
  itself: θ* is placed where the maximum expected sample size is attained
  (Lorden's characterisation) — the root of that condition for normal and
  exponential data, the best candidate of a bisection for discrete data,
  where the condition holds only approximately. For response
  rates 30% against 50% at error rates 0.05 it lowers the maximum expected
  sample size from 50.8 (Wald's SPRT calibrated to the same errors) to
  45.2, and to 45.0 with the least favourable θ*. For a normal mean 0
  against 0.5 (horizon 120) it needs 31.0 observations on average at θ*,
  against 31.3 for Lorden's 2-SPRT with thresholds calibrated to the same
  errors: the 2-SPRT is already close to optimal there. A design takes
  about a second for the Bernoulli example and from seconds to a minute
  for normal data on the default lattice. The least favourable θ* takes
  longer: for discrete data it designs about a dozen candidates and
  compares their largest expected sample sizes, some thirty times the time
  of one design; for normal data it finds the root of Lorden's
  characterisation from the precomputed table below, in a few designs. With `numpy`
  installed (optional: `pip install "sequential-analysis[fast]"`) the backward pass on
  wide lattices — normal, exponential, Poisson with larger rates — runs as
  array operations, about ten times faster, with the same plans. Targets that no test with `horizon`
  observations can meet (the Neyman–Pearson bound) are reported at once.

**Least favourable θ\* for normal data** is precomputed:
`tabulated_least_favourable(alpha0, alpha1, rho)` gives the root of Lorden's
characterisation for α₀, α₁ ∈ [0.005, 0.2] to about 3·10⁻⁴ of θ₁ − θ₀
(`rho` is how much longer the horizon is than the shortest fixed-sample
test; the root hardly depends on it above 1.5). `theta_star="least-favourable"`
starts its search from it, which makes it two to four times faster; the
search still verifies the characterisation. The table is computed by
`tools/least_favourable_table.py` on Gauss–Lobatto–Legendre nodes
(D-optimal for polynomial regression) and checked on Halton points not
used in the fit.

**Design cache** (`sequential_analysis.cache`): every plan `kiefer_weiss_plan`
computes is stored on disk and returned from there when the same question
is asked again — the key is every argument, the family, the library version
and the version of the design algorithm. A stored plan is not trusted
blindly: its operating characteristic is recomputed and must reproduce the
stored one and meet the requested error rates, otherwise it is computed
again. Every save, load and ignored file is reported on the logger
`sequential_analysis.cache` (visible by default):

```
design cache: computed kiefer_weiss_plan(0.3, 0.5, 0.05, 0.05, horizon=150, family=bernoulli, theta_star=None) in 1.2 s and saved it to /home/me/.cache/sequential-analysis/kiefer_weiss-<hash>.json
design cache: loaded kiefer_weiss_plan(...) from /home/me/.cache/sequential-analysis/kiefer_weiss-<hash>.json (computed in 1.2 s); error rates verified
```

The directory is `cache=` if given, else `$SEQUENTIAL_ANALYSIS_CACHE`, else
`$XDG_CACHE_HOME/sequential-analysis` or `~/.cache/sequential-analysis`; `cache=False` or
`SEQUENTIAL_ANALYSIS_CACHE=off` turns it off, `clear_design_cache()` empties it. A
cache that cannot be written is reported and never fails the design.

**Group sequential designs** (`sequential_analysis.group_sequential`):
`group_sequential_design(alpha, fractions, spending)` computes efficacy
boundaries for planned analyses from an alpha-spending function
(O'Brien–Fleming and Pocock types, power family, or your own), one- or
two-sided, and gives crossing probabilities, power, expected sample size
and the maximum sample size for a target power. With
`futility=..., power=...` it adds non-binding futility boundaries by beta
spending. The O'Brien–Fleming boundaries for five looks reproduce the
published 4.877, 3.357, 2.680, 2.290, 2.031.

`design.at(fractions)` recomputes the boundaries for analyses that do not
happen as planned. The design also gives maximum sample sizes for two
means and two proportions, the number of events for a log-rank test, and
the inflation factor.

These agree with rpact: 56 designs, boundaries to 2·10⁻⁷, and 44 sample
sizes. `tools/r_reference.R` computes the reference values, and a CI job
regenerates them with R and compares again on every change.

**Inputs**: `sequential_analysis.sources` binds values, files (`from_csv`, with
explicit conversion), simulators and replayed logs to logical inputs.
Transformations between topology and procedure, or between the stages of
a `Chain`, are `Transform` objects (`Difference`, `Field`, or your own)
with a name, a version and a configuration that the checkpoint records.

Every statistical claim in the docstrings — error rates, coverage, run
lengths, optimality — is checked by a test (`tests/test_methods.py`).
<!-- --8<-- [end:methods] -->

## Guarantees

- **Transactional updates.** States are immutable values; a failed step
  leaves the previous state in place.
- **Exact resumption.** A checkpoint holds the inferential state, the
  64-bit random state, topology buffers, source positions, the
  observation log position and provenance. Restoring it and continuing
  gives the same trajectory and history digest as never stopping. A
  damaged or foreign checkpoint is refused with a message naming the
  problem.
- **Invalid input never stops the run by default.** It is skipped,
  counted and reported as a warning on the `sequential_analysis` logger with a
  structured `incident` record. `on_invalid="raise"` or an exception class
  makes it fatal; `max_invalid_streak=N` stops the run after N invalid
  inputs in a row, when the source rather than a message is broken. Contracts are strict: `numpy` scalars, booleans and
  strings are refused with a message saying how to convert them. Observations must be exactly recordable in JSON
  (finite numbers, integers within 2^53, UTF-8 strings, string source names, int sequence numbers); others are
  invalid input, so logs and checkpoints always replay. One that delivery cannot even order (a source that is not a
  string, a sequence number that is not an int) is rejected before delivery and is not logged.
- **Numerical failures are loud.** A transition that overflows or produces a non-finite state or output raises
  `NumericalError` and commits nothing; variance-based tests also raise it when rescaled data make the variance underflow.
- **Portable digests.** History digests and checkpoint identifiers use
  RFC 8785 canonical JSON. `conformance/` holds language-independent test
  vectors; `node conformance/check.mjs` reproduces them in JavaScript.

What sequential-analysis does **not** do: it does not keep observations beyond the
last checkpoint. After a restore they must come again from the sources; a
source that cannot replay them has to be buffered by the application.

## Checkpoints and backends

<!-- --8<-- [start:checkpoints] -->

A checkpoint is a plain JSON value: the procedure's identity (name,
version, configuration), its state, the 64-bit random state, topology
buffers, source positions, the observation log position, counters and
provenance. What "the restored run continues exactly" means, and when it
holds:

- **Same procedure, same arithmetic.** `Run.restore` compares the
  procedure's identity with the checkpoint's and refuses any difference
  (`IncompatibleCheckpoint`). The identity includes the version, which
  changes whenever the arithmetic of a procedure changes, even in the last
  bits: a checkpoint of an older version is refused rather than continued
  differently. (0.2.0 changed the Kalman filter, the t-mixture SPRT and the
  group sequential test.)
- **The backend is part of the identity.** `ParticleFilter`,
  `KernelTwoSampleTest`, `BettingConfidenceSequence` and
  `CatoniConfidenceSequence` take `backend="auto" | "python" | "numpy"`;
  "auto" becomes "numpy" when numpy is installed, and the resolved value is
  stored. A run computed with numpy is continued with numpy; on a machine
  without numpy its restore is refused, not silently continued in Python.
  To move such a run, start a new one from its state
  (`Run(..., initial_state=..., initialized_from=...)`): the numbers carry
  over, the provenance says it is a new run.
- **Fixed group sequential plans.** Compute the design once. Before the
  first run, call `freeze_group_plan(procedure)` from `sequential_analysis.plans`.
  Use `load_group_plan(plan)` for the first run and every restore. This
  preserves the exact decision thresholds, including conversions to t.
  The [checkpoint guide](https://andre-a-no.github.io/sequential-analysis/checkpoints/)
  gives a complete example.
- **Arithmetic.** Python's `math` functions can differ in their last bits
  across systems. NumPy results may also vary across processors and
  releases. The provenance records the NumPy version, and a change logs
  a `numpy_version` incident on restore. Even a small difference can
  change a decision at a boundary. A fixed plan removes a source of
  variation in the thresholds. For bitwise reproducibility also verify
  the arithmetic of the statistic on the target systems.

- **Bit for bit, and where.** With the Python backend a run depends only
  on IEEE 754 arithmetic, sums in a fixed left-to-right order, and the
  `exp`, `log` and similar functions of the platform's C library (through
  the `math` module) — not on the Python version (3.8 to 3.14 give the
  same bits). The mainstream C libraries agree on these functions in all
  but rare cases; the conformance vectors in `conformance/` pin the bits
  down and are checked in CI, in Python and in JavaScript. With the numpy backend a run is reproducible bit for bit
  on the same machine and numpy version; numpy's `exp`, `log` and sums may
  change their last bits between numpy versions and processors. The
  provenance records the numpy version, and restoring a numpy run under
  another one logs a `numpy_version` incident. Differences in the last bits can
  change a decision at a boundary. For exact replay, fix the backend,
  platform math library, implementation and evaluation order. The
  cross-language tests specify their own numerical tolerances.

fix/freeze-group-decision-plans
- **Randomness.** Randomized procedures draw from one SplitMix64 state,
  stored in the checkpoint; the numpy backend draws exactly the same
  uniforms from it, so the particle filter consumes the same random
  numbers in both backends (its results agree to about 1e-12).
- **Size.** Most procedures checkpoint a few hundred bytes whatever the
  length of the run. Those that hold the sample (`QuantileConfidenceSequence`,
  `KernelTwoSampleTest`, `CatoniConfidenceSequence`) grow by about 20 bytes
  per observation, `ParticleFilter` stores every particle, and
  `BayesianChangePoint` one entry per run length kept; see
  [PERFORMANCE.md](https://github.com/andre-a-no/sequential-analysis/blob/main/PERFORMANCE.md). A checkpoint
  costs a JSON encoding of the state, so take them as often as the state
  size allows.
- **Not part of the trajectory.** Wall-clock times in the provenance
  events and a run identifier generated when none is given differ from run
  to run. For identical accepted inputs the history digest stays fixed.
<!-- --8<-- [end:checkpoints] -->

## Plotting

`sequential_analysis.plotting` draws:

* a run's e-process with its 1/α threshold and the stop;
* a confidence sequence as a band;
* group sequential boundaries with the observed path;
* a change detector's statistic and alarm;
* a filter's mean with ±2 sd, and the smoother's;
* the distribution of stopping times from `planning.simulate`.

Each function takes a `Recorder` (or the outputs) and returns the
matplotlib Axes. matplotlib is needed only when a function is called.
See the
[plotting guide](https://andre-a-no.github.io/sequential-analysis/plotting/).

## Speed

A step takes microseconds for the tests, CUSUM and the scalar filters,
about 0.1 ms for a small Kalman filter, and grows with the run for the
procedures that hold the sample. numpy accelerates the array-heavy ones
2 to 12 times (a particle filter with 20 000 particles: 35 ms → 2.7 ms per
step). [PERFORMANCE.md](https://github.com/andre-a-no/sequential-analysis/blob/main/PERFORMANCE.md) has the
measured table for every procedure and backend; `python tools/benchmark.py`
measures them on your machine, and CI reports it on every change.

## Development

```
pip install -e . ruff mypy
python -m unittest discover -s tests -t .
ruff check . && mypy
node conformance/check.mjs
cd paper && latexmk -pdf main.tex   # the paper; needs TeX Live with biber
```

See [CONTRIBUTING.md](https://github.com/andre-a-no/sequential-analysis/blob/main/CONTRIBUTING.md).

## Citing

If you use sequential-analysis in research, please cite it: the
repository's [CITATION.cff](https://github.com/andre-a-no/sequential-analysis/blob/main/CITATION.cff)
gives the details, and GitHub's *Cite this repository* button turns them
into BibTeX or APA. Releases are archived on Zenodo with a DOI.

## License

sequential-analysis is dual-licensed:

- **Free** under the [GNU AGPL v3](https://github.com/andre-a-no/sequential-analysis/blob/main/LICENSE) — for research, teaching
  and development, for open-source projects under the AGPL (or GPL v3), and
  for products and services whose complete source code is published under
  the AGPL.
- **Commercial license** — for closed-source products and for network
  services whose source code is not published. Contact Novikov Laboratories
  LLC; who needs which license is set out in
  [COMMERCIAL.md](https://github.com/andre-a-no/sequential-analysis/blob/main/COMMERCIAL.md).

Authors: Alexander Stepanov, Andrej Novikov.
Copyright © 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation).
