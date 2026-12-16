"""Deterministic baselines B0-B2 (docs/PROTOCOL.md section 6). No model calls.

- B0 dev-majority: always predicts the most frequent training label.
- B1 length heuristic: prefers the longer judged-turn answer. Predicts TIE when
  longer/shorter <= r; r is chosen on training items by macro-F1.
- B2 model-strength prior: prefers the model with the higher training win rate
  (wins + 0.5 * ties) / appearances. Uses model names, which the judge never sees.

All fitting uses only the records passed in. The protocol restricts those to dev items.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from gatebench.data.mtbench import ItemKey
from gatebench.metrics import LABELS, confusion_matrix, macro_f1

FIRST, SECOND, TIE = LABELS
B1_RATIO_GRID: tuple[float, ...] = tuple(round(1.0 + 0.05 * i, 2) for i in range(41))  # 1.0-3.0


@dataclass(frozen=True)
class ItemRecord:
    key: ItemKey
    label: str  # human majority label (canonical)
    votes: tuple[str, ...]  # deduplicated human votes (canonical)
    len_first: int  # characters of the judged-turn answer of the canonical FIRST model
    len_second: int

    @property
    def question_id(self) -> int:
        return self.key[0]

    @property
    def models(self) -> tuple[str, str]:
        return self.key[1], self.key[2]


# --------------------------------------------------------------------------- B0


def fit_b0(train: Sequence[ItemRecord]) -> dict:
    counts = Counter(r.label for r in train)
    # Deterministic tie-break among equally frequent labels: LABELS order.
    label = max(LABELS, key=lambda lab: (counts[lab], -LABELS.index(lab)))
    return {"label": label, "counts": {lab: counts[lab] for lab in LABELS}}


def predict_b0(params: dict, record: ItemRecord) -> str:
    return params["label"]


# --------------------------------------------------------------------------- B1


def length_rule(len_first: int, len_second: int, ratio: float) -> str:
    longer, shorter = max(len_first, len_second), max(min(len_first, len_second), 1)
    if longer / shorter <= ratio:
        return TIE
    return FIRST if len_first > len_second else SECOND


def fit_b1(train: Sequence[ItemRecord], grid: Sequence[float] = B1_RATIO_GRID) -> dict:
    """Choose r maximising macro-F1 on `train`; ties broken by the smallest r."""
    best_ratio, best_score = None, -1.0
    y_true = [r.label for r in train]
    for ratio in grid:
        y_pred = [length_rule(r.len_first, r.len_second, ratio) for r in train]
        score = macro_f1(confusion_matrix(y_true, y_pred)).value or 0.0
        if score > best_score + 1e-12:
            best_ratio, best_score = ratio, score
    return {"ratio": best_ratio, "train_macro_f1": round(best_score, 6)}


def predict_b1(params: dict, record: ItemRecord) -> str:
    return length_rule(record.len_first, record.len_second, params["ratio"])


# --------------------------------------------------------------------------- B2


def fit_b2(train: Sequence[ItemRecord]) -> dict:
    points: dict[str, float] = defaultdict(float)
    games: Counter[str] = Counter()
    for r in train:
        first, second = r.models
        games[first] += 1
        games[second] += 1
        if r.label == FIRST:
            points[first] += 1.0
        elif r.label == SECOND:
            points[second] += 1.0
        else:
            points[first] += 0.5
            points[second] += 0.5
    strength = {m: round(points[m] / games[m], 6) for m in sorted(games)}
    return {"strength": strength, "games": dict(sorted(games.items()))}


def predict_b2(params: dict, record: ItemRecord) -> str:
    first, second = record.models
    s1 = params["strength"].get(first)
    s2 = params["strength"].get(second)
    if s1 is None or s2 is None or s1 == s2:
        return TIE  # unseen model or equal strength: no basis to prefer either
    return FIRST if s1 > s2 else SECOND


# --------------------------------------------------------------------------- registry + CV

Fitter = Callable[[Sequence[ItemRecord]], dict]
Predictor = Callable[[dict, ItemRecord], str]

BASELINES: dict[str, tuple[Fitter, Predictor]] = {
    "B0_dev_majority": (fit_b0, predict_b0),
    "B1_length": (fit_b1, predict_b1),
    "B2_model_strength": (fit_b2, predict_b2),
}


def leave_one_question_out(
    records: Sequence[ItemRecord], fitter: Fitter, predictor: Predictor
) -> list[str]:
    """Predict each question's items with parameters fitted on all other questions."""
    preds: dict[int, str] = {}
    by_q: dict[int, list[int]] = defaultdict(list)
    for i, r in enumerate(records):
        by_q[r.question_id].append(i)
    for qid, idx in by_q.items():
        params = fitter([r for r in records if r.question_id != qid])
        for i in idx:
            preds[i] = predictor(params, records[i])
    return [preds[i] for i in range(len(records))]
