"""Provider-independent judge interface and the single place where judge calls are executed.

Providers only turn a request into raw text (or raise JudgeError). Validation, retries,
input limits and outcome classification happen here, the same way for every provider.
"""

from __future__ import annotations

import random
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol

from gatebench.contracts import JudgeOutcome, OutcomeStatus
from gatebench.judges.prompts import MAX_RENDERED_CHARS
from gatebench.judges.verdict import VERDICT_SCHEMA_VERSION, ParsedVerdict, parse_verdict

InferenceKind = Literal["fake", "live"]
ErrorCategory = Literal[
    "timeout", "connection", "rate_limited", "server_error", "bad_response", "client_error"
]
MAX_RETRY_AFTER_S = 60.0


@dataclass(frozen=True)
class GenerationSettings:
    temperature: float = 0.0
    seed: int = 20261203
    max_tokens: int = 1024  # was 400 until G6; one G4 output looked truncated
    top_p: float = 1.0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ModelInfo:
    provider: str
    model_id: str
    kind: InferenceKind
    model_sha256: str | None = None  # None = unavailable, never guessed
    runtime: str | None = None


@dataclass(frozen=True)
class JudgeRequest:
    item_id: str
    order: int
    messages: tuple[dict[str, str], ...]
    answer_a: str
    answer_b: str
    settings: GenerationSettings
    prompt_version: str
    prompt_sha256: str
    json_schema: dict
    schema_version: str = VERDICT_SCHEMA_VERSION
    repeat: int = 0

    @property
    def n_chars(self) -> int:
        return sum(len(m["content"]) for m in self.messages)


@dataclass(frozen=True)
class RawCompletion:
    text: str
    prompt_tokens: int | None = None  # None = provider did not report it
    completion_tokens: int | None = None
    inference_ms: float | None = None  # provider-reported compute time, if any
    pacing_wait_s: float = 0.0  # deliberate wait before sending (rate-limit pacing)
    provider_meta: dict = field(default_factory=dict)


class JudgeError(Exception):
    def __init__(
        self,
        category: ErrorCategory,
        message: str = "",
        *,
        retryable: bool,
        retry_after_s: float | None = None,
    ):
        super().__init__(f"{category}: {message}")
        self.category = category
        self.retryable = retryable
        self.retry_after_s = retry_after_s
        self.pacing_wait_s = 0.0  # set by an adapter that waited before the failed attempt


class Judge(Protocol):
    def model_info(self) -> ModelInfo: ...

    def complete(self, request: JudgeRequest) -> RawCompletion: ...


@dataclass(frozen=True)
class JudgeCall:
    """Everything recorded about one judge request (including all its retries)."""

    call_id: str
    item_id: str
    order: int
    repeat: int
    outcome: JudgeOutcome
    kind: InferenceKind
    provider: str
    model_id: str
    model_sha256: str | None
    prompt_version: str
    prompt_sha256: str
    schema_version: str
    settings: dict
    raw_text: str | None
    invalid_reason: str | None
    evidence_verified: bool | None
    unverified_quotes: int
    error_category: str | None
    attempts: int  # provider calls made (0 when rejected before calling)
    latency_ms: float  # wall clock including retries and backoff, without pacing waits
    inference_ms: float | None
    prompt_tokens: int | None
    completion_tokens: int | None
    started_at: str
    finished_at: str
    cache_hit: bool = False
    cached_live_latency_ms: float | None = None  # live latency of the original call, on hits
    attempt_errors: tuple[str, ...] = ()  # one entry per failed attempt, retried ones included
    finish_reason: str | None = None  # None = not reported, or a cache hit (not cached)
    pacing_wait_ms: float = 0.0


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def call_judge(
    judge: Judge,
    request: JudgeRequest,
    *,
    max_retries: int = 2,
    base_backoff_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.perf_counter,
    rand: Callable[[], float] = random.random,
) -> JudgeCall:
    """Execute one request with bounded retries. Never raises for provider failures.

    Backoff uses "full jitter": a uniform random wait in [0, base * 2**(attempt-1)], so many
    clients that failed together do not retry in lockstep. Retry-After (capped) is a floor.
    """
    info = judge.model_info()
    started, t0 = _now(), clock()
    attempts, raw, error_category, error_message = 0, None, None, ""
    attempt_errors: list[str] = []
    pacing_s = 0.0
    outcome: JudgeOutcome
    parsed = None

    if request.n_chars > MAX_RENDERED_CHARS:
        outcome = JudgeOutcome(
            status=OutcomeStatus.ABSTAIN, detail=f"input_too_large: {request.n_chars} chars"
        )
    else:
        while True:
            attempts += 1
            try:
                raw = judge.complete(request)
                pacing_s += raw.pacing_wait_s
                break
            except JudgeError as exc:
                error_category, error_message = exc.category, str(exc)
                attempt_errors.append(error_message)
                pacing_s += exc.pacing_wait_s
                if not exc.retryable or attempts > max_retries:
                    raw = None
                    break
                wait = base_backoff_s * 2 ** (attempts - 1) * rand()
                if exc.retry_after_s is not None:
                    wait = max(wait, min(exc.retry_after_s, MAX_RETRY_AFTER_S))
                sleep(wait)
        if raw is None:
            outcome = JudgeOutcome(
                status=OutcomeStatus.EXECUTION_ERROR,
                detail=f"{error_category} after {attempts} attempt(s); last: {error_message}",
            )
        else:
            error_category = None
            parsed = parse_verdict(raw.text, request.answer_a, request.answer_b)
            outcome = parsed.outcome

    return build_call(
        info,
        request,
        outcome=outcome,
        parsed=parsed,
        raw=raw,
        error_category=error_category,
        attempts=attempts,
        latency_ms=round((clock() - t0 - pacing_s) * 1000, 3),
        started_at=started,
        attempt_errors=tuple(attempt_errors),
        pacing_wait_ms=round(pacing_s * 1000, 3),
    )


def build_call(
    info: ModelInfo,
    request: JudgeRequest,
    *,
    outcome: JudgeOutcome,
    parsed: ParsedVerdict | None,
    raw: RawCompletion | None,
    error_category: str | None,
    attempts: int,
    latency_ms: float,
    started_at: str,
    cache_hit: bool = False,
    cached_live_latency_ms: float | None = None,
    attempt_errors: tuple[str, ...] = (),
    pacing_wait_ms: float = 0.0,
) -> JudgeCall:
    """Assemble the call record; shared by live execution and cache replay."""
    finish_reason = raw.provider_meta.get("finish_reason") if raw else None
    return JudgeCall(
        call_id=uuid.uuid4().hex,
        item_id=request.item_id,
        order=request.order,
        repeat=request.repeat,
        outcome=outcome,
        kind=info.kind,
        provider=info.provider,
        model_id=info.model_id,
        model_sha256=info.model_sha256,
        prompt_version=request.prompt_version,
        prompt_sha256=request.prompt_sha256,
        schema_version=request.schema_version,
        settings=request.settings.to_dict(),
        raw_text=raw.text if raw else None,
        invalid_reason=parsed.invalid_reason if parsed else None,
        evidence_verified=parsed.evidence_verified if parsed else None,
        unverified_quotes=parsed.unverified_quotes if parsed else 0,
        error_category=error_category,
        attempts=attempts,
        latency_ms=latency_ms,
        inference_ms=raw.inference_ms if raw else None,
        prompt_tokens=raw.prompt_tokens if raw else None,
        completion_tokens=raw.completion_tokens if raw else None,
        started_at=started_at,
        finished_at=_now(),
        cache_hit=cache_hit,
        cached_live_latency_ms=cached_live_latency_ms,
        attempt_errors=attempt_errors,
        finish_reason=finish_reason if isinstance(finish_reason, str) else None,
        pacing_wait_ms=pacing_wait_ms,
    )
