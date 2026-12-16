"""Content-addressed SQLite cache of raw judge completions (stdlib sqlite3).

- Key: sha256 over everything that can change the model's output: provider, model id, model
  file hash, runtime, prompt version + hash, verdict schema version + JSON schema, generation
  settings and the fully rendered messages. Answer order is part of the messages, so the two
  presentation orders never share an entry.
- Stored: raw text and provider metadata only. A hit is re-parsed with the current parser, so
  parser changes apply uniformly to cached and live outputs.
- Cached: schema-valid and invalid outputs (both are real model responses). Execution errors
  and input-size abstentions are never cached.
- Bypass: neither reads nor writes (repeatability and latency experiments).
- Integrity: each row stores a checksum of its content. A mismatching row is a miss and is
  counted; it is never served.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from gatebench.contracts import OutcomeStatus
from gatebench.judges.base import (
    Judge,
    JudgeCall,
    JudgeRequest,
    ModelInfo,
    RawCompletion,
    build_call,
    call_judge,
)
from gatebench.judges.verdict import parse_verdict

CACHE_FORMAT_VERSION = 1
DEFAULT_CACHE_PATH = Path("cache/judge_cache.sqlite")
_CACHEABLE = {OutcomeStatus.OK, OutcomeStatus.INVALID_OUTPUT}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS judge_cache (
    key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    inference_ms REAL,
    live_latency_ms REAL NOT NULL,
    checksum TEXT NOT NULL
)
"""


def _canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def cache_key(info: ModelInfo, request: JudgeRequest) -> str:
    payload = {
        "format": CACHE_FORMAT_VERSION,
        "provider": info.provider,
        "model_id": info.model_id,
        "model_sha256": info.model_sha256,
        "runtime": info.runtime,
        "prompt_version": request.prompt_version,
        "prompt_sha256": request.prompt_sha256,
        "schema_version": request.schema_version,
        "json_schema": request.json_schema,
        "settings": request.settings.to_dict(),
        "messages": list(request.messages),
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _checksum(key: str, raw: RawCompletion, live_latency_ms: float) -> str:
    body = [
        key,
        raw.text,
        raw.prompt_tokens,
        raw.completion_tokens,
        raw.inference_ms,
        live_latency_ms,
    ]
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    writes: int = 0
    bypassed: int = 0
    corrupt: int = 0


class JudgeCache:
    def __init__(self, path: Path | str = DEFAULT_CACHE_PATH):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.execute(_SCHEMA)
        self._db.commit()
        self.stats = CacheStats()

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> JudgeCache:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def get(self, key: str) -> tuple[RawCompletion, float] | None:
        row = self._db.execute(
            "SELECT raw_text, prompt_tokens, completion_tokens, inference_ms, live_latency_ms,"
            " checksum FROM judge_cache WHERE key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return None
        text, p_tok, c_tok, inf_ms, live_ms, checksum = row
        raw = RawCompletion(
            text=text, prompt_tokens=p_tok, completion_tokens=c_tok, inference_ms=inf_ms
        )
        if _checksum(key, raw, live_ms) != checksum:
            self.stats.corrupt += 1
            return None
        return raw, live_ms

    def put(
        self, key: str, info: ModelInfo, request: JudgeRequest, raw: RawCompletion, live_ms: float
    ) -> None:
        with self._db:  # one transaction per write
            self._db.execute(
                "INSERT OR REPLACE INTO judge_cache VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    key,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    info.provider,
                    info.model_id,
                    request.prompt_version,
                    raw.text,
                    raw.prompt_tokens,
                    raw.completion_tokens,
                    raw.inference_ms,
                    live_ms,
                    _checksum(key, raw, live_ms),
                ),
            )
        self.stats.writes += 1

    def __len__(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM judge_cache").fetchone()[0]


def call_with_cache(
    judge: Judge,
    request: JudgeRequest,
    cache: JudgeCache | None,
    *,
    bypass: bool = False,
    clock: Callable[[], float] = time.perf_counter,
    **call_kwargs,
) -> JudgeCall:
    """Serve from cache when allowed, otherwise call the judge and store cacheable outputs."""
    if cache is None or bypass:
        if cache is not None:
            cache.stats.bypassed += 1
        return call_judge(judge, request, clock=clock, **call_kwargs)

    info = judge.model_info()
    key = cache_key(info, request)
    started, t0 = datetime.now(UTC).isoformat(timespec="milliseconds"), clock()
    hit = cache.get(key)
    if hit is not None:
        raw, live_ms = hit
        cache.stats.hits += 1
        parsed = parse_verdict(raw.text, request.answer_a, request.answer_b)
        return build_call(
            info,
            request,
            outcome=parsed.outcome,
            parsed=parsed,
            raw=raw,
            error_category=None,
            attempts=0,
            latency_ms=round((clock() - t0) * 1000, 3),
            started_at=started,
            cache_hit=True,
            cached_live_latency_ms=live_ms,
        )

    cache.stats.misses += 1
    call = call_judge(judge, request, clock=clock, **call_kwargs)
    if call.outcome.status in _CACHEABLE and call.raw_text is not None:
        raw = RawCompletion(
            text=call.raw_text,
            prompt_tokens=call.prompt_tokens,
            completion_tokens=call.completion_tokens,
            inference_ms=call.inference_ms,
        )
        cache.put(key, info, request, raw, call.latency_ms)
    return call
