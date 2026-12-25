"""Checks on committed provenance manifests (no network, no raw data required)."""

import json
from collections import Counter
from pathlib import Path

from gatebench.data import mtbench

MANIFESTS = Path(__file__).resolve().parents[1] / "data" / "manifests"


def test_mtbench_manifest_pins_expected_revision():
    m = json.loads((MANIFESTS / "mtbench_human.json").read_text(encoding="utf-8"))
    assert m["revision"] == mtbench.DATASET_REVISION
    assert m["file"] == mtbench.HUMAN_FILE
    assert m["license"] == "cc-by-4.0"
    assert len(m["sha256"]) == 64


def test_gpt4_pair_manifest_uses_the_same_revision():
    m = json.loads((MANIFESTS / "mtbench_gpt4_pair.json").read_text(encoding="utf-8"))
    assert m["revision"] == mtbench.DATASET_REVISION
    assert m["file"] == mtbench.GPT4_PAIR_FILE
    assert m["license"] == "cc-by-4.0"
    assert len(m["sha256"]) == 64


def test_category_manifest_covers_all_questions_in_contiguous_blocks():
    m = json.loads((MANIFESTS / "mtbench_categories.json").read_text(encoding="utf-8"))
    cats = {int(k): v for k, v in m["categories"].items()}
    assert sorted(cats) == list(range(81, 161))
    assert Counter(cats.values()) == {c: 10 for c in set(cats.values())}
    assert len(set(cats.values())) == 8
    for cat in set(cats.values()):
        ids = sorted(q for q, c in cats.items() if c == cat)
        assert ids == list(range(ids[0], ids[0] + 10))
    assert m["license"] == "Apache-2.0"
    assert len(m["commit"]) == 40
