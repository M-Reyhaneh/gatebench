"""Build split-scoped item records and evaluate predictions against human labels."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from gatebench import metrics as M
from gatebench.baselines import ItemRecord
from gatebench.data.mtbench import (
    HumanVote,
    eligible_items,
    item_conversations,
    item_votes,
    judged_answer,
)
from gatebench.split import parse_item_id, split_of, verify_manifest


class SealedSplitError(PermissionError):
    """Raised when test items are requested before the protocol is frozen."""


def build_records(
    votes: Sequence[HumanVote],
    manifest: dict,
    *,
    scope: str,
    allow_test: bool = False,
) -> list[ItemRecord]:
    """Records for `scope`: "dev_pool" (all eligible dev items) or a manifest subset name.

    Test scopes require `allow_test=True`, which only the frozen test run may pass.
    """
    verify_manifest(manifest)
    eligible = eligible_items(votes)
    if scope == "dev_pool":
        dev_q = set(manifest["questions"]["dev"])
        keys = sorted(k for k in eligible if k[0] in dev_q)
    elif scope in manifest["subsets"]:
        keys = sorted(parse_item_id(i) for i in manifest["subsets"][scope])
    else:
        raise ValueError(f"unknown scope {scope!r}")
    if not allow_test and any(split_of(manifest, k[0]) == "test" for k in keys):
        raise SealedSplitError(f"scope {scope!r} touches sealed test questions")
    grouped = item_votes(votes)
    convs = item_conversations(votes)
    records = []
    for key in keys:
        if key not in eligible:
            raise ValueError(f"item {key} is not eligible (no unique majority)")
        conv_first, conv_second = convs[key]
        turn = key[3]
        records.append(
            ItemRecord(
                key=key,
                label=eligible[key].value,
                votes=tuple(v.value for v in grouped[key]),
                len_first=len(judged_answer(conv_first, turn)),
                len_second=len(judged_answer(conv_second, turn)),
            )
        )
    return records


def _ratio(r: M.Ratio) -> dict:
    v = r.value
    return {
        "numerator": r.numerator,
        "denominator": r.denominator,
        "value": None if v is None else round(v, 4),
    }


def _boot(res: M.BootstrapResult) -> dict:
    def rnd(x):
        return None if x is None else round(x, 4)

    return {
        "point": rnd(res.point),
        "ci95": [rnd(res.low), rnd(res.high)],
        "n_resamples": res.n_resamples,
        "n_undefined": res.n_undefined,
        "unreliable": res.unreliable,
    }


def evaluate_predictions(
    records: Sequence[ItemRecord],
    y_pred: Sequence[str | None],
    *,
    n_resamples: int = 2000,
    seed: int = 20261203,
) -> dict:
    """All protocol section-7 metrics that apply to a single prediction per item."""
    if len(records) != len(y_pred):
        raise ValueError("records and predictions differ in length")
    y_true = [r.label for r in records]
    clusters = [r.question_id for r in records]
    cm = M.confusion_matrix(y_true, y_pred)

    def sub(idx: np.ndarray):
        return [y_true[i] for i in idx], [y_pred[i] for i in idx]

    def agree_stat(idx):
        return M.agreement(*sub(idx)).value

    def kappa_stat(idx):
        return M.cohen_kappa(M.confusion_matrix(*sub(idx)))

    def f1_stat(idx):
        return M.macro_f1(M.confusion_matrix(*sub(idx))).value

    boot = {
        name: _boot(M.cluster_bootstrap(clusters, fn, n_resamples=n_resamples, seed=seed))
        for name, fn in (
            ("agreement", agree_stat),
            ("kappa", kappa_stat),
            ("macro_f1", f1_stat),
        )
    }

    def subset_agreement(pred_fn) -> dict:
        idx = [i for i, r in enumerate(records) if pred_fn(r)]
        return _ratio(M.agreement([y_true[i] for i in idx], [y_pred[i] for i in idx]))

    mf1 = M.macro_f1(cm)
    return {
        "n_items": len(records),
        "n_questions": len(set(clusters)),
        "coverage": _ratio(M.coverage(y_pred)),
        "agreement": _ratio(M.agreement(y_true, y_pred)),
        "effective_agreement": _ratio(M.effective_agreement(y_true, y_pred)),
        "agreement_without_ties": _ratio(M.agreement_without_ties(y_true, y_pred)),
        "kappa": None if (k := M.cohen_kappa(cm)) is None else round(k, 4),
        "macro_f1": None if mf1.value is None else round(mf1.value, 4),
        "macro_f1_zeroed_classes": list(mf1.zeroed_classes),
        "per_class": [
            {
                "label": s.label,
                "support": s.support,
                "predicted": s.predicted,
                "precision": None if s.precision is None else round(s.precision, 4),
                "recall": None if s.recall is None else round(s.recall, 4),
                "f1": None if s.f1 is None else round(s.f1, 4),
            }
            for s in M.per_class_scores(cm)
        ],
        "confusion_matrix": {"labels": list(M.LABELS), "rows_human_cols_pred": cm.tolist()},
        "vote_level_agreement": _ratio(
            M.vote_level_agreement(y_pred, [list(r.votes) for r in records])
        ),
        "agreement_by_turn": {
            str(t): subset_agreement(lambda r, t=t: r.key[3] == t) for t in (1, 2)
        },
        "agreement_by_votes": {
            "single_vote": subset_agreement(lambda r: len(r.votes) == 1),
            "multi_vote": subset_agreement(lambda r: len(r.votes) > 1),
        },
        "bootstrap": boot,
    }
