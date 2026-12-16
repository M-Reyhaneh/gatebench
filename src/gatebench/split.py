"""Question-level split and fixed evaluation subsets for Track A (docs/PROTOCOL.md sections 4-5).

The split assigns whole questions (both turns, all model pairs) to dev or test. Subsets are
sampled per (question, turn) from eligible items with seeded generators, so they are
reproducible. Manifests store item identities only, never labels.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping

import numpy as np

from gatebench.data.mtbench import ItemKey

SPLIT_SEED = 20261203
DEV_PER_CATEGORY = 4
TEST_PER_CATEGORY = 6
DEV_EVAL_PER_TURN = 1  # per dev question -> 64 items
TEST_PER_TURN = 2  # per test question -> 192 items
TEST_EXT_PER_TURN = 3  # optional extension -> 288 items (superset of the 192)
SMOKE_TURNS = {1: 3, 2: 2}  # drawn from dev_eval
REPEAT_TURNS = {1: 10, 2: 10}  # drawn from dev_eval

# Distinct sub-streams so each subset is reproducible independently of the others.
_STREAM = {"split": 0, "dev_eval": 1, "test": 2, "smoke": 3, "repeat": 4}


class SplitError(ValueError):
    pass


def _rng(seed: int, stream: str) -> np.random.Generator:
    return np.random.default_rng([seed, _STREAM[stream]])


def split_questions(
    categories: Mapping[int, str],
    *,
    seed: int = SPLIT_SEED,
    dev_per_category: int = DEV_PER_CATEGORY,
) -> dict[str, list[int]]:
    """Stratified group split: `dev_per_category` questions of each category go to dev."""
    by_cat: dict[str, list[int]] = defaultdict(list)
    for qid, cat in categories.items():
        by_cat[cat].append(int(qid))
    rng = _rng(seed, "split")
    dev: list[int] = []
    test: list[int] = []
    for cat in sorted(by_cat):
        ids = sorted(by_cat[cat])
        if len(ids) <= dev_per_category:
            raise SplitError(f"category {cat!r} has too few questions ({len(ids)})")
        perm = [ids[i] for i in rng.permutation(len(ids))]
        dev.extend(perm[:dev_per_category])
        test.extend(perm[dev_per_category:])
    return {"dev": sorted(dev), "test": sorted(test)}


def _sample_per_question_turn(
    items: Iterable[ItemKey],
    questions: Iterable[int],
    per_turn: int,
    rng: np.random.Generator,
) -> list[ItemKey]:
    """Ordered draw of `per_turn` items for every (question, turn). Raises if too few."""
    pool: dict[tuple[int, int], list[ItemKey]] = defaultdict(list)
    for key in items:
        pool[(key[0], key[3])].append(key)
    chosen: list[ItemKey] = []
    for qid in sorted(questions):
        for turn in (1, 2):
            candidates = sorted(pool.get((qid, turn), []))
            if len(candidates) < per_turn:
                raise SplitError(f"question {qid} turn {turn}: {len(candidates)} < {per_turn}")
            order = rng.permutation(len(candidates))
            chosen.extend(candidates[i] for i in order[:per_turn])
    return chosen


def _draw_by_turn(items: list[ItemKey], counts: Mapping[int, int], rng) -> list[ItemKey]:
    out: list[ItemKey] = []
    for turn in sorted(counts):
        pool = sorted(k for k in items if k[3] == turn)
        if len(pool) < counts[turn]:
            raise SplitError(f"turn {turn}: {len(pool)} < {counts[turn]}")
        out.extend(pool[i] for i in sorted(rng.permutation(len(pool))[: counts[turn]]))
    return sorted(out)


def build_subsets(
    eligible: Iterable[ItemKey],
    split: Mapping[str, list[int]],
    *,
    seed: int = SPLIT_SEED,
) -> dict[str, list[ItemKey]]:
    items = sorted(set(eligible))
    dev_q, test_q = set(split["dev"]), set(split["test"])
    dev_items = [k for k in items if k[0] in dev_q]
    test_items = [k for k in items if k[0] in test_q]

    dev_eval = sorted(
        _sample_per_question_turn(dev_items, dev_q, DEV_EVAL_PER_TURN, _rng(seed, "dev_eval"))
    )
    # One ordered draw of TEST_EXT_PER_TURN per (question, turn); the first TEST_PER_TURN
    # of each draw form the primary subset, so the 192-item set is nested in the 288-item set.
    rng = _rng(seed, "test")
    ext_ordered = _sample_per_question_turn(test_items, test_q, TEST_EXT_PER_TURN, rng)
    test_primary, test_ext = [], []
    for i in range(0, len(ext_ordered), TEST_EXT_PER_TURN):
        block = ext_ordered[i : i + TEST_EXT_PER_TURN]
        test_primary.extend(block[:TEST_PER_TURN])
        test_ext.extend(block)

    return {
        "smoke": _draw_by_turn(dev_eval, SMOKE_TURNS, _rng(seed, "smoke")),
        "dev_eval": dev_eval,
        "repeatability": _draw_by_turn(dev_eval, REPEAT_TURNS, _rng(seed, "repeat")),
        "test_primary": sorted(test_primary),
        "test_extension": sorted(test_ext),
    }


def item_id(key: ItemKey) -> str:
    qid, first, second, turn = key
    return f"q{qid}|{first}|{second}|t{turn}"


def parse_item_id(text: str) -> ItemKey:
    q, first, second, t = text.split("|")
    return (int(q[1:]), first, second, int(t[1:]))


def content_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_manifest(
    categories: Mapping[int, str],
    eligible: Iterable[ItemKey],
    *,
    inputs: Mapping[str, str],
    seed: int = SPLIT_SEED,
) -> dict:
    """Label-free split manifest. `inputs` records the sha256 of the source files."""
    split = split_questions(categories, seed=seed)
    subsets = build_subsets(eligible, split, seed=seed)
    body = {
        "protocol_version": "0.2",
        "seed": seed,
        "inputs": dict(sorted(inputs.items())),
        "questions": split,
        "subsets": {name: [item_id(k) for k in keys] for name, keys in subsets.items()},
        "counts": {
            "dev_questions": len(split["dev"]),
            "test_questions": len(split["test"]),
            **{name: len(keys) for name, keys in subsets.items()},
        },
    }
    return {**body, "manifest_sha256": content_hash(body)}


def verify_manifest(manifest: dict) -> None:
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    if content_hash(body) != manifest.get("manifest_sha256"):
        raise SplitError("split manifest hash mismatch (edited or corrupted)")
    dev, test = set(manifest["questions"]["dev"]), set(manifest["questions"]["test"])
    if dev & test:
        raise SplitError(f"questions in both splits: {sorted(dev & test)}")
    allowed = {
        "smoke": dev,
        "dev_eval": dev,
        "repeatability": dev,
        "test_primary": test,
        "test_extension": test,
    }
    for name, ids in manifest["subsets"].items():
        bad = [i for i in ids if parse_item_id(i)[0] not in allowed[name]]
        if bad:
            raise SplitError(f"subset {name} leaks items from the other split: {bad[:3]}")


def split_of(manifest: dict, question_id: int) -> str:
    if question_id in manifest["questions"]["dev"]:
        return "dev"
    if question_id in manifest["questions"]["test"]:
        return "test"
    raise SplitError(f"question {question_id} not in manifest")
