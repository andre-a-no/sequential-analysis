# Recovery and paired simulation experiments

These are synthetic observations. The two measured checkouts report the same package
version. Use the commit and the source fingerprints in the JSON files to
distinguish them. From the checkout containing this note, run in a clean shell
with Python 3.8 or above and assertions enabled:

```sh
base=61fc5ebcdeaa70f71c405bff212bb496c10bdf03
scratch=$(mktemp -d)
git archive "$base" src | tar -x -C "$scratch"
PYTHONPATH="$scratch/src" python -S examples/10_recovery_experiment.py > "$scratch/before.json"
git archive 191864592982c8e8fa0c87cb70fafc3176d329f9 src | tar -x -C "$scratch"
PYTHONPATH="$scratch/src" python -S examples/10_recovery_experiment.py > "$scratch/after.json"
PYTHONPATH=src python -S examples/10_recovery_experiment.py > "$scratch/current.json"
PYTHONPATH=src python -S examples/04_kiefer_weiss_oc.py 20000 > "$scratch/gaussian.txt"
```

The timing comparison isolates the ownership fix. The subsequent queue
overflow fix changes the fingerprint of the asynchronous driver. Example
10 uses synchronous delivery, so the current checkout should reproduce
the semantic results of the ownership fix.

## Delivery and recovery

For each of two procedures, the expected path comes from direct steps on
three differences. Each of the 20 order-preserving merges is cut before
the first message, between messages or after the last. A restored run
receives the suffix alone or the entire prefix again before the suffix.
Both checkouts pass 560 comparisons and suppress 840 duplicates. Audit
counters for the duplicates intentionally differ from a clean run.

The second experiment overwrites a producer's list after the first offer.
The decision differs from replay for 10 of 20 orders at the base revision
and none here. Copying in the adapter avoids all discrepancies on both
revisions. These are counts over a finite design, not operational rates.

Timings are descriptive. The recorded runs used two concurrent CPython
3.12.16 processes on shared Linux x86-64 hardware. Each process shuffled
conditions within each round with seed 41. The script discards a warm-up,
then records 11 batch means of process CPU time per case in microseconds,
with cyclic GC disabled. Checkpoint cost includes compact JSON and UTF-8.
Restore includes decoding, factory calls and reconstruction up to PAUSED.
The offer experiment times creation of a run and 100 one-sided offers of
an unchanged list. It excludes disk and network I/O. Compare counts and
decisions on a rerun. CPU timings depend on the machine and load.

## Correction to the operating-characteristic table

The historical draft in `paper/main.tex` and its PDF predate this change.
To reproduce its simulation, use the original example at the base commit.
Resetting one stream per method does not keep successive replicates paired
once their stopping times differ. The former simulated threshold 2.456
also only approximately matched the error probabilities.

The revised example matches the numerically integrated error of Wald's
test before simulation. It resets a stream per parameter and replicate,
shares the path prefix across methods and reports paired standard errors.
The resulting threshold is about 2.43515728, with a bound of 78 observations.
The improvement at the midpoint comes with greater expected sample sizes at
both hypotheses. The last digits may depend on the platform math library.

## Independent numerical checks

Run `PYTHONPATH=src python -S paper/recovery/boundary.py` for two input
sequences near a terminal tie. These compare distinct representations,
not a checkpoint round trip. Run the optional independent calculation
with NumPy and SciPy installed:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python paper/recovery/normal.py
```

It uses a different implementation of quadrature, normal tails and root
finding. The reported SE is the predicted sampling error for a hypothetical
mean of 20,000 independent paths. The optional fixed-horizon optimization
is a numerical comparison at a separate target error of 0.05.

## Decision and replay controls

Run from the root of this checkout. The first two controls require only
Python. The last two also require the compiled TypeScript executor.

```sh
PYTHONPATH=src python -S paper/recovery/key_order.py
PYTHONPATH=src python -S paper/recovery/representation.py
(cd ts && npm ci && npm run build)
PYTHONPATH=src python -S paper/recovery/transfer_checks.py
PYTHONPATH=src python -S paper/recovery/number_domain.py
```

Compare the output with `controls.txt`. The two-key example checks all six
interleavings. For objects, select the field by name even when the order is
stable. A first-field transform reads `a` in the sorted object, whereas the
intended reading is `z`. For sequence delivery, repeating all readings in
a different order across sources can reverse a decision. See the example
in `sources.skip_to` for replay from a retained stream of incoming offers.

The transfers cover two stopping directions, two sequence gaps, and a
particle filter. The last script checks both sides of the binary64 integer
boundary using floats in a real field. Do not supply an oversized integer
identifier through a parser that can round it before validation.
