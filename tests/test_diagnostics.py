"""Exploratory diagnostics on hand-made items (MOCK data, no network, no test split)."""

import pytest

from gatebench import diagnostics as D
from gatebench.baselines import ItemRecord

N = 200


def rec(q, label):
    return ItemRecord((q, "claude-v1", "gpt-4", 1), label, (label,), 10, 20)


def test_confusion_keeps_abstention_reasons_apart():
    pairs = [("FIRST", "FIRST"), ("FIRST", "SECOND"), (None, "TIE")]
    assert [D.abstention_reason(p) for p in pairs] == ["", "ORDER_DISAGREEMENT", "INVALID"]
    records = [rec(1, "FIRST"), rec(2, "TIE"), rec(3, "TIE")]
    cm = D.confusion_with_abstentions(records, ["FIRST", "ORDER_DISAGREEMENT", "INVALID"])
    assert cm["FIRST"]["FIRST"] == 1
    assert (cm["TIE"]["ORDER_DISAGREEMENT"], cm["TIE"]["INVALID"], cm["TIE"]["TIE"]) == (1, 1, 0)


def test_tie_recall_counts_missing_votes_as_not_found():
    records = [rec(q, lab) for q, lab in enumerate(["TIE", "TIE", "TIE", "FIRST"])]
    t = D.tie_scores(records, ["TIE", None, "FIRST", "TIE"], N)
    assert (t["precision"]["numerator"], t["precision"]["denominator"]) == (1, 2)
    assert (t["recall"]["numerator"], t["recall"]["denominator"]) == (1, 3)


def test_no_interval_with_few_questions():
    few = D.ratio([1, 1, 2], [True, False, True], [True] * 3, N)
    assert few["point"] == pytest.approx(2 / 3)
    assert few["ci95"] == [None, None]


def test_selective_escalates_disagreements_and_invalid_outputs():
    records = [rec(q, "FIRST") for q in range(4)]
    pairs = [("FIRST", "FIRST"), ("SECOND", "SECOND"), ("SECOND", "FIRST"), (None, "FIRST")]
    s = D.selective(records, pairs, ["FIRST"] * 4, N)
    assert (s["coverage"]["numerator"], s["escalation_rate"]["numerator"]) == (2, 2)
    assert s["selective_risk"]["point"] == pytest.approx(1 / 2)
    assert s["single_order_risk"]["point"] == pytest.approx(2 / 3)
    assert s["risk_drop"]["point"] == pytest.approx(2 / 3 - 1 / 2)
    assert s["other_risk_on_kept"]["numerator"] == 0
    assert s["order_disagreements"]["order2_right"]["numerator"] == 1


def test_human_human_weights_items_equally_and_skips_single_votes():
    votes = [["TIE"], ["FIRST", "FIRST"], ["FIRST", "SECOND", "SECOND"]]
    h = D.human_human(votes, [1, 2, 3], N)
    assert h["items"] == 2
    assert h["point"] == pytest.approx((1 + 1 / 3) / 2)
