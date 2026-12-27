"""Helpers shared by the report scripts (no network, in-memory data)."""

import pytest

from gatebench import cli
from gatebench.stored_runs import canonical, ci, frac, load_calls, num, slots_by_item


def test_slots_keep_item_order_and_mark_missing_calls():
    calls = [
        {"item_id": "b", "order": 2, "outcome": {"preference": "A"}},
        {"item_id": "a", "order": 1, "outcome": {"preference": "TIE"}},
    ]
    assert slots_by_item(calls, ["a", "b"]) == [("TIE", None), (None, "A")]


def test_slot_a_is_the_second_model_in_order_2():
    assert [canonical("A", 1), canonical("A", 2)] == ["FIRST", "SECOND"]
    assert canonical(None, 1) is None


def test_undefined_numbers_are_said_not_imputed():
    assert num(None) == "undefined"
    assert ci({"point": None, "ci95": [None, None], "unreliable": True}) == "undefined"


def test_interval_format():
    b = {"point": 0.5, "ci95": [0.25, 0.75], "unreliable": False, "numerator": 1, "denominator": 2}
    assert ci(b, "+") == "+0.500 [+0.250, +0.750]"
    assert frac(b) == "1/2, 0.500 [0.250, 0.750]"


def test_a_run_without_calls_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "RUN_DB_PATH", tmp_path / "runs.sqlite")
    with pytest.raises(SystemExit, match="no stored calls"):
        load_calls("missing", max_attempts=1)
