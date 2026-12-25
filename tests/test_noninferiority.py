"""Non-inferiority rule: boundaries, clustering and the zero-width interval."""

from __future__ import annotations

import pytest

from gatebench.noninferiority import classify, non_inferiority
from gatebench.support_contracts import GateDecision


@pytest.mark.parametrize(
    ("low", "high", "expected"),
    [
        (-0.05, 0.02, GateDecision.PASS),
        (-0.10, 0.00, GateDecision.PASS),  # low exactly on -epsilon passes
        (-0.11, 0.00, GateDecision.ESCALATE),
        (-0.30, -0.10, GateDecision.ESCALATE),  # high exactly on -epsilon does not fail
        (-0.30, -0.11, GateDecision.FAIL),
    ],
)
def test_classify_boundaries(low, high, expected):
    assert classify(low, high, 0.10) is expected


def test_classify_ignores_float_noise_on_the_boundary():
    assert classify(-(0.1 + 1e-15), 0.0, 0.10) is GateDecision.PASS


def test_classify_rejects_bad_input():
    with pytest.raises(ValueError):
        classify(0.1, 0.0)
    with pytest.raises(ValueError):
        classify(-0.1, 0.0, 0.0)


def test_clear_regression_fails():
    result = non_inferiority([-1] * 30 + [0] * 30, range(60))
    assert result.decision is GateDecision.FAIL
    assert result.mean_diff == -0.5


def test_one_break_in_25_escalates():
    result = non_inferiority([-1] + [0] * 24, range(25))
    assert result.decision is GateDecision.ESCALATE


def test_clustered_breaks_widen_the_interval():
    diffs = [-1] * 5 + [0] * 55
    independent = non_inferiority(diffs, range(60))
    clustered = non_inferiority(diffs, [i // 5 for i in range(60)])
    assert clustered.n_families == 12
    assert clustered.low < independent.low


@pytest.mark.parametrize("n", [1, 5, 100])
def test_no_breakage_gives_zero_width_and_pass_at_any_n(n):
    """Known weakness (protocol section 8): the rule is certain even with one case."""
    result = non_inferiority([0] * n, range(n))
    assert (result.low, result.high) == (0.0, 0.0)
    assert result.zero_width
    assert result.decision is GateDecision.PASS


def test_input_validation():
    with pytest.raises(ValueError):
        non_inferiority([0, 2], [1, 2])
    with pytest.raises(ValueError):
        non_inferiority([0, 0], [1])
    with pytest.raises(ValueError):
        non_inferiority([], [])
