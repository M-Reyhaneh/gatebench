"""Track A test analysis: judges and baselines against human labels (protocol v0.6).

Pure functions over item records and one label per item (`None` = no vote). All intervals
resample whole questions. Rules: "primary" counts an order disagreement as no vote,
"sensitivity1" as TIE, "sensitivity2" is primary without items where a human or judge label is TIE.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from itertools import combinations

import numpy as np

from gatebench import metrics as M
from gatebench.baselines import ItemRecord

Labels = Sequence[str | None]
RULES = ("primary", "sensitivity1", "sensitivity2")
REFERENCE_CATEGORIES = ("math", "reasoning", "coding")  # GPT-4 probably had reference answers


def interval(
    clusters: Sequence[int], statistic: Callable[[np.ndarray], float | None], n_resamples: int
) -> dict:
    if not clusters:
        return {"point": None, "ci95": [None, None], "unreliable": True}
    b = M.cluster_bootstrap(clusters, statistic, n_resamples=n_resamples)
    return {"point": b.point, "ci95": [b.low, b.high], "unreliable": b.unreliable}


def _hits(records: Sequence[ItemRecord], pred: Labels) -> np.ndarray:
    return np.array([p == r.label for r, p in zip(records, pred, strict=True)], dtype=float)


def effective_agreement(records: Sequence[ItemRecord], pred: Labels, n_resamples: int) -> dict:
    hits = _hits(records, pred)
    out = interval([r.question_id for r in records], lambda i: hits[i].mean(), n_resamples)
    return {"numerator": int(hits.sum()), "denominator": len(records), **out}


def paired_difference(
    records: Sequence[ItemRecord],
    pred: Labels,
    other: Labels,
    n_resamples: int,
    *,
    drop_ties: bool = False,
) -> dict:
    """`pred` minus `other` on the same items: effective agreement and macro-F1.

    With `drop_ties`, an item leaves both systems when the human or either system says TIE.
    A missing vote stays in and is a miss.
    """
    rows = [
        (r, a, b)
        for r, a, b in zip(records, pred, other, strict=True)
        if not (drop_ties and M.TIE in (r.label, a, b))
    ]
    kept = [r for r, _, _ in rows]
    a, b = [x for _, x, _ in rows], [x for _, _, x in rows]
    y = [r.label for r in kept]
    clusters = [r.question_id for r in kept]
    diff = _hits(kept, a) - _hits(kept, b)

    def f1_diff(idx: np.ndarray) -> float | None:
        truth = [y[i] for i in idx]
        fa = M.macro_f1(M.confusion_matrix(truth, [a[i] for i in idx])).value
        fb = M.macro_f1(M.confusion_matrix(truth, [b[i] for i in idx])).value
        return None if fa is None or fb is None else fa - fb

    return {
        "items": len(kept),
        "only_first_right": int((diff > 0).sum()),
        "only_second_right": int((diff < 0).sum()),
        "effective_agreement": interval(clusters, lambda i: diff[i].mean(), n_resamples),
        "macro_f1": interval(clusters, f1_diff, n_resamples),
    }


def verdict(ci95: Sequence[float | None]) -> str:
    """Wording fixed before the test: an interval that contains 0 is never called "equal"."""
    low, high = ci95
    if low is None or high is None:
        return "undefined"
    if low > 0:
        return "higher"
    return "lower" if high < 0 else "no detectable difference"


def compare_all_rules(
    records: Sequence[ItemRecord],
    first: dict[str, Labels],
    second: dict[str, Labels],
    n_resamples: int,
) -> dict:
    """The same comparison under the three rules; `robust` = same conclusion in all of them."""
    out: dict = {}
    for rule in RULES:
        source = "sensitivity1" if rule == "sensitivity1" else "primary"
        out[rule] = paired_difference(
            records,
            first[source],
            second[source],
            n_resamples,
            drop_ties=rule == "sensitivity2",
        )
        out[rule]["conclusion"] = verdict(out[rule]["effective_agreement"]["ci95"])
    out["robust"] = len({out[rule]["conclusion"] for rule in RULES}) == 1
    return out


def position_bias(
    records: Sequence[ItemRecord], slots: Sequence[tuple[str | None, str | None]], n_resamples: int
) -> dict:
    """`slots`: per item, the presented-order answer (A, B, TIE or None) of order 1 and 2."""
    clusters = [r.question_id for r in records]
    canon = [
        ({"A": "FIRST", "B": "SECOND"}.get(a, a), {"A": "SECOND", "B": "FIRST"}.get(b, b))
        for a, b in slots
    ]

    def ratio(fn: Callable, rows: Sequence) -> dict:
        r = fn(rows)
        ci = interval(clusters, lambda idx: fn([rows[i] for i in idx]).value, n_resamples)
        return {"numerator": r.numerator, "denominator": r.denominator, **ci}

    return {
        "swap_consistency": ratio(M.swap_consistency, canon),
        "first_slot_preference": ratio(
            lambda rows: M.first_slot_preference([v for pair in rows for v in pair]), slots
        ),
    }


def verbosity(records: Sequence[ItemRecord], pred: Labels) -> dict:
    """Share of items won by the longer answer, for judge and humans on the same items."""
    rows = [
        ("FIRST" if r.len_first > r.len_second else "SECOND", r.label, p)
        for r, p in zip(records, pred, strict=True)
        if p not in (None, M.TIE) and r.label != M.TIE and r.len_first != r.len_second
    ]
    return {
        "items": len(rows),
        "judge": sum(p == longer for longer, _, p in rows),
        "human": sum(h == longer for longer, h, _ in rows),
    }


def single_vote_comparison(records: Sequence[ItemRecord], pred: Labels, n_resamples: int) -> dict:
    """Judge vs one human vote, next to one human vs another. Every item has total weight 1."""
    rows = [
        (r, p) for r, p in zip(records, pred, strict=True) if len(r.votes) > 1 and p is not None
    ]
    index = {lab: i for i, lab in enumerate(M.LABELS)}
    human = np.zeros((len(rows), 3, 3))
    judge = np.zeros((len(rows), 3, 3))
    for n, (r, p) in enumerate(rows):
        pairs = list(combinations(r.votes, 2))
        for a, b in pairs:  # both directions, so the table does not depend on vote order
            human[n, index[a], index[b]] += 0.5 / len(pairs)
            human[n, index[b], index[a]] += 0.5 / len(pairs)
        for v in r.votes:
            judge[n, index[v], index[p]] += 1 / len(r.votes)
    clusters = [r.question_id for r, _ in rows]

    def rate(table: np.ndarray, idx: np.ndarray) -> float:
        return float(np.trace(table[idx].sum(axis=0)) / len(idx))

    def kappa(table: np.ndarray, idx: np.ndarray) -> float | None:
        return M.cohen_kappa(table[idx].sum(axis=0))

    def diff(fn: Callable, idx: np.ndarray) -> float | None:
        j, h = fn(judge, idx), fn(human, idx)
        return None if j is None or h is None else j - h

    out: dict = {"items": len(rows)}
    for name, fn in (("agreement", rate), ("kappa", kappa)):
        out[name] = {
            "judge_human": interval(clusters, lambda i, fn=fn: fn(judge, i), n_resamples),
            "human_human": interval(clusters, lambda i, fn=fn: fn(human, i), n_resamples),
            "difference": interval(clusters, lambda i, fn=fn: diff(fn, i), n_resamples),
        }
    return out


def family_gap(records: Sequence[ItemRecord], pred: Labels, prefix: str, n_resamples: int) -> dict:
    """Judge win rate minus human win rate for a model family (win 1, tie 0.5, loss 0).

    Items with exactly one answer from the family and a judge vote.
    """
    clusters, gaps, judge, human = [], [], [], []
    for r, p in zip(records, pred, strict=True):
        inside = [m.startswith(prefix) for m in r.models]
        if sum(inside) != 1 or p is None:
            continue
        own = "FIRST" if inside[0] else "SECOND"
        j, h = (0.5 if lab == M.TIE else float(lab == own) for lab in (p, r.label))
        clusters.append(r.question_id)
        gaps.append(j - h)
        judge.append(j)
        human.append(h)
    gap = np.array(gaps)
    return {
        "items": len(gaps),
        "judge_win_rate": float(np.mean(judge)) if gaps else None,
        "human_win_rate": float(np.mean(human)) if gaps else None,
        "gap": interval(clusters, lambda i: float(gap[i].mean()), n_resamples),
    }


def draw_disagreements(
    records: Sequence[ItemRecord], pred: Labels, *, n: int = 36, seed: int = 20261203
) -> list[int]:
    """Row numbers to read by hand: random items where the judge voted and differs from humans.

    If there are fewer than `n`, random items without a vote fill the rest.
    """
    rng = np.random.default_rng(seed)
    rows = list(zip(records, pred, strict=True))
    wrong = [i for i, (r, p) in enumerate(rows) if p is not None and p != r.label]
    silent = [i for i, (_, p) in enumerate(rows) if p is None]
    drawn = [wrong[i] for i in rng.permutation(len(wrong))][:n]
    return drawn + [silent[i] for i in rng.permutation(len(silent))][: n - len(drawn)]
