"""Judge-validation metrics (docs/PROTOCOL.md section 7). Pure functions, numpy only.

Conventions
-----------
- `y_true` holds human labels; `y_pred` holds judge labels or `None` for a non-verdict
  (INVALID_OUTPUT, EXECUTION_ERROR or ABSTAIN). A non-verdict is never treated as TIE.
- Every result carries its numerator and denominator. An undefined value is `None`,
  never an imputed number.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass, field

import numpy as np

LABELS: tuple[str, ...] = ("FIRST", "SECOND", "TIE")
TIE = "TIE"

Label = str
OptLabel = str | None


@dataclass(frozen=True)
class Ratio:
    numerator: float
    denominator: float

    @property
    def value(self) -> float | None:
        return self.numerator / self.denominator if self.denominator else None


def _check_lengths(*seqs: Sequence) -> None:
    if len({len(s) for s in seqs}) > 1:
        raise ValueError("input sequences must have equal length")


def _check_labels(values: Sequence[OptLabel], labels: Sequence[str]) -> None:
    bad = {v for v in values if v is not None and v not in labels}
    if bad:
        raise ValueError(f"unknown labels: {sorted(bad)}")


# --------------------------------------------------------------------------- basic rates


def coverage(y_pred: Sequence[OptLabel]) -> Ratio:
    """Valid verdicts / attempted items."""
    return Ratio(sum(p is not None for p in y_pred), len(y_pred))


def agreement(y_true: Sequence[Label], y_pred: Sequence[OptLabel]) -> Ratio:
    """Exact matches / valid verdicts (agreement on covered items)."""
    _check_lengths(y_true, y_pred)
    pairs = [(t, p) for t, p in zip(y_true, y_pred, strict=True) if p is not None]
    return Ratio(sum(t == p for t, p in pairs), len(pairs))


def effective_agreement(y_true: Sequence[Label], y_pred: Sequence[OptLabel]) -> Ratio:
    """Exact matches / attempted items: a non-verdict counts as a miss."""
    _check_lengths(y_true, y_pred)
    return Ratio(sum(t == p for t, p in zip(y_true, y_pred, strict=True)), len(y_true))


def agreement_without_ties(y_true: Sequence[Label], y_pred: Sequence[OptLabel]) -> Ratio:
    """Exact matches / valid items where neither the human nor the judge label is TIE."""
    _check_lengths(y_true, y_pred)
    pairs = [
        (t, p)
        for t, p in zip(y_true, y_pred, strict=True)
        if p is not None and t != TIE and p != TIE
    ]
    return Ratio(sum(t == p for t, p in pairs), len(pairs))


# --------------------------------------------------------------------------- confusion-based


def confusion_matrix(
    y_true: Sequence[Label], y_pred: Sequence[OptLabel], labels: Sequence[str] = LABELS
) -> np.ndarray:
    """Counts over valid verdicts; rows = human label, columns = judge label."""
    _check_lengths(y_true, y_pred)
    _check_labels(y_true, labels)
    _check_labels(y_pred, labels)
    index = {lab: i for i, lab in enumerate(labels)}
    cm = np.zeros((len(labels), len(labels)), dtype=np.int64)
    for t, p in zip(y_true, y_pred, strict=True):
        if p is not None:
            cm[index[t], index[p]] += 1
    return cm


def cohen_kappa(cm: np.ndarray) -> float | None:
    """Unweighted Cohen's kappa. None when n == 0 or expected agreement == 1."""
    n = cm.sum()
    if n == 0:
        return None
    p_o = np.trace(cm) / n
    p_e = float((cm.sum(axis=1) * cm.sum(axis=0)).sum()) / (n * n)
    if np.isclose(p_e, 1.0):
        return None
    return float((p_o - p_e) / (1.0 - p_e))


@dataclass(frozen=True)
class ClassScore:
    label: str
    support: int  # human-labelled items of this class (among valid verdicts)
    predicted: int  # judge predictions of this class
    precision: float | None  # None when the class was never predicted
    recall: float | None  # None when the class has no support
    f1: float | None  # None when the class is absent from both labels and predictions


def per_class_scores(cm: np.ndarray, labels: Sequence[str] = LABELS) -> list[ClassScore]:
    scores = []
    for i, lab in enumerate(labels):
        tp = int(cm[i, i])
        support = int(cm[i, :].sum())
        predicted = int(cm[:, i].sum())
        fp, fn = predicted - tp, support - tp
        denom_f1 = 2 * tp + fp + fn
        scores.append(
            ClassScore(
                label=lab,
                support=support,
                predicted=predicted,
                precision=tp / predicted if predicted else None,
                recall=tp / support if support else None,
                f1=2 * tp / denom_f1 if denom_f1 else None,
            )
        )
    return scores


@dataclass(frozen=True)
class MacroF1:
    value: float | None
    zeroed_classes: tuple[str, ...] = field(default_factory=tuple)
    # classes with undefined precision or F1; counted as 0 in the macro average


def macro_f1(cm: np.ndarray, labels: Sequence[str] = LABELS) -> MacroF1:
    """Mean F1 over the fixed label set. Undefined class F1 counts as 0 and is flagged."""
    if cm.sum() == 0:
        return MacroF1(None)
    scores = per_class_scores(cm, labels)
    flagged = tuple(s.label for s in scores if s.f1 is None or s.precision is None)
    return MacroF1(float(np.mean([s.f1 or 0.0 for s in scores])), flagged)


# --------------------------------------------------------------------------- vote level


def vote_level_agreement(y_pred: Sequence[OptLabel], votes: Sequence[Sequence[Label]]) -> Ratio:
    """Mean over covered items of (matching human votes / votes on that item).

    Each item has total weight 1, so heavily annotated items do not dominate.
    """
    _check_lengths(y_pred, votes)
    shares = [
        sum(v == p for v in vs) / len(vs)
        for p, vs in zip(y_pred, votes, strict=True)
        if p is not None and vs
    ]
    return Ratio(float(sum(shares)), len(shares))


# --------------------------------------------------------------------------- position bias


def aggregate_swap(order1: OptLabel, order2: OptLabel, *, rule: str = "abstain") -> OptLabel:
    """Combine canonical verdicts from both presentation orders.

    Identical valid verdicts are kept. A missing verdict gives no verdict. A disagreement
    gives no verdict under rule "abstain" (primary) or TIE under rule "tie" (sensitivity).
    """
    if rule not in {"abstain", "tie"}:
        raise ValueError(f"unknown rule {rule!r}")
    if order1 is None or order2 is None:
        return None
    if order1 == order2:
        return order1
    return TIE if rule == "tie" else None


def swap_consistency(pairs: Sequence[tuple[OptLabel, OptLabel]]) -> Ratio:
    """Items whose two valid canonical verdicts agree / items with two valid verdicts."""
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    return Ratio(sum(a == b for a, b in both), len(both))


def first_slot_preference(presented: Sequence[OptLabel]) -> Ratio:
    """P(verdict == 'A') among valid non-TIE verdicts, in presentation order."""
    decisive = [v for v in presented if v in {"A", "B"}]
    return Ratio(sum(v == "A" for v in decisive), len(decisive))


def repeatability(repeats: Sequence[Sequence[OptLabel]]) -> tuple[Ratio, int]:
    """(items whose repeats are all valid and identical / items, number of non-verdicts)."""
    stable = sum(1 for r in repeats if r and None not in r and len(set(r)) == 1)
    invalid = sum(v is None for r in repeats for v in r)
    return Ratio(stable, len(repeats)), invalid


# --------------------------------------------------------------------------- bootstrap


@dataclass(frozen=True)
class BootstrapResult:
    point: float | None
    low: float | None
    high: float | None
    n_resamples: int
    n_undefined: int
    unreliable: bool  # more than `max_undefined_share` of replicates undefined
    replicates: tuple[float, ...] = field(repr=False, default=())


def cluster_bootstrap(
    clusters: Sequence[Hashable],
    statistic: Callable[[np.ndarray], float | None],
    *,
    n_resamples: int = 2000,
    seed: int = 20261203,
    alpha: float = 0.05,
    max_undefined_share: float = 0.05,
) -> BootstrapResult:
    """Percentile CI from resampling whole clusters (questions) with replacement.

    `statistic` receives an array of row indices (rows of a resampled cluster appear once
    per draw of that cluster) and returns a float or None when undefined.
    """
    clusters = list(clusters)
    if not clusters:
        raise ValueError("no rows")
    point = statistic(np.arange(len(clusters)))
    ids = sorted(set(clusters), key=repr)
    rows_by_cluster = {c: np.array([i for i, x in enumerate(clusters) if x == c]) for c in ids}
    rng = np.random.default_rng(seed)
    reps: list[float] = []
    undefined = 0
    for _ in range(n_resamples):
        drawn = rng.integers(0, len(ids), size=len(ids))
        idx = np.concatenate([rows_by_cluster[ids[d]] for d in drawn])
        value = statistic(idx)
        if value is None:
            undefined += 1
        else:
            reps.append(float(value))
    if reps:
        low, high = np.percentile(reps, [100 * alpha / 2, 100 * (1 - alpha / 2)])
        low, high = float(low), float(high)
    else:
        low = high = None
    return BootstrapResult(
        point=point,
        low=low,
        high=high,
        n_resamples=n_resamples,
        n_undefined=undefined,
        unreliable=undefined > max_undefined_share * n_resamples,
        replicates=tuple(reps),
    )
