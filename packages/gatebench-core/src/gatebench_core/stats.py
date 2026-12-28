"""The three statistical tools of the gate. Standard library only."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Hashable, Sequence
from functools import lru_cache


def _t_central(t: float, df: int) -> float:
    """P(|T| <= t) for whole degrees of freedom (Abramowitz and Stegun 26.7.3 and 26.7.4)."""
    theta = math.atan(t / math.sqrt(df))
    cos2 = math.cos(theta) ** 2
    odd = df % 2
    term = math.cos(theta) if odd else 1.0
    total = 0.0
    for k in range(2 + odd, df + 1, 2):  # the powers of cos run up to df - 2
        total += term
        term *= cos2 * (k - 1) / k
    total *= math.sin(theta)
    return 2 / math.pi * (theta + total) if odd else total


@lru_cache(maxsize=256)
def t_quantile_95(df: int) -> float:
    """Half-width factor of a two-sided 95% t interval."""
    if df < 1:
        raise ValueError("df must be at least 1")
    low, high = 1.0, 13.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if _t_central(middle, df) < 0.95 else (low, middle)
    return high


def cluster_interval(
    values: Sequence[float], families: Sequence[Hashable]
) -> tuple[float, float, float]:
    """Mean and 95% interval when scenarios of one family may behave alike.

    The spread is taken between families, not between scenarios. With one family it is unknown,
    so the interval is unbounded.
    """
    n = len(values)
    mean = math.fsum(values) / n
    residuals: dict[Hashable, float] = defaultdict(float)
    for value, family in zip(values, families, strict=True):
        residuals[family] += value - mean
    g = len(residuals)
    if g < 2:
        return mean, -math.inf, math.inf
    error = math.sqrt(g / (g - 1) * math.fsum(r * r for r in residuals.values())) / n
    half = t_quantile_95(g - 1) * error
    return mean, mean - half, mean + half


def sign_test(gained: int, lost: int) -> float:
    """One-sided exact p-value: how likely are at least `gained` of all changes by a coin flip?"""
    n = gained + lost
    return sum(math.comb(n, k) for k in range(gained, n + 1)) / 2**n


def zero_failure_limit(n: int) -> float:
    """Upper 95% limit of a failure rate after 0 failures in n independent replies."""
    return 1 - 0.025 ** (1 / n)
