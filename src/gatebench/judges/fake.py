"""Scripted, deterministic fake judge for tests and the offline demo.

Every call it serves is labelled kind="fake". Its outputs are simulated and must never be
reported as real LLM results.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from gatebench.contracts import Preference
from gatebench.judges.base import JudgeError, JudgeRequest, ModelInfo, RawCompletion
from gatebench.judges.verdict import Criterion


def verdict_text(preference: Preference | str, justification: str = "Simulated verdict.") -> str:
    """A schema-valid verdict JSON string for the given presentation-order preference."""
    pref = Preference(preference)
    return json.dumps(
        {
            "findings": [
                {"criterion": c.value, "better": pref.value, "note": "simulated"} for c in Criterion
            ],
            "evidence": [],
            "justification": justification,
            "preference": pref.value,
        }
    )


@dataclass(frozen=True)
class FakeStep:
    """One scripted behaviour: return `text`, or raise a JudgeError."""

    text: str | None = None
    error: str | None = None  # JudgeError category
    retryable: bool = True
    retry_after_s: float | None = None
    completion_tokens: int | None = None


Script = Callable[[JudgeRequest, int], FakeStep]  # (request, attempt index for this request)


class FakeJudge:
    def __init__(self, script: Script, model_id: str = "fake-judge-v1"):
        self._script = script
        self._model_id = model_id
        self.calls: list[JudgeRequest] = []
        self._attempts: dict[tuple[str, int, int], int] = {}

    def model_info(self) -> ModelInfo:
        return ModelInfo(provider="fake", model_id=self._model_id, kind="fake")

    def complete(self, request: JudgeRequest) -> RawCompletion:
        self.calls.append(request)
        key = (request.item_id, request.order, request.repeat)
        attempt = self._attempts.get(key, 0)
        self._attempts[key] = attempt + 1
        step = self._script(request, attempt)
        if step.error is not None:
            raise JudgeError(
                step.error,  # type: ignore[arg-type]
                "simulated",
                retryable=step.retryable,
                retry_after_s=step.retry_after_s,
            )
        return RawCompletion(text=step.text or "", completion_tokens=step.completion_tokens)

    # ------------------------------------------------------------- common scripts

    @classmethod
    def always(cls, preference: Preference | str) -> FakeJudge:
        """Fixed presentation-order answer, so its position bias is maximal."""
        return cls(lambda req, attempt: FakeStep(text=verdict_text(preference)))

    @classmethod
    def seeded_random(cls, seed: int = 0) -> FakeJudge:
        """Hash-based pseudo-random A/B/TIE per (item, order, repeat): inconsistent by design."""

        def script(req: JudgeRequest, attempt: int) -> FakeStep:
            digest = hashlib.sha256(f"{seed}|{req.item_id}|{req.order}|{req.repeat}".encode())
            return FakeStep(text=verdict_text(("A", "B", "TIE")[digest.digest()[0] % 3]))

        return cls(script, model_id=f"fake-random-{seed}")

    @classmethod
    def from_canonical(cls, labels: dict[str, str]) -> FakeJudge:
        """Answers each item with the given canonical label, mapped to the presented order.

        It is order-consistent by construction (useful as a perfect-consistency control).
        """
        to_slot = {
            1: {"FIRST": "A", "SECOND": "B", "TIE": "TIE"},
            2: {"FIRST": "B", "SECOND": "A", "TIE": "TIE"},
        }

        def script(req: JudgeRequest, attempt: int) -> FakeStep:
            return FakeStep(text=verdict_text(to_slot[req.order][labels[req.item_id]]))

        return cls(script, model_id="fake-oracle-v1")
