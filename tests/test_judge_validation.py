"""Track A test analysis on hand-made items (MOCK data, no network, no test split)."""

import pytest

from gatebench import judge_validation as V
from gatebench.baselines import ItemRecord

N = 200  # bootstrap resamples; enough for these exact cases


def rec(q, label, *, votes=None, models=("claude-v1", "gpt-4"), lens=(10, 20)):
    return ItemRecord((q, *models, 1), label, tuple(votes or [label]), *lens)


def test_missing_vote_is_a_miss():
    r = V.effective_agreement([rec(1, "FIRST"), rec(2, "TIE")], ["FIRST", None], N)
    assert (r["numerator"], r["denominator"], r["point"]) == (1, 2, 0.5)


def test_paired_difference_counts_and_sign():
    records = [rec(q, "FIRST") for q in range(4)]
    d = V.paired_difference(
        records, ["FIRST"] * 3 + [None], ["FIRST", "SECOND", "SECOND", "FIRST"], N
    )
    assert (d["only_first_right"], d["only_second_right"]) == (2, 1)
    assert d["effective_agreement"]["point"] == pytest.approx(0.25)


def test_drop_ties_removes_item_from_both_systems_but_keeps_missing_votes():
    records = [rec(1, "TIE"), rec(2, "FIRST"), rec(3, "FIRST"), rec(4, "FIRST")]
    d = V.paired_difference(
        records,
        ["TIE", "TIE", None, "FIRST"],
        ["TIE", "FIRST", "FIRST", "FIRST"],
        N,
        drop_ties=True,
    )
    assert d["items"] == 2  # items 3 and 4
    assert d["effective_agreement"]["point"] == pytest.approx(-0.5)


@pytest.mark.parametrize(
    ("ci95", "text"),
    [
        ([-0.1, 0.1], "no detectable difference"),
        ([0.0, 0.1], "no detectable difference"),
        ([0.01, 0.1], "higher"),
        ([-0.1, -0.01], "lower"),
        ([None, None], "undefined"),
    ],
)
def test_verdict_wording(ci95, text):
    assert V.verdict(ci95) == text


def test_conclusion_that_changes_with_the_rule_is_not_robust():
    records = [rec(q, "TIE") for q in range(10)]
    judge = {"primary": [None] * 10, "sensitivity1": ["TIE"] * 10}
    other = dict.fromkeys(("primary", "sensitivity1"), ["FIRST"] * 10)
    c = V.compare_all_rules(records, judge, other, N)
    assert c["primary"]["conclusion"] == "no detectable difference"
    assert c["sensitivity1"]["conclusion"] == "higher"
    assert c["sensitivity2"]["conclusion"] == "undefined"  # every human label is TIE
    assert not c["robust"]


def test_position_bias_of_a_judge_that_always_picks_slot_a():
    b = V.position_bias([rec(1, "FIRST"), rec(2, "FIRST")], [("A", "A"), ("A", None)], N)
    assert (b["swap_consistency"]["numerator"], b["swap_consistency"]["denominator"]) == (0, 1)
    assert b["first_slot_preference"]["point"] == 1.0


def test_verbosity_uses_the_same_items_for_both():
    records = [rec(1, "SECOND"), rec(2, "FIRST"), rec(3, "TIE"), rec(4, "FIRST", lens=(5, 5))]
    v = V.verbosity(records, ["SECOND", "SECOND", "FIRST", "FIRST"])
    assert v == {"items": 2, "judge": 2, "human": 1}


def test_single_vote_comparison_weights_each_item_once():
    records = [
        rec(1, "FIRST", votes=["FIRST", "FIRST", "SECOND"]),  # pairs: 1 of 3 agree
        rec(2, "TIE", votes=["TIE", "TIE"]),
        rec(3, "FIRST"),  # one vote: left out
        rec(4, "FIRST", votes=["FIRST", "FIRST"]),  # no judge vote: left out
    ]
    s = V.single_vote_comparison(records, ["FIRST", "FIRST", "FIRST", None], N)
    assert s["items"] == 2
    assert s["agreement"]["human_human"]["point"] == pytest.approx((1 / 3 + 1) / 2)
    assert s["agreement"]["judge_human"]["point"] == pytest.approx((2 / 3 + 0) / 2)
    assert s["agreement"]["difference"]["point"] == pytest.approx(-1 / 3)


def test_family_gap_skips_items_with_two_or_no_family_answers():
    records = [
        rec(1, "FIRST"),  # humans: claude wins; judge: gpt wins
        rec(2, "TIE"),
        rec(3, "FIRST", models=("gpt-3.5-turbo", "gpt-4")),
        rec(4, "FIRST", models=("alpaca-13b", "claude-v1")),
    ]
    g = V.family_gap(records, ["SECOND", "TIE", "FIRST", "FIRST"], "gpt-", N)
    assert g["items"] == 2
    assert (g["judge_win_rate"], g["human_win_rate"]) == (0.75, 0.25)
    assert g["gap"]["point"] == pytest.approx(0.5)


def test_draw_is_fixed_prefers_votes_and_fills_with_missing_ones():
    records = [rec(q, "FIRST") for q in range(10)]
    pred = ["SECOND"] * 4 + [None] * 3 + ["FIRST"] * 3
    drawn = V.draw_disagreements(records, pred, n=6)
    assert drawn == V.draw_disagreements(records, pred, n=6)
    assert set(drawn[:4]) == {0, 1, 2, 3} and set(drawn[4:]) < {4, 5, 6} and len(drawn) == 6
    assert len(V.draw_disagreements(records, pred, n=2)) == 2
