"""Split and subset tests: question-level leakage, determinism, nesting, tamper detection."""

import json
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

from gatebench import split
from gatebench.data.mtbench import CanonicalLabel, eligible_items, normalize
from gatebench.split import (
    SplitError,
    build_manifest,
    build_subsets,
    item_id,
    parse_item_id,
    split_questions,
    verify_manifest,
)

CATS = [
    "writing",
    "roleplay",
    "reasoning",
    "math",
    "coding",
    "extraction",
    "stem",
    "humanities",
]
CATEGORIES = {81 + 10 * i + j: cat for i, cat in enumerate(CATS) for j in range(10)}
MODELS = ["m1", "m2", "m3", "m4", "m5", "m6"]
ALL_ITEMS = [(q, a, b, t) for q in CATEGORIES for (a, b) in combinations(MODELS, 2) for t in (1, 2)]
INPUTS = {"mtbench_human": "x" * 64, "categories": "y" * 64}


def qids(keys):
    return {k[0] for k in keys}


# ----------------------------------------------------------------- question split


def test_split_is_disjoint_complete_and_stratified():
    s = split_questions(CATEGORIES)
    assert not set(s["dev"]) & set(s["test"])
    assert sorted(s["dev"] + s["test"]) == sorted(CATEGORIES)
    assert Counter(CATEGORIES[q] for q in s["dev"]) == {c: 4 for c in CATS}
    assert Counter(CATEGORIES[q] for q in s["test"]) == {c: 6 for c in CATS}


def test_split_is_deterministic_and_seed_sensitive():
    assert split_questions(CATEGORIES) == split_questions(CATEGORIES)
    assert split_questions(CATEGORIES, seed=1) != split_questions(CATEGORIES)


def test_split_independent_of_input_order():
    reversed_cats = dict(reversed(list(CATEGORIES.items())))
    assert split_questions(reversed_cats) == split_questions(CATEGORIES)


# ----------------------------------------------------------------- subsets


@pytest.fixture(scope="module")
def built():
    s = split_questions(CATEGORIES)
    return s, build_subsets(ALL_ITEMS, s)


def test_subset_sizes(built):
    _, sub = built
    assert {k: len(v) for k, v in sub.items()} == {
        "smoke": 5,
        "dev_eval": 64,
        "repeatability": 20,
        "test_primary": 192,
        "test_extension": 288,
    }
    assert Counter(k[3] for k in sub["smoke"]) == {1: 3, 2: 2}
    assert Counter(k[3] for k in sub["repeatability"]) == {1: 10, 2: 10}


def test_no_question_level_leakage(built):
    s, sub = built
    dev, test = set(s["dev"]), set(s["test"])
    for name in ("smoke", "dev_eval", "repeatability"):
        assert qids(sub[name]) <= dev, name
    for name in ("test_primary", "test_extension"):
        assert qids(sub[name]) <= test, name
    dev_side = qids(sub["dev_eval"]) | qids(sub["smoke"]) | qids(sub["repeatability"])
    assert not dev_side & qids(sub["test_extension"])


def test_balanced_per_question_turn(built):
    s, sub = built
    assert Counter((k[0], k[3]) for k in sub["dev_eval"]) == {
        (q, t): 1 for q in s["dev"] for t in (1, 2)
    }
    assert Counter((k[0], k[3]) for k in sub["test_primary"]) == {
        (q, t): 2 for q in s["test"] for t in (1, 2)
    }


def test_subsets_are_nested(built):
    _, sub = built
    assert set(sub["test_primary"]) < set(sub["test_extension"])
    assert set(sub["smoke"]) <= set(sub["dev_eval"])
    assert set(sub["repeatability"]) <= set(sub["dev_eval"])


def test_only_eligible_items_sampled():
    s = split_questions(CATEGORIES)
    excluded = {k for k in ALL_ITEMS if k[1] == "m1"}
    sub = build_subsets([k for k in ALL_ITEMS if k not in excluded], s)
    assert all(not set(v) & excluded for v in sub.values())


def test_insufficient_items_raise():
    s = split_questions(CATEGORIES)
    q = s["test"][0]
    thin = [k for k in ALL_ITEMS if not (k[0] == q and k[3] == 2)] + [(q, "m1", "m2", 2)]
    with pytest.raises(SplitError, match=f"question {q} turn 2"):
        build_subsets(thin, s)


# ----------------------------------------------------------------- manifest


def test_item_id_round_trip():
    key = (101, "claude-v1", "gpt-3.5-turbo", 2)
    assert parse_item_id(item_id(key)) == key


def test_manifest_verifies_and_contains_no_labels():
    m = build_manifest(CATEGORIES, ALL_ITEMS, inputs=INPUTS)
    verify_manifest(m)
    text = json.dumps(m)
    for label in ("FIRST", "SECOND", "TIE", "model_a", "model_b"):
        assert label not in text


def test_manifest_tamper_detected():
    m = build_manifest(CATEGORIES, ALL_ITEMS, inputs=INPUTS)
    m["seed"] = 1
    with pytest.raises(SplitError, match="hash mismatch"):
        verify_manifest(m)


def test_manifest_leak_detected_even_with_recomputed_hash():
    m = build_manifest(CATEGORIES, ALL_ITEMS, inputs=INPUTS)
    m["subsets"]["dev_eval"].append(m["subsets"]["test_primary"][0])
    body = {k: v for k, v in m.items() if k != "manifest_sha256"}
    m["manifest_sha256"] = split.content_hash(body)
    with pytest.raises(SplitError, match="leaks"):
        verify_manifest(m)


# ----------------------------------------------------------------- eligibility + dedupe


def _row(judge, winner):
    conv = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}]
    return {
        "question_id": 81,
        "model_a": "m1",
        "model_b": "m2",
        "winner": winner,
        "judge": judge,
        "turn": 1,
        "conversation_a": conv,
        "conversation_b": [{"role": "user", "content": "q"}, {"role": "assistant", "content": "b"}],
    }


def test_duplicate_vote_counted_once_changes_majority():
    # Without dedupe: TIE, TIE, FIRST -> TIE. With dedupe (D4): TIE, FIRST -> no majority.
    votes = normalize([_row("j1", "tie"), _row("j1", "tie"), _row("j2", "model_a")])
    assert eligible_items(votes) == {}
    votes = normalize([_row("j1", "tie"), _row("j1", "tie"), _row("j2", "tie")])
    assert eligible_items(votes) == {(81, "m1", "m2", 1): CanonicalLabel.TIE}


# ----------------------------------------------------------------- committed manifest


def test_committed_split_manifest_is_valid():
    path = Path(__file__).resolve().parents[1] / "data" / "manifests" / "mtbench_split.json"
    m = json.loads(path.read_text(encoding="utf-8"))
    verify_manifest(m)
    assert m["seed"] == split.SPLIT_SEED
    assert m["counts"]["dev_questions"] == 32
    assert m["counts"]["test_questions"] == 48
    assert m["counts"]["test_primary"] == 192
