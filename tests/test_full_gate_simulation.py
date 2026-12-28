"""The simulated worlds must have the rates they claim (SIMULATED data, few runs)."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import full_gate_simulation as sim
from full_gate_simulation import World


def shares(world, runs=3000):
    """Observed share of each severity level per version."""
    rng = np.random.default_rng(1)
    pairs = [sim.draw(world, rng) for _ in range(runs)]
    return [
        np.bincount(np.concatenate([p[side].ravel() for p in pairs]), minlength=4)
        / (runs * world.cases)
        for side in (0, 1)
    ]


@pytest.mark.parametrize("icc", [0.0, 0.3])
def test_rates_and_drop_are_the_chosen_ones(icc):
    old, new = shares(World(fail=0.05, icc=icc, drop=0.10, drop_major=0.5))
    assert old[0] == pytest.approx(0.95, abs=0.005)
    assert old[0] - new[0] == pytest.approx(0.10, abs=0.005)
    assert new[2] - old[2] == pytest.approx(0.05, abs=0.005)
    assert old[3] == new[3] == 0


def test_whole_families_break_and_critical_rates():
    old, new = shares(World(fail=0, drop=0.10, drop_kind="families"), runs=5)
    assert old[0] == 1 and new[0] == 0.9
    old, new = shares(World(critical_both=0.01, critical_new=0.02))
    assert (old[3], new[3]) == (pytest.approx(0.01, abs=0.002), pytest.approx(0.03, abs=0.002))


def test_check_errors_change_only_what_is_seen():
    old, _ = shares(World(fail=0.0, false_alarm=0.02))
    assert old[0] == pytest.approx(0.98, abs=0.002)
    old, _ = shares(World(fail=0.0, critical_both=0.10, miss=0.5))
    assert old[3] == pytest.approx(0.05, abs=0.003)


def test_truth_and_errors_are_kept_apart():
    share = dict.fromkeys(sim.simulate(World(), runs=1), 0.5)
    unsafe = World(critical_both=0.01)  # unchanged, but not healthy
    assert not unsafe.good_quality and unsafe.change == "unchanged"
    assert sim.errors(unsafe, share)["false failure"] is None
    assert sim.errors(unsafe, share)["false pass"] == 0.5
    assert sim.errors(unsafe, share)["false WORSE"] == 0.5
    assert sim.errors(World(), share)["false failure"] == 0.5
    assert sim.errors(World(), share)["false pass"] is None
    small = World(fail=0.0, drop=0.05)  # grey zone: still good, no error is counted
    assert small.good_quality and small.change == "grey"
    assert set(sim.errors(small, share).values()) == {None, 0.5}
    assert World(fail=0.10).good_quality and not World(fail=0.10, drop=0.05).good_quality


def test_simulation_uses_the_real_gate_and_is_repeatable():
    faultless = sim.simulate(World(fail=0.0), runs=3)
    assert faultless["decision:PASS"] == 1
    always = sim.simulate(World(critical_both=1.0), runs=3)
    assert always["decision:FAIL"] == always["regression:NOT_WORSE"] == 1
    world = replace(World(), fail=0.05)
    assert sim.simulate(world, runs=20) == sim.simulate(world, runs=20)
