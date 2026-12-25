"""Gate simulation: the injected rates come out, and the bulk CI equals the real rule."""

from __future__ import annotations

import numpy as np
import pytest

from gatebench.gate_simulation import (
    World,
    bootstrap_intervals,
    decision_rates,
    extra_major_share,
    simulate_diffs,
    zero_failure_upper_bound,
)
from gatebench.noninferiority import non_inferiority

SIMPLE = World("simple", 1, 0.0, 1.0, 0.0, 0.0, 0.0)
NOISY = World("noisy", 5, 0.3, 0.9, 0.3, 0.05, 0.20)


def _rng() -> np.random.Generator:
    return np.random.default_rng(7)


@pytest.mark.parametrize("world", [SIMPLE, NOISY])
@pytest.mark.parametrize("drop", [0.0, 0.1, 0.3])
def test_true_drop_matches_the_injected_drop(world, drop):
    true_d, _ = simulate_diffs(world, drop, 50, 4000, _rng())
    assert true_d.mean() == pytest.approx(-drop, abs=0.01)


def test_judge_errors_shrink_the_visible_drop():
    _, seen = simulate_diffs(NOISY, 0.2, 50, 4000, _rng())
    assert seen.mean() == pytest.approx(-0.2 * (1 - 0.05 - 0.20), abs=0.01)


def test_perfect_judge_sees_the_truth():
    true_d, seen = simulate_diffs(SIMPLE, 0.2, 25, 50, _rng())
    assert (true_d == seen).all()


def test_icc_makes_family_totals_more_variable():
    independent = World("a", 5, 0.0, 1.0, 0.0, 0.0, 0.0)
    clustered = World("b", 5, 0.5, 1.0, 0.0, 0.0, 0.0)
    spread = [
        simulate_diffs(w, 0.2, 50, 3000, _rng())[0].sum(axis=2).var()
        for w in (independent, clustered)
    ]
    # variance of a family total grows by the design effect 1 + (m - 1) * icc = 3
    assert spread[1] / spread[0] == pytest.approx(3.0, rel=0.1)


@pytest.mark.parametrize("world", [SIMPLE, NOISY])
def test_bulk_intervals_equal_the_gate_rule(world):
    _, seen = simulate_diffs(world, 0.1, 60, 5, _rng())
    low, high = bootstrap_intervals(seen, n_resamples=300)
    # zero-padded: cluster_bootstrap sorts families by repr
    families = [f"{i // world.family_size:03d}" for i in range(60)]
    for run, lo, hi in zip(seen, low, high, strict=True):
        rule = non_inferiority(run.ravel().tolist(), families, n_resamples=300)
        assert (lo, hi) == pytest.approx((rule.low, rule.high), abs=1e-12)


def test_decision_rates_sum_to_one():
    rates = decision_rates(np.array([0.0, -0.2, -0.3]), np.array([0.0, 0.0, -0.2]))
    assert rates == {"PASS": 1 / 3, "FAIL": 1 / 3, "ESCALATE": 1 / 3}


def test_extra_major_rule_fires_on_any_net_extra_failure():
    diffs = np.array([[[-1, 0]], [[0, 0]], [[-1, 1]], [[1, 0]]])
    assert extra_major_share(diffs, 1.0, _rng()).tolist() == [True, False, False, False]
    assert not extra_major_share(diffs, 0.0, _rng()).any()


def test_zero_failure_upper_bound():
    assert zero_failure_upper_bound(25) == pytest.approx(0.1372, abs=1e-4)
    assert (1 - zero_failure_upper_bound(60)) ** 60 == pytest.approx(0.025)


def test_impossible_settings_are_rejected():
    with pytest.raises(ValueError):
        simulate_diffs(NOISY, 0.95, 50, 1, _rng())
    with pytest.raises(ValueError):
        simulate_diffs(NOISY, 0.1, 52, 1, _rng())
