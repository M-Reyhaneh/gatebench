"""FastChat's short reference notes for MT-Bench questions (stage G7.2, experiment E2).

They are the `reference` field of the pinned `question.jsonl`. Their author is not documented where
we looked, so they are help for the judge, never a label. FastChat's GPT-4 answers are not used.
"""

from __future__ import annotations

import json
from pathlib import Path

from gatebench.data.mtbench import IngestionError, sha256_file

QUESTIONS_PATH = Path("data/raw/fastchat/question.jsonl")


def load_references(path: Path, *, expected_sha256: str) -> dict[tuple[int, int], str]:
    """Non-empty note per (question id, turn)."""
    if sha256_file(path) != expected_sha256:
        raise IngestionError(f"{path} does not match its manifest")
    notes = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        for turn, text in enumerate(row.get("reference") or [], start=1):
            if text.strip():
                notes[int(row["question_id"]), turn] = text.strip()
    return notes
