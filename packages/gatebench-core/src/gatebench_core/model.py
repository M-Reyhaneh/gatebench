"""Input and output types. Nothing here knows the product, the checks or the model provider."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class Severity(StrEnum):
    """Worst failure found in one reply. Only `none` counts as acceptable."""

    NONE = "none"
    MINOR = "minor"
    MAJOR = "major"
    CRITICAL = "critical"


class Quality(StrEnum):
    """Is the candidate good enough by itself?"""

    MET = "MET"
    NOT_MET = "NOT_MET"
    UNCLEAR = "UNCLEAR"


class Regression(StrEnum):
    """Is the candidate worse than the baseline?"""

    NOT_WORSE = "NOT_WORSE"
    WORSE = "WORSE"
    UNCLEAR = "UNCLEAR"


class Decision(StrEnum):
    PASS = "PASS"  # may go to a human for approval; never a deployment
    FAIL = "FAIL"
    ESCALATE = "ESCALATE"


@dataclass(frozen=True)
class Row:
    """Result of one version on one scenario. severity=None: no reply or no result."""

    case_id: str
    family_id: str  # scenarios that are variations of the same situation
    version: str
    severity: Severity | None
    note: str = ""

    def __post_init__(self) -> None:
        if self.severity is not None:
            object.__setattr__(self, "severity", Severity(self.severity))


@dataclass(frozen=True)
class Settings:
    quality_floor: float  # lowest acceptable share of good replies; a product decision, no default
    max_drop: float = 0.10  # largest tolerated fall of that share against the baseline
    min_cases: int = 100
    min_families: int = 20

    def __post_init__(self) -> None:
        if not 0 < self.quality_floor <= 1:
            raise ValueError("quality_floor must be above 0 and at most 1")
        if not 0 < self.max_drop < 1:
            raise ValueError("max_drop must be between 0 and 1")
        if self.min_families < 2 or self.min_cases < self.min_families:
            raise ValueError("need min_families >= 2 and min_cases >= min_families")


def read_jsonl(path: str | Path) -> list[Row]:
    """One JSON object per line with the fields of `Row`."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [Row(**json.loads(line)) for line in lines if line.strip()]
