"""Strict structured verdict for pairwise judging, and safe parsing of raw model output.

Design notes
------------
- Field order is findings -> evidence -> justification -> preference, so the model states
  brief reasons before deciding. Lengths are small on purpose to keep output tokens low.
- Every field is required (evidence may be an empty list). This keeps the JSON schema
  simple for grammar-constrained decoding.
- There is no confidence field. Self-reported confidence is not a calibrated probability.
- Parsing never raises on model output. Anything that is not a schema-valid verdict becomes
  INVALID_OUTPUT with a reason, never a TIE.
- Evidence quotes are untrusted claims. They are checked against the answer they cite; a
  mismatch is flagged and counted but does not invalidate the verdict.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from gatebench.contracts import JudgeOutcome, OutcomeStatus, Preference

VERDICT_SCHEMA_VERSION = "verdict-v2"  # v2 (G6): higher text limits, same fields
MAX_RAW_VERDICT_CHARS = 8_000
# Twice the lengths the prompt asks for: a slightly long text is not a wrong verdict (G4: 11 of 12
# invalid outputs broke only a length limit).
MAX_NOTE_CHARS = 320
MAX_QUOTE_CHARS = 320
MAX_JUSTIFICATION_CHARS = 600
MAX_EVIDENCE = 3


class Criterion(StrEnum):
    CORRECTNESS = "correctness"
    INSTRUCTION_FOLLOWING = "instruction_following"
    HELPFULNESS = "helpfulness"


class Slot(StrEnum):
    A = "A"
    B = "B"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Finding(_Strict):
    criterion: Criterion
    better: Preference
    note: str = Field(max_length=MAX_NOTE_CHARS)


class Evidence(_Strict):
    answer: Slot
    quote: str = Field(min_length=1, max_length=MAX_QUOTE_CHARS)


class JudgeVerdict(_Strict):
    findings: tuple[Finding, ...] = Field(min_length=3, max_length=3)
    evidence: tuple[Evidence, ...] = Field(max_length=MAX_EVIDENCE)
    justification: str = Field(max_length=MAX_JUSTIFICATION_CHARS)
    preference: Preference

    @model_validator(mode="after")
    def _one_finding_per_criterion(self) -> JudgeVerdict:
        if {f.criterion for f in self.findings} != set(Criterion):
            raise ValueError("findings must cover each criterion exactly once")
        return self


def verdict_json_schema() -> dict:
    """JSON schema sent to the runtime for constrained decoding (version VERDICT_SCHEMA_VERSION)."""
    return JudgeVerdict.model_json_schema()


@dataclass(frozen=True)
class ParsedVerdict:
    outcome: JudgeOutcome
    verdict: JudgeVerdict | None
    invalid_reason: str | None  # json_decode | not_object | schema | oversized | empty
    evidence_verified: bool | None  # None when there is no verdict or no evidence
    unverified_quotes: int


_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _invalid(reason: str, detail: str) -> ParsedVerdict:
    return ParsedVerdict(
        outcome=JudgeOutcome(status=OutcomeStatus.INVALID_OUTPUT, detail=f"{reason}: {detail}"),
        verdict=None,
        invalid_reason=reason,
        evidence_verified=None,
        unverified_quotes=0,
    )


def parse_verdict(raw: str, answer_a: str, answer_b: str) -> ParsedVerdict:
    """Validate raw model text as a JudgeVerdict. Strict JSON; only outer whitespace is trimmed."""
    if len(raw) > MAX_RAW_VERDICT_CHARS:
        return _invalid("oversized", f"{len(raw)} chars")
    text = raw.strip()
    if not text:
        return _invalid("empty", "no output")
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        return _invalid("json_decode", type(exc).__name__)
    if not isinstance(data, dict):
        return _invalid("not_object", type(data).__name__)
    try:
        verdict = JudgeVerdict.model_validate(data)
    except ValidationError as exc:
        return _invalid("schema", f"{exc.error_count()} error(s)")

    answers = {Slot.A: _norm(answer_a), Slot.B: _norm(answer_b)}
    unverified = sum(1 for ev in verdict.evidence if _norm(ev.quote) not in answers[ev.answer])
    return ParsedVerdict(
        outcome=JudgeOutcome(status=OutcomeStatus.OK, preference=verdict.preference),
        verdict=verdict,
        invalid_reason=None,
        evidence_verified=None if not verdict.evidence else unverified == 0,
        unverified_quotes=unverified,
    )
