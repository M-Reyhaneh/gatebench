"""MT-Bench human judgments: pinned download, validation and normalization.

Source: https://huggingface.co/datasets/lmsys/mt_bench_human_judgments (CC-BY-4.0).
Only the `human` split is used as ground truth. The `gpt4_pair` split is a second judge, never a
label (protocol v0.5); it is read by `gatebench.data.gpt4_pair`.

Label convention
----------------
Raw rows store `winner` in {model_a, model_b, tie} relative to the row's (model_a, model_b)
order. For analysis, every vote is mapped to a *canonical item*: the two model names sorted
alphabetically ("first", "second"). If a row lists the models in reverse canonical order its
label is flipped, so votes from both presentation orders refer to the same answer identities.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

import httpx
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DATASET_REPO = "lmsys/mt_bench_human_judgments"
DATASET_REVISION = "f7d2896d2cc5d80f8b55c2bbc722613555233c25"
DATASET_LICENSE = "cc-by-4.0"
HUMAN_FILE = "data/human-00000-of-00001-25f4910818759289.parquet"
GPT4_PAIR_FILE = "data/gpt4_pair-00000-of-00001-c0b431264a82ddc0.parquet"
_BASE_URL = f"https://huggingface.co/datasets/{DATASET_REPO}/resolve/{DATASET_REVISION}"
HUMAN_URL = f"{_BASE_URL}/{HUMAN_FILE}"
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024  # expected ~1 MB; hard cap guards against surprises
DOWNLOAD_TIMEOUT_S = 60.0
EXPECTED_COLUMNS = (
    "question_id",
    "model_a",
    "model_b",
    "winner",
    "judge",
    "conversation_a",
    "conversation_b",
    "turn",
)
MAX_MESSAGE_CHARS = 50_000  # input-size guard for untrusted text


class IngestionError(ValueError):
    """Raised when the dataset file or a record fails validation."""


class CanonicalLabel(StrEnum):
    """Human preference relative to the canonical (alphabetical) model order."""

    FIRST = "FIRST"
    SECOND = "SECOND"
    TIE = "TIE"


_RAW_WINNERS = {"model_a", "model_b", "tie"}


class Message(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(max_length=MAX_MESSAGE_CHARS)


class HumanVote(BaseModel):
    """One validated human judgment row, plus its canonical-item mapping."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    row_index: int
    question_id: int
    turn: Literal[1, 2]
    judge: str = Field(min_length=1)
    model_a: str = Field(min_length=1)
    model_b: str = Field(min_length=1)
    winner: str
    conversation_a: tuple[Message, ...]
    conversation_b: tuple[Message, ...]

    @field_validator("winner")
    @classmethod
    def _known_winner(cls, v: str) -> str:
        if v not in _RAW_WINNERS:
            raise ValueError(f"unknown winner value {v!r}")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> HumanVote:
        if self.model_a == self.model_b:
            raise ValueError("model_a and model_b must differ")
        for name, conv in (("a", self.conversation_a), ("b", self.conversation_b)):
            if len(conv) < 2 * self.turn:
                raise ValueError(f"conversation_{name} too short for turn {self.turn}")
            for i, msg in enumerate(conv):
                expected = "user" if i % 2 == 0 else "assistant"
                if msg.role != expected:
                    raise ValueError(f"conversation_{name}[{i}] role {msg.role!r} != {expected}")
        user_a = [m.content for m in self.conversation_a if m.role == "user"]
        user_b = [m.content for m in self.conversation_b if m.role == "user"]
        if user_a != user_b:
            raise ValueError("user turns differ between conversation_a and conversation_b")
        return self

    @property
    def is_reversed(self) -> bool:
        """True when the row presents models in reverse canonical (alphabetical) order."""
        return self.model_a > self.model_b

    @property
    def canonical_models(self) -> tuple[str, str]:
        return tuple(sorted((self.model_a, self.model_b)))  # type: ignore[return-value]

    @property
    def canonical_label(self) -> CanonicalLabel:
        return to_canonical_label(self.winner, reversed_order=self.is_reversed)

    @property
    def item_key(self) -> tuple[int, str, str, int]:
        first, second = self.canonical_models
        return (self.question_id, first, second, self.turn)


def to_canonical_label(winner: str, *, reversed_order: bool) -> CanonicalLabel:
    """Map a raw `winner` to the canonical label, flipping A/B if the row order is reversed."""
    if winner == "tie":
        return CanonicalLabel.TIE
    if winner == "model_a":
        return CanonicalLabel.SECOND if reversed_order else CanonicalLabel.FIRST
    if winner == "model_b":
        return CanonicalLabel.FIRST if reversed_order else CanonicalLabel.SECOND
    raise IngestionError(f"unknown winner value {winner!r}")


# --------------------------------------------------------------------------- download


@dataclass(frozen=True)
class Provenance:
    dataset: str
    revision: str
    license: str
    file: str
    url: str
    sha256: str
    size_bytes: int
    retrieved_at: str

    def to_json(self) -> str:
        return json.dumps(self.__dict__, indent=2) + "\n"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_split(
    dest: Path,
    *,
    file: str = HUMAN_FILE,
    expected_sha256: str | None = None,
    client: httpx.Client | None = None,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
) -> Provenance:
    """Download one pinned dataset file to `dest` atomically and return its provenance.

    If `expected_sha256` is given, a mismatch raises and leaves no file at `dest`.
    """
    url = f"{_BASE_URL}/{file}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    owns_client = client is None
    client = client or httpx.Client(timeout=DOWNLOAD_TIMEOUT_S, follow_redirects=True)
    try:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            size = 0
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise IngestionError(f"download exceeds cap of {max_bytes} bytes")
                    fh.write(chunk)
        digest = sha256_file(tmp)
        if expected_sha256 is not None and digest != expected_sha256:
            raise IngestionError(f"sha256 mismatch: got {digest}, expected {expected_sha256}")
        os.replace(tmp, dest)
    finally:
        if owns_client:
            client.close()
        if tmp.exists():
            tmp.unlink()
    return Provenance(
        dataset=DATASET_REPO,
        revision=DATASET_REVISION,
        license=DATASET_LICENSE,
        file=file,
        url=url,
        sha256=digest,
        size_bytes=size,
        retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )


# --------------------------------------------------------------------------- load


def load_raw(path: Path, *, expected_sha256: str | None = None) -> pd.DataFrame:
    if expected_sha256 is not None:
        actual = sha256_file(path)
        if actual != expected_sha256:
            raise IngestionError(f"sha256 mismatch for {path.name}: {actual}")
    df = pd.read_parquet(path)
    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise IngestionError(f"missing columns: {missing}")
    return df


def _to_messages(value: object) -> list[dict]:
    # parquet list-of-struct arrives as a numpy array of dicts
    return [dict(m) for m in list(value)]  # type: ignore[call-overload]


def normalize(records: Iterable[dict]) -> list[HumanVote]:
    """Validate raw row dicts into HumanVote objects. Any invalid row raises IngestionError."""
    votes: list[HumanVote] = []
    for i, row in enumerate(records):
        try:
            votes.append(
                HumanVote(
                    row_index=i,
                    question_id=int(row["question_id"]),
                    turn=int(row["turn"]),
                    judge=str(row["judge"]),
                    model_a=str(row["model_a"]),
                    model_b=str(row["model_b"]),
                    winner=str(row["winner"]),
                    conversation_a=tuple(_to_messages(row["conversation_a"])),
                    conversation_b=tuple(_to_messages(row["conversation_b"])),
                )
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise IngestionError(f"row {i} invalid: {exc}") from exc
    return votes


def normalize_frame(df: pd.DataFrame) -> list[HumanVote]:
    return normalize(df.to_dict(orient="records"))


# --------------------------------------------------------------------------- items


def majority_label(labels: list[CanonicalLabel]) -> CanonicalLabel | None:
    """Unique plurality label, or None when the top count is shared (no unique majority)."""
    counts = Counter(labels).most_common()
    if len(counts) > 1 and counts[0][1] == counts[1][1]:
        return None
    return counts[0][0]


def dedupe_votes(votes: Iterable[HumanVote]) -> list[HumanVote]:
    """Keep the first vote per (judge, item); protocol D4 counts duplicate votes once."""
    seen: set[tuple] = set()
    kept: list[HumanVote] = []
    for v in votes:
        key = (v.judge, v.item_key)
        if key not in seen:
            seen.add(key)
            kept.append(v)
    return kept


ItemKey = tuple[int, str, str, int]


def item_votes(votes: Iterable[HumanVote]) -> dict[ItemKey, list[CanonicalLabel]]:
    """Deduplicated canonical labels grouped by item."""
    grouped: dict[ItemKey, list[CanonicalLabel]] = defaultdict(list)
    for v in dedupe_votes(votes):
        grouped[v.item_key].append(v.canonical_label)
    return dict(grouped)


def eligible_items(votes: Iterable[HumanVote]) -> dict[ItemKey, CanonicalLabel]:
    """Items with a unique majority label (protocol D2), mapped to that label."""
    out: dict[ItemKey, CanonicalLabel] = {}
    for key, labels in item_votes(votes).items():
        label = majority_label(labels)
        if label is not None:
            out[key] = label
    return out


def item_conversations(
    votes: Iterable[HumanVote],
) -> dict[ItemKey, tuple[tuple[Message, ...], tuple[Message, ...]]]:
    """(conversation of canonical FIRST model, conversation of canonical SECOND model) per item.

    Answer text is identical across rows for a given (question, model), as verified in the
    profile, so the first row seen for an item is used.
    """
    out: dict[ItemKey, tuple[tuple[Message, ...], tuple[Message, ...]]] = {}
    for v in votes:
        if v.item_key in out:
            continue
        convs = {v.model_a: v.conversation_a, v.model_b: v.conversation_b}
        first, second = v.canonical_models
        out[v.item_key] = (convs[first], convs[second])
    return out


def judged_answer(conversation: tuple[Message, ...], turn: int) -> str:
    """Assistant answer for the judged turn (turn 1 -> first answer, turn 2 -> second)."""
    answers = [m.content for m in conversation if m.role == "assistant"]
    if len(answers) < turn:
        raise IngestionError(f"conversation has no assistant answer for turn {turn}")
    return answers[turn - 1]
