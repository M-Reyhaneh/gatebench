"""Published GPT-4 pairwise judgments, used as a second judge (protocol v0.5).

One row per canonical item: the publishers already merged the two answer orders, so the verdict
for each order is not available. `tie (inconsistent)` is read as "the two orders disagreed" and
becomes None (no vote), like our own swap rule. That reading is an inference from the label name;
the dataset card does not define it.

These are model outputs. They are never ground truth.
"""

from __future__ import annotations

from collections.abc import Iterable

from gatebench.data.mtbench import IngestionError, ItemKey, to_canonical_label
from gatebench.evaluation import SealedSplitError
from gatebench.split import item_id, parse_item_id, split_of, verify_manifest

INCONSISTENT = "tie (inconsistent)"


def _key(row: dict) -> ItemKey:
    first, second = sorted((str(row["model_a"]), str(row["model_b"])))
    return (int(row["question_id"]), first, second, int(row["turn"]))


def missing_items(rows: Iterable[dict], item_ids: Iterable[str]) -> list[str]:
    """Item ids without a judgment. Reads identities only, so it is safe for test items."""
    have = {item_id(_key(r)) for r in rows}
    return sorted(set(item_ids) - have)


def subset_verdicts(
    rows: Iterable[dict], manifest: dict, subset: str, *, allow_test: bool = False
) -> dict[str, str | None]:
    """Canonical GPT-4 label per item of a manifest subset; None = the two orders disagreed.

    Test subsets are sealed unless explicitly unlocked, as for our own judge.
    """
    verify_manifest(manifest)
    wanted = {parse_item_id(i) for i in manifest["subsets"][subset]}
    if not allow_test and any(split_of(manifest, k[0]) == "test" for k in wanted):
        raise SealedSplitError(f"GPT-4 verdicts for {subset!r} are sealed until G7")
    out: dict[str, str | None] = {}
    for row in rows:
        key = _key(row)
        if key not in wanted:
            continue
        iid = item_id(key)
        if iid in out:
            raise IngestionError(f"duplicate GPT-4 judgment for {iid}")
        winner = str(row["winner"])
        if winner == INCONSISTENT:
            out[iid] = None
        else:
            reverse = str(row["model_a"]) > str(row["model_b"])
            out[iid] = to_canonical_label(winner, reversed_order=reverse).value
    if len(out) != len(wanted):
        raise IngestionError(f"{len(wanted) - len(out)} items of {subset!r} have no judgment")
    return out
