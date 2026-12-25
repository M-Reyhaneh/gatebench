"""Monte Carlo simulation of the non-inferiority gate (plan stage G9). SIMULATED data only.

No model, API or dataset is involved: versions, scenarios and judge errors are random draws from
rates chosen by us. The results describe the decision rule, not any real judge or chatbot.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from gatebench.noninferiority import EPSILON, classify
from gatebench.support_contracts import GateDecision


@dataclass(frozen=True)
class World:
    """Assumed rates of one simulated setting. None of them is measured."""

    name: str
    family_size: int  # cases per scenario family
    icc: float  # similarity of breakage inside a family: 0 independent, near 1 all or none
    baseline_ok: float  # P(a baseline response is truly acceptable)
    fix_rate: float  # P(candidate repairs a case the baseline got wrong)
    judge_false_alarm: float  # P(judge flags an acceptable response)
    judge_miss: float  # P(judge accepts an unacceptable response)

    def break_rate(self, drop: float) -> float:
        """P(candidate breaks a case the baseline got right) that gives a true mean d of -drop."""
        rate = (drop + (1 - self.baseline_ok) * self.fix_rate) / self.baseline_ok
        if not 0 <= rate <= 1:
            raise ValueError(f"drop {drop} is impossible in world {self.name!r}")
        return rate


def _family_rates(
    rng: np.random.Generator, mean: float, icc: float, shape: tuple[int, int]
) -> np.ndarray:
    """One rate per simulated family: beta distributed with intraclass correlation `icc`."""
    if icc == 0 or mean in (0, 1):
        return np.full(shape, float(mean))
    k = (1 - icc) / icc
    return rng.beta(mean * k, (1 - mean) * k, size=shape)


def _judge(rng: np.random.Generator, truth: np.ndarray, world: World) -> np.ndarray:
    u = rng.random(truth.shape)
    return np.where(truth, u >= world.judge_false_alarm, u < world.judge_miss)


def simulate_diffs(
    world: World, drop: float, n_cases: int, n_sims: int, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """(true d, d as seen through the judge), each of shape (n_sims, families, family_size)."""
    if n_cases % world.family_size:
        raise ValueError("n_cases must be a multiple of family_size")
    n_families = n_cases // world.family_size
    shape = (n_sims, n_families, world.family_size)
    breaks = _family_rates(rng, world.break_rate(drop), world.icc, shape[:2])[..., None]
    fixes = _family_rates(rng, world.fix_rate, world.icc, shape[:2])[..., None]
    baseline = rng.random(shape) < world.baseline_ok
    u = rng.random(shape)
    candidate = np.where(baseline, u >= breaks, u < fixes)
    true_d = candidate.astype(np.int64) - baseline
    seen_d = _judge(rng, candidate, world).astype(np.int64) - _judge(rng, baseline, world)
    return true_d, seen_d


@lru_cache(maxsize=32)
def _draw_counts(n_families: int, n_resamples: int, seed: int) -> np.ndarray:
    """How often each family is drawn per resample, with the draws of `cluster_bootstrap`."""
    rng = np.random.default_rng(seed)
    return np.array(
        [
            np.bincount(rng.integers(0, n_families, size=n_families), minlength=n_families)
            for _ in range(n_resamples)
        ],
        dtype=np.float64,
    )


def bootstrap_intervals(
    diffs: np.ndarray, *, n_resamples: int = 2000, seed: int = 20261203
) -> tuple[np.ndarray, np.ndarray]:
    """95% CI per simulated run; the same numbers as `non_inferiority`, computed in bulk."""
    _, n_families, family_size = diffs.shape
    sums = diffs.sum(axis=2).astype(np.float64)
    means = sums @ _draw_counts(n_families, n_resamples, seed).T / (n_families * family_size)
    low, high = np.percentile(means, [2.5, 97.5], axis=1)
    return low, high


def decision_rates(low: np.ndarray, high: np.ndarray, epsilon: float = EPSILON) -> dict[str, float]:
    """Share of simulated runs that end in each decision."""
    decisions = [classify(lo, hi, epsilon) for lo, hi in zip(low, high, strict=True)]
    return {d.value: decisions.count(d) / len(decisions) for d in GateDecision}


def extra_major_share(
    diffs: np.ndarray, major_share: float, rng: np.random.Generator
) -> np.ndarray:
    """Per run: does the candidate show more major failures than the baseline?

    Each case is of the major kind with probability `major_share`; any failure on it is then a
    major failure. This is release rule 3 with max_major_regression = 0.
    """
    major = rng.random(diffs.shape) < major_share
    return (diffs * major).sum(axis=(1, 2)) < 0


def zero_failure_upper_bound(n: int, alpha: float = 0.05) -> float:
    """Exact (Clopper-Pearson) upper limit of the failure rate after 0 failures in n cases."""
    if n < 1:
        raise ValueError("n must be positive")
    return 1 - (alpha / 2) ** (1 / n)
