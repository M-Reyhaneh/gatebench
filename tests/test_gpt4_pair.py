"""Published GPT-4 judgments as a second judge. Synthetic rows only."""

import pytest

from gatebench.data.gpt4_pair import INCONSISTENT, missing_items, subset_verdicts
from gatebench.data.mtbench import IngestionError
from gatebench.evaluation import SealedSplitError
from gatebench.split import parse_item_id


def rows_for(item_ids, winner="model_a", reverse=False):
    rows = []
    for iid in item_ids:
        q, first, second, turn = parse_item_id(iid)
        a, b = (second, first) if reverse else (first, second)
        rows.append({"question_id": q, "model_a": a, "model_b": b, "turn": turn, "winner": winner})
    return rows


@pytest.mark.parametrize(
    ("winner", "reverse", "expected"),
    [
        ("model_a", False, "FIRST"),
        ("model_a", True, "SECOND"),
        ("model_b", True, "FIRST"),
        ("tie", True, "TIE"),
        (INCONSISTENT, False, None),
    ],
)
def test_labels_are_canonical_and_inconsistent_is_no_vote(synthetic, winner, reverse, expected):
    _, manifest = synthetic
    ids = manifest["subsets"]["dev_eval"]
    got = subset_verdicts(rows_for(ids, winner, reverse), manifest, "dev_eval")
    assert got == dict.fromkeys(ids, expected)


def test_test_subset_is_sealed(synthetic):
    _, manifest = synthetic
    rows = rows_for(manifest["subsets"]["test_primary"])
    with pytest.raises(SealedSplitError):
        subset_verdicts(rows, manifest, "test_primary")


@pytest.mark.parametrize("change", ["missing", "duplicate", "unknown_winner"])
def test_bad_files_are_rejected(synthetic, change):
    _, manifest = synthetic
    rows = rows_for(manifest["subsets"]["smoke"])
    if change == "missing":
        rows = rows[1:]
    elif change == "duplicate":
        rows.append(rows[0])
    else:
        rows[0]["winner"] = "error"
    with pytest.raises(IngestionError):
        subset_verdicts(rows, manifest, "smoke")


def test_missing_items_needs_identities_only(synthetic):
    _, manifest = synthetic
    ids = manifest["subsets"]["test_primary"]
    rows = [{k: v for k, v in r.items() if k != "winner"} for r in rows_for(ids[1:])]
    assert missing_items(rows, ids) == [ids[0]]
