"""Non-inferiority rule of the release policy (docs/PROTOCOL_v0.4.md section 7).

Pure functions. This is only the last rule of the gate; the thresholds that run before it belong
to `decide()` (plan stage G8).
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np

from gatebench.metrics import cluster_bootstrap
from gatebench.support_contracts import GateDecision

EPSILON = 0.10
_TOL = 1e-9  # float noise must not decide a CI bound that sits exactly on -epsilon


@dataclass(frozen=True)
class NonInferiorityResult:
    decision: GateDecision
    mean_diff: float
    low: float
    high: float
    epsilon: float
    n_cases: int
    n_families: int
    zero_width: bool  # the CI is a single point, so it carries no information on uncertainty


def classify(low: float, high: float, epsilon: float = EPSILON) -> GateDecision:
    """PASS if low >= -epsilon, FAIL if high < -epsilon, otherwise ESCALATE."""
    if low > high:
        raise ValueError("low must not exceed high")
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    if low >= -epsilon - _TOL:
        return GateDecision.PASS
    if high < -epsilon - _TOL:
        return GateDecision.FAIL
    return GateDecision.ESCALATE


def non_inferiority(
    diffs: Sequence[int],
    families: Sequence[Hashable],
    *,
    epsilon: float = EPSILON,
    n_resamples: int = 2000,
    seed: int = 20261203,
) -> NonInferiorityResult:
    """Apply the rule to d = acceptable(candidate) - acceptable(baseline), one value per case."""
    if len(diffs) != len(families):
        raise ValueError("diffs and families must have equal length")
    if not set(diffs) <= {-1, 0, 1}:
        raise ValueError("diffs must be -1, 0 or 1")
    d = np.asarray(diffs, dtype=np.int64)
    boot = cluster_bootstrap(
        families, lambda idx: d[idx].sum() / len(idx), n_resamples=n_resamples, seed=seed
    )
    return NonInferiorityResult(
        decision=classify(boot.low, boot.high, epsilon),
        mean_diff=float(boot.point),
        low=boot.low,
        high=boot.high,
        epsilon=epsilon,
        n_cases=len(d),
        n_families=len(set(families)),
        zero_width=boot.low == boot.high,
    )
