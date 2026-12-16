"""Shared synthetic fixtures (no real data, no network)."""

from itertools import combinations

import pytest

from gatebench.data.mtbench import normalize
from gatebench.split import build_manifest

CATS = ["writing", "roleplay", "reasoning", "math", "coding", "extraction", "stem", "humanities"]
CATEGORIES = {81 + 10 * i + j: c for i, c in enumerate(CATS) for j in range(10)}
MODELS4 = ["m1", "m2", "m3", "m4"]


def _conv(q, model):
    return [
        {"role": "user", "content": f"q{q} t1"},
        {"role": "assistant", "content": f"{model} answer to q{q} t1"},
        {"role": "user", "content": f"q{q} t2"},
        {"role": "assistant", "content": f"{model} answer to q{q} t2"},
    ]


def synthetic_votes():
    """One vote per (question, model pair, turn); winner varies so all labels occur."""
    rows = []
    winners = ["model_a", "model_b", "tie"]
    for q in CATEGORIES:
        for i, (a, b) in enumerate(combinations(MODELS4, 2)):
            for turn in (1, 2):
                rows.append(
                    {
                        "question_id": q,
                        "model_a": a,
                        "model_b": b,
                        "winner": winners[(q + i + turn) % 3],
                        "judge": "expert_1",
                        "turn": turn,
                        "conversation_a": _conv(q, a),
                        "conversation_b": _conv(q, b),
                    }
                )
    return normalize(rows)


@pytest.fixture(scope="session")
def synthetic():
    votes = synthetic_votes()
    manifest = build_manifest(CATEGORIES, {v.item_key for v in votes}, inputs={"x": "0" * 64})
    return votes, manifest
