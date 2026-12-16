"""Core evaluation contracts.

Invariant: a judge *preference* (A, B or TIE) exists only when the judge produced a
valid verdict. Invalid model output, execution errors and abstentions are separate
outcome statuses and can never be represented as a TIE.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class Preference(StrEnum):
    """A valid pairwise judgment, expressed in the order the answers were presented."""

    A = "A"
    B = "B"
    TIE = "TIE"


class OutcomeStatus(StrEnum):
    """What happened when a judge was asked for a verdict."""

    OK = "OK"  # schema-valid verdict; preference is set
    INVALID_OUTPUT = "INVALID_OUTPUT"  # model responded, but output failed validation
    EXECUTION_ERROR = "EXECUTION_ERROR"  # timeout, unavailable server, retries exhausted
    ABSTAIN = "ABSTAIN"  # judge or aggregation rule declined to decide


class JudgeOutcome(BaseModel):
    """Result of one judge request. Immutable once created."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: OutcomeStatus
    preference: Preference | None = None
    detail: str | None = None

    @model_validator(mode="after")
    def _preference_only_when_ok(self) -> "JudgeOutcome":
        if self.status is OutcomeStatus.OK and self.preference is None:
            raise ValueError("status OK requires a preference (A, B or TIE)")
        if self.status is not OutcomeStatus.OK and self.preference is not None:
            raise ValueError(f"status {self.status} must not carry a preference")
        return self

    @property
    def is_valid_verdict(self) -> bool:
        return self.status is OutcomeStatus.OK
