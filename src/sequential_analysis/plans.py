# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Novikov Laboratories LLC (Kazan, Tatarstan, Russian Federation)
# Commercial licenses for use outside the AGPL: see COMMERCIAL.md
"""Portable, evaluated plans for fixed-schedule group sequential procedures."""
from __future__ import annotations

import hashlib

from .canonical import canonical_json
from .core import Procedure
from .procedures.group_sequential import (
    GroupSequentialLogRank,
    GroupSequentialProportions,
    GroupSequentialTest,
    GroupSequentialTwoMeans,
)

GROUP_PLAN_FORMAT = "sequential-analysis.group-plan/1"
_MEANS = (GroupSequentialTest, GroupSequentialTwoMeans)
_FIXED = (*_MEANS, GroupSequentialLogRank, GroupSequentialProportions)


def _digest(identity: dict) -> str:
    payload = canonical_json({"format": GROUP_PLAN_FORMAT, "procedure": identity})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def freeze_group_plan(procedure: Procedure) -> dict:
    """Capture a fixed schedule *before* starting a run. Use load_group_plan on every host.

    The detached JSON object includes the actual t thresholds for estimated
    variances. The checksum detects accidental changes, not malicious edits.
    """
    if type(procedure) not in _FIXED:
        raise ValueError("expected a built-in fixed-schedule group sequential procedure")
    identity = procedure.identity()
    if isinstance(procedure, _MEANS) and procedure.sigma is None:
        identity["config"]["t_limits"] = {
            "bounds": list(procedure._bounds),
            "futility": None if procedure._futility is None else list(procedure._futility),
        }
    return {"format": GROUP_PLAN_FORMAT, "procedure": identity, "sha256": _digest(identity)}


def load_group_plan(plan: dict) -> Procedure:
    """Create the procedure for Run or Run.restore without solving for any boundaries.

    Only built-in fixed-schedule procedures are supported. As for checkpoints,
    the application must authenticate the plan or store its digest separately.
    """
    if (not isinstance(plan, dict) or set(plan) != {"format", "procedure", "sha256"}
            or plan["format"] != GROUP_PLAN_FORMAT):
        raise ValueError("invalid or unsupported group plan format")
    identity = plan["procedure"]
    if not isinstance(identity, dict) or set(identity) != {"name", "version", "config"}:
        raise ValueError("invalid group plan identity")
    if _digest(identity) != plan["sha256"]:
        raise ValueError("group plan checksum mismatch")
    cls = next((p for p in _FIXED if p.name == identity["name"]), None)
    if cls is None or cls.version != identity["version"]:
        raise ValueError("unsupported group plan procedure or version")
    config = identity["config"]
    if not isinstance(config, dict):
        raise ValueError("invalid group plan configuration")
    if cls in _MEANS and config.get("sigma") is None and not isinstance(config.get("t_limits"), dict):
        raise ValueError("group plan missing effective t limits")
    try:
        procedure = cls(**config)
    except (TypeError, KeyError, OverflowError) as error:
        raise ValueError("invalid group plan configuration") from error
    if canonical_json(procedure.identity()) != canonical_json(identity):
        raise ValueError("group plan did not reproduce the exact procedure identity")
    return procedure
