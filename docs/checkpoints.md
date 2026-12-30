# Checkpoints, logs and backends

--8<-- "README.md:checkpoints"

The exact formats -- checkpoint, observation log, delivery and topology
states, history digest -- are in the [specification](spec.md).

## Move a fixed group sequential plan between hosts

A design computed twice from the same spending rule can produce different
last bits on different platforms. For a fixed schedule, freeze the fitted
procedure before the first observation. Save the resulting JSON alongside
the checkpoint. Both executors must use the same evaluated plan.

```python
import json
from sequential_analysis import Run
from sequential_analysis.group_sequential import group_sequential_design
from sequential_analysis.plans import freeze_group_plan, load_group_plan
from sequential_analysis.procedures import GroupSequentialTwoMeans

design = group_sequential_design(0.025, [0.5, 1.0], "obrien-fleming")
procedure = GroupSequentialTwoMeans.from_design(design, 80, sigma=None)
plan = freeze_group_plan(procedure)
run = Run(load_group_plan(plan))
run.step({"arm": 0, "y": 2.0})
message = json.dumps([plan, run.checkpoint()], allow_nan=False)

saved, checkpoint = json.loads(message)
continued = Run.restore(load_group_plan(saved), checkpoint)
continued.start()
continued.step({"arm": 1, "y": 3.0})
print(continued.t, continued.history_digest)
```

The format `sequential-analysis.group-plan/1` contains the procedure's
name, version and full execution configuration, including analysis counts,
efficacy thresholds and any futility thresholds. The SHA-256 checksum
covers the UTF-8 canonical JSON of the object containing `format` and
`procedure`. A changed payload fails the checksum check. Authenticate the
sender or keep the expected digest separately if the transport is untrusted.

The supported procedures are `GroupSequentialTest`,
`GroupSequentialTwoMeans`, `GroupSequentialProportions` and
`GroupSequentialLogRank`. The adaptive `GroupSequentialMonitor` calculates
thresholds at the information actually reached and has no fixed schedule.

For estimated variances the frozen identity also carries the evaluated
t thresholds in `config.t_limits`. The TypeScript executor reads them from
the checkpoint. An existing unfrozen t checkpoint has a different identity.
Continue it using the original procedure and arithmetic. Never add the field
to a checkpoint by hand. Keep the original design inputs separately for
planning or auditing a future experiment.

Freezing preserves the specified thresholds. It does not validate the
statistical design, change the guarantee of the underlying method, or make
results invariant to differences in computing the statistic itself.
