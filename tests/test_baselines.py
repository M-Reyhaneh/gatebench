"""Baseline, record-building and evaluation tests (synthetic data only)."""

from dataclasses import replace
from itertools import combinations

import pytest

from gatebench.baseline_report import run_dev_baselines
from gatebench.baselines import (
    BASELINES,
    ItemRecord,
    fit_b0,
    fit_b1,
    fit_b2,
    leave_one_question_out,
    length_rule,
    predict_b2,
)
from gatebench.data.mtbench import item_conversations, judged_answer, normalize
from gatebench.evaluation import SealedSplitError, build_records, evaluate_predictions
from gatebench.split import build_manifest

F, S, T = "FIRST", "SECOND", "TIE"


def rec(q, a, b, label, len_first=100, len_second=100, turn=1, votes=None):
    return ItemRecord(
        key=(q, a, b, turn),
        label=label,
        votes=tuple(votes or [label]),
        len_first=len_first,
        len_second=len_second,
    )


# ----------------------------------------------------------------- B0


def test_b0_majority_and_deterministic_tie_break():
    assert fit_b0([rec(1, "a", "b", S), rec(2, "a", "b", S), rec(3, "a", "b", F)])["label"] == S
    assert fit_b0([rec(1, "a", "b", T), rec(2, "a", "b", S)])["label"] == S  # LABELS order


# ----------------------------------------------------------------- B1


@pytest.mark.parametrize(
    ("lf", "ls", "ratio", "expected"),
    [
        (100, 100, 1.0, T),
        (120, 100, 1.2, T),  # ratio exactly r -> TIE (<=)
        (121, 100, 1.2, F),
        (100, 121, 1.2, S),
        (0, 5, 1.5, S),  # zero length clamped to 1
    ],
)
def test_length_rule(lf, ls, ratio, expected):
    assert length_rule(lf, ls, ratio) == expected


def test_b1_selects_smallest_ratio_with_best_macro_f1():
    train = [
        rec(1, "a", "b", F, 200, 100),
        rec(2, "a", "b", S, 100, 300),
        rec(3, "a", "b", T, 100, 105),
        rec(4, "a", "b", T, 100, 110),
    ]
    # r = 1.0 -> no TIE predicted (macro-F1 4/9); first r labelling both ties correctly is 1.1;
    # r >= 2.0 would turn item 1 into a TIE.
    params = fit_b1(train)
    assert params["ratio"] == 1.1
    assert params["train_macro_f1"] == 1.0


# ----------------------------------------------------------------- B2


def test_b2_strengths_and_predictions():
    train = [rec(1, "m1", "m2", F), rec(2, "m1", "m3", T), rec(3, "m2", "m3", S)]
    p = fit_b2(train)
    # m1: (1 + 0.5)/2, m2: 0/2, m3: (0.5 + 1)/2
    assert p["strength"] == {"m1": 0.75, "m2": 0.0, "m3": 0.75}
    assert predict_b2(p, rec(9, "m1", "m2", F)) == F
    assert predict_b2(p, rec(9, "m2", "m3", F)) == S
    assert predict_b2(p, rec(9, "m1", "m3", F)) == T  # equal strength
    assert predict_b2(p, rec(9, "m1", "zz", F)) == T  # unseen model


# ----------------------------------------------------------------- LOQO leakage


def _toy_pool():
    models = ["m1", "m2", "m3", "m4"]
    labels = [F, S, T]
    return [
        rec(q, a, b, labels[(q + i) % 3], 100 + 10 * i, 100 + 7 * q)
        for q in range(1, 9)
        for i, (a, b) in enumerate(combinations(models, 2))
    ]


@pytest.mark.parametrize("name", list(BASELINES))
def test_loqo_prediction_ignores_own_question_labels(name):
    fitter, predictor = BASELINES[name]
    pool = _toy_pool()
    flipped = [
        replace(r, label={F: S, S: T, T: F}[r.label]) if r.question_id == 3 else r for r in pool
    ]
    a = leave_one_question_out(pool, fitter, predictor)
    b = leave_one_question_out(flipped, fitter, predictor)
    q3 = [i for i, r in enumerate(pool) if r.question_id == 3]
    assert [a[i] for i in q3] == [b[i] for i in q3]


# ----------------------------------------------------------------- records from votes

CATS = ["writing", "roleplay", "reasoning", "math", "coding", "extraction", "stem", "humanities"]
CATEGORIES = {81 + 10 * i + j: c for i, c in enumerate(CATS) for j in range(10)}
MODELS4 = ["m1", "m2", "m3", "m4"]


def _conv(q, model):
    return [
        {"role": "user", "content": f"q{q} t1"},
        {"role": "assistant", "content": f"{model} t1 " + "x" * len(model)},
        {"role": "user", "content": f"q{q} t2"},
        {"role": "assistant", "content": f"{model} turn-two answer"},
    ]


def _votes():
    rows = []
    for q in CATEGORIES:
        for a, b in combinations(MODELS4, 2):
            for turn in (1, 2):
                # present half the rows in reversed order to exercise the mapping
                x, y = (b, a) if (q + turn) % 2 else (a, b)
                rows.append(
                    {
                        "question_id": q,
                        "model_a": x,
                        "model_b": y,
                        "winner": "model_a",
                        "judge": "expert_1",
                        "turn": turn,
                        "conversation_a": _conv(q, x),
                        "conversation_b": _conv(q, y),
                    }
                )
    return normalize(rows)


@pytest.fixture(scope="module")
def votes_and_manifest():
    votes = _votes()
    keys = {v.item_key for v in votes}
    manifest = build_manifest(CATEGORIES, keys, inputs={"x": "0" * 64})
    return votes, manifest


def test_item_conversations_follow_canonical_order_for_reversed_rows():
    votes = normalize(
        [
            {
                "question_id": 81,
                "model_a": "m2",
                "model_b": "m1",
                "winner": "tie",
                "judge": "j",
                "turn": 2,
                "conversation_a": _conv(81, "m2"),
                "conversation_b": _conv(81, "m1"),
            }
        ]
    )
    first, second = item_conversations(votes)[(81, "m1", "m2", 2)]
    assert judged_answer(first, 2) == "m1 turn-two answer"
    assert judged_answer(second, 1).startswith("m2 t1")


def test_dev_records_exclude_test_and_test_is_sealed(votes_and_manifest):
    votes, manifest = votes_and_manifest
    pool = build_records(votes, manifest, scope="dev_pool")
    assert {r.question_id for r in pool} == set(manifest["questions"]["dev"])
    for scope in ("test_primary", "test_extension"):
        with pytest.raises(SealedSplitError):
            build_records(votes, manifest, scope=scope)
    unlocked = build_records(votes, manifest, scope="test_primary", allow_test=True)
    assert len(unlocked) == 192


def test_record_labels_follow_canonical_mapping(votes_and_manifest):
    votes, manifest = votes_and_manifest
    for r in build_records(votes, manifest, scope="dev_eval"):
        # winner is always the presented model_a; reversed rows (odd q+turn) favour SECOND
        q, _, _, turn = r.key
        assert r.label == (S if (q + turn) % 2 else F)
        assert r.len_first > 0 and r.len_second > 0


def test_evaluate_predictions_consistency():
    records = [rec(1, "a", "b", F, turn=1), rec(1, "a", "c", S, turn=2), rec(2, "b", "c", T)]
    out = evaluate_predictions(records, [F, None, F], n_resamples=50)
    assert out["coverage"]["value"] == pytest.approx(2 / 3, abs=1e-4)
    assert out["agreement"] == {"numerator": 1, "denominator": 2, "value": 0.5}
    assert out["effective_agreement"]["value"] == pytest.approx(1 / 3, abs=1e-4)
    assert out["agreement_by_turn"]["2"]["denominator"] == 0
    assert out["confusion_matrix"]["rows_human_cols_pred"] == [[1, 0, 0], [0, 0, 0], [1, 0, 0]]


def test_run_dev_baselines_end_to_end(votes_and_manifest):
    votes, manifest = votes_and_manifest
    pool = build_records(votes, manifest, scope="dev_pool")
    dev_eval = build_records(votes, manifest, scope="dev_eval")
    report = run_dev_baselines(pool, dev_eval, n_resamples=30)
    assert set(report["baselines"]) == set(BASELINES)
    for res in report["baselines"].values():
        assert res["dev_eval_loqo"]["n_items"] == 64
        assert res["dev_pool_loqo"]["coverage"]["value"] == 1.0
