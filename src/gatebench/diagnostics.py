"""Exploratory diagnostics on stored predictions (stage G7.1). No model calls, nothing confirmatory.

Same conventions as `judge_validation`: one label per item, `None` = no vote, intervals resample
whole questions. An item without a vote is "escalated": in a gate it would go to a human.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from itertools import combinations

import numpy as np

from gatebench import metrics as M
from gatebench.baselines import ItemRecord
from gatebench.judge_validation import interval

Labels = Sequence[str | None]
Pairs = Sequence[tuple[str | None, str | None]]  # canonical verdicts of order 1 and order 2
MIN_CLUSTERS_FOR_CI = 10  # below this a percentile interval over questions is not shown


def ratio(clusters: Sequence[int], hits: Labels, base: Sequence[bool], n_resamples: int) -> dict:
    """sum(hits) / sum(base) with a cluster interval; hits must be a subset of base."""
    h, b = np.array(hits, dtype=float), np.array(base, dtype=float)

    def stat(idx: np.ndarray) -> float | None:
        return h[idx].sum() / b[idx].sum() if b[idx].sum() else None

    out = {"numerator": int(h.sum()), "denominator": int(b.sum())}
    if len(set(clusters)) < MIN_CLUSTERS_FOR_CI:
        return {**out, "point": stat(np.arange(len(h))), "ci95": [None, None], "unreliable": True}
    return {**out, **interval(clusters, stat, n_resamples)}


def abstention_reason(pair: tuple[str | None, str | None]) -> str:
    """Why an item has no final vote; empty when it has one."""
    if None in pair:
        return "INVALID"
    return "" if pair[0] == pair[1] else "ORDER_DISAGREEMENT"


def confusion_with_abstentions(records: Sequence[ItemRecord], columns: Sequence[str]) -> dict:
    """Counts of human label x column, where a column is a label or an abstention reason."""
    counts = Counter((r.label, c) for r, c in zip(records, columns, strict=True))
    names = [*M.LABELS, *sorted({c for c in columns if c not in M.LABELS})]
    return {human: {c: counts[human, c] for c in names} for human in M.LABELS}


def tie_scores(records: Sequence[ItemRecord], pred: Labels, n_resamples: int) -> dict:
    """TIE precision, and recall over all human ties (a missing vote does not find the tie)."""
    clusters = [r.question_id for r in records]
    said = [p == M.TIE for p in pred]
    true = [r.label == M.TIE for r in records]
    both = [s and t for s, t in zip(said, true, strict=True)]
    return {
        "precision": ratio(clusters, both, said, n_resamples),
        "recall": ratio(clusters, both, true, n_resamples),
    }


def by_category(
    records: Sequence[ItemRecord], pred: Labels, category: Callable[[int], str], n_resamples: int
) -> dict:
    out = {}
    for name in sorted({category(r.question_id) for r in records}):
        rows = [
            (r, p) for r, p in zip(records, pred, strict=True) if category(r.question_id) == name
        ]
        clusters = [r.question_id for r, _ in rows]
        hits = [r.label == p for r, p in rows]
        voted = [p is not None for _, p in rows]
        table = M.confusion_matrix([r.label for r, _ in rows], [p for _, p in rows])
        f1 = M.macro_f1(table)
        out[name] = {
            "questions": len(set(clusters)),
            "human_labels": dict(Counter(r.label for r, _ in rows)),
            "effective_agreement": ratio(clusters, hits, [True] * len(rows), n_resamples),
            "agreement_with_vote": ratio(clusters, hits, voted, n_resamples),
            "macro_f1_with_vote": f1.value,
            "macro_f1_zeroed_classes": list(f1.zeroed_classes),
        }
    return out


def selective(records: Sequence[ItemRecord], pairs: Pairs, other: Labels, n_resamples: int) -> dict:
    """Keep the items where both orders agree and escalate the rest.

    `other` is a system that always answers (a baseline), scored on the same kept items.
    """
    clusters = [r.question_id for r in records]
    y = [r.label for r in records]
    everything = [True] * len(records)
    kept = [not abstention_reason(p) for p in pairs]
    split = [abstention_reason(p) == "ORDER_DISAGREEMENT" for p in pairs]
    single = [p[0] is not None for p in pairs]

    def wrong(pred: Labels, base: Sequence[bool]) -> list[bool]:
        return [b and p != t for p, t, b in zip(pred, y, base, strict=True)]

    first, second = [p[0] for p in pairs], [p[1] for p in pairs]
    k = np.array(wrong(first, kept), dtype=float), np.array(kept, dtype=float)
    s = np.array(wrong(first, single), dtype=float), np.array(single, dtype=float)

    def risk_drop(idx: np.ndarray) -> float | None:
        if not k[1][idx].sum() or not s[1][idx].sum():
            return None
        return s[0][idx].sum() / s[1][idx].sum() - k[0][idx].sum() / k[1][idx].sum()

    def right(pred: Labels) -> dict:
        hits = [b and p == t for p, t, b in zip(pred, y, split, strict=True)]
        return ratio(clusters, hits, split, n_resamples)

    return {
        "coverage": ratio(clusters, kept, everything, n_resamples),
        "escalation_rate": ratio(clusters, [not x for x in kept], everything, n_resamples),
        "selective_risk": ratio(clusters, wrong(first, kept), kept, n_resamples),
        "single_order_risk": ratio(clusters, wrong(first, single), single, n_resamples),
        "risk_drop": interval(clusters, risk_drop, n_resamples),
        "other_risk_on_kept": ratio(clusters, wrong(other, kept), kept, n_resamples),
        "order_disagreements": {
            "human_labels": dict(Counter(t for t, x in zip(y, split, strict=True) if x)),
            "order1_right": right(first),
            "order2_right": right(second),
            "tie_right": right([M.TIE] * len(y)),
        },
    }


def human_human(votes: Sequence[Sequence[str]], clusters: Sequence[int], n_resamples: int) -> dict:
    """Mean share of agreeing vote pairs over items with 2+ votes, every item with weight 1."""
    rows = [(v, c) for v, c in zip(votes, clusters, strict=True) if len(v) > 1]
    share = np.array([np.mean([a == b for a, b in combinations(v, 2)]) for v, _ in rows])
    ci = interval([c for _, c in rows], lambda idx: float(share[idx].mean()), n_resamples)
    return {"items": len(rows), **ci}
