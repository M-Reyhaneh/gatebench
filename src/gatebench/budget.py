"""Persistent dollar budget: a SQLite cost ledger and a judge wrapper that checks the cap first.

Before every provider attempt (retries included) the worst-case cost is reserved:
    input bound x input price + max_tokens x output price.
If spent + open reservations + this attempt would exceed the cap, BudgetExceeded is raised and
nothing is sent. After the attempt the reservation is settled with the cost from the reported
usage; with no usage (errors, timeouts, missing fields) the worst case is kept (fail closed).

The dollar cap is separate from the call-count caps in runner.py: a call count does not know
how long the prompts are or what a token costs.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from gatebench.judges.base import Judge, JudgeError, JudgeRequest, ModelInfo, RawCompletion
from gatebench.pricing import NANO_PER_USD, Price, price_for

HARD_CAP_USD = Decimal("15")  # whole project (user decision 2026-12-16)
DEFAULT_LEDGER_PATH = Path("runs/cost_ledger.sqlite")
# Chat templates add role markers and separators. Generous margins; the byte bound below
# already overestimates real prompts several times (G2 item: 2,555 bytes vs 557 tokens).
MESSAGE_OVERHEAD_TOKENS = 16
REQUEST_OVERHEAD_TOKENS = 16

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cost_ledger (
    attempt_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    settled_at TEXT,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    item_id TEXT,
    state TEXT NOT NULL CHECK (state IN ('reserved', 'settled')),
    input_nano_per_token INTEGER NOT NULL,
    output_nano_per_token INTEGER NOT NULL,
    price_tier TEXT NOT NULL,
    price_verified_on TEXT NOT NULL,
    reserved_nano INTEGER NOT NULL,
    actual_nano INTEGER,
    prompt_tokens INTEGER,
    output_tokens INTEGER,
    cost_basis TEXT CHECK (cost_basis IN ('usage', 'worst_case')),
    exceeded_reservation INTEGER NOT NULL DEFAULT 0
)
"""
# Settled rows count their actual cost; open reservations count their worst case.
_COMMITTED = "CASE state WHEN 'settled' THEN actual_nano ELSE reserved_nano END"


class BudgetExceeded(Exception):
    pass


def usd(nano: int) -> str:
    return f"${Decimal(nano) / NANO_PER_USD:.6f}"


def input_token_bound(messages: Iterable[dict[str, str]]) -> int:
    """Upper bound on prompt tokens without a tokenizer (user decision A, 2026-12-19).

    Byte-level tokenizers never emit a token shorter than one byte, so UTF-8 bytes bound the
    content tokens; fixed overheads cover the chat template.
    """
    messages = list(messages)
    content = sum(len(m["content"].encode("utf-8")) for m in messages)
    return content + MESSAGE_OVERHEAD_TOKENS * len(messages) + REQUEST_OVERHEAD_TOKENS


def output_tokens(raw: RawCompletion) -> int | None:
    """Billed output tokens. total - prompt also covers thinking tokens left out of completion."""
    if raw.completion_tokens is None:
        return None
    total = raw.provider_meta.get("total_tokens")
    if isinstance(total, int) and raw.prompt_tokens is not None:
        return max(raw.completion_tokens, total - raw.prompt_tokens)
    return raw.completion_tokens


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class LedgerSummary:
    cap_nano: int
    settled_nano: int
    open_reserved_nano: int
    settled_calls: int
    open_calls: int
    worst_case_calls: int  # settled without usage: charged the full reservation
    exceeded_calls: int  # actual cost above the reservation (worst-case bound was wrong)
    by_model: list[tuple[str, str, int, int]]  # provider, model, calls, committed nano

    @property
    def remaining_nano(self) -> int:
        return self.cap_nano - self.settled_nano - self.open_reserved_nano


class CostLedger:
    def __init__(self, path: Path | str = DEFAULT_LEDGER_PATH, *, cap_usd: Decimal = HARD_CAP_USD):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Autocommit mode: transactions are opened explicitly with BEGIN IMMEDIATE, which takes
        # the write lock before the cap is read, so two processes cannot both pass the check.
        self._db = sqlite3.connect(str(path), isolation_level=None)
        self._db.execute(_SCHEMA)
        self.cap_nano = int(cap_usd * NANO_PER_USD)

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> CostLedger:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def committed_nano(self) -> int:
        return self._db.execute(
            f"SELECT COALESCE(SUM({_COMMITTED}), 0) FROM cost_ledger"
        ).fetchone()[0]

    def reserve(
        self,
        attempt_id: str,
        *,
        info: ModelInfo,
        price: Price,
        worst_nano: int,
        item_id: str | None = None,
    ) -> None:
        """Reserve the worst case or raise BudgetExceeded. A repeated attempt_id is a no-op."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            if self._db.execute(
                "SELECT 1 FROM cost_ledger WHERE attempt_id = ?", (attempt_id,)
            ).fetchone():
                self._db.execute("COMMIT")
                return
            committed = self.committed_nano()
            if committed + worst_nano > self.cap_nano:
                raise BudgetExceeded(
                    f"budget cap {usd(self.cap_nano)} would be exceeded: committed"
                    f" {usd(committed)} + this attempt's worst case {usd(worst_nano)}"
                )
            self._db.execute(
                "INSERT INTO cost_ledger (attempt_id, created_at, provider, model_id, item_id,"
                " state, input_nano_per_token, output_nano_per_token, price_tier,"
                " price_verified_on, reserved_nano) VALUES (?,?,?,?,?,'reserved',?,?,?,?,?)",
                (
                    attempt_id,
                    _now(),
                    info.provider,
                    info.model_id,
                    item_id,
                    price.input_nano_per_token,
                    price.output_nano_per_token,
                    price.tier,
                    price.verified_on,
                    worst_nano,
                ),
            )
            self._db.execute("COMMIT")
        except BaseException:
            self._db.execute("ROLLBACK")
            raise

    def settle(
        self, attempt_id: str, *, prompt_tokens: int | None, output_tokens: int | None
    ) -> None:
        """Replace the reservation with the real cost. Settling twice changes nothing."""
        row = self._db.execute(
            "SELECT reserved_nano, input_nano_per_token, output_nano_per_token FROM cost_ledger"
            " WHERE attempt_id = ? AND state = 'reserved'",
            (attempt_id,),
        ).fetchone()
        if row is None:
            return
        reserved, in_nano, out_nano = row
        if prompt_tokens is None or output_tokens is None:
            actual, basis = reserved, "worst_case"  # user decision C, 2026-12-19
        else:
            actual, basis = prompt_tokens * in_nano + output_tokens * out_nano, "usage"
        self._db.execute(
            "UPDATE cost_ledger SET state = 'settled', settled_at = ?, actual_nano = ?,"
            " prompt_tokens = ?, output_tokens = ?, cost_basis = ?, exceeded_reservation = ?"
            " WHERE attempt_id = ? AND state = 'reserved'",
            (
                _now(),
                actual,
                prompt_tokens,
                output_tokens,
                basis,
                int(actual > reserved),
                attempt_id,
            ),
        )

    def summary(self) -> LedgerSummary:
        settled, n_settled, worst, exceeded = self._db.execute(
            "SELECT COALESCE(SUM(actual_nano), 0), COUNT(*),"
            " COALESCE(SUM(cost_basis = 'worst_case'), 0), COALESCE(SUM(exceeded_reservation), 0)"
            " FROM cost_ledger WHERE state = 'settled'"
        ).fetchone()
        open_nano, n_open = self._db.execute(
            "SELECT COALESCE(SUM(reserved_nano), 0), COUNT(*) FROM cost_ledger"
            " WHERE state = 'reserved'"
        ).fetchone()
        by_model = self._db.execute(
            f"SELECT provider, model_id, COUNT(*), SUM({_COMMITTED}) FROM cost_ledger"
            " GROUP BY provider, model_id ORDER BY provider, model_id"
        ).fetchall()
        return LedgerSummary(
            cap_nano=self.cap_nano,
            settled_nano=settled,
            open_reserved_nano=open_nano,
            settled_calls=n_settled,
            open_calls=n_open,
            worst_case_calls=worst,
            exceeded_calls=exceeded,
            by_model=[tuple(r) for r in by_model],
        )


def render_summary(s: LedgerSummary) -> str:
    lines = [
        f"Budget cap:          {usd(s.cap_nano)}",
        f"Spent (settled):     {usd(s.settled_nano)} over {s.settled_calls} attempt(s)",
        f"Open reservations:   {usd(s.open_reserved_nano)} over {s.open_calls} attempt(s)",
        f"Remaining:           {usd(s.remaining_nano)}",
        f"Charged worst case:  {s.worst_case_calls} attempt(s) (no usage reported)",
        f"Above reservation:   {s.exceeded_calls} attempt(s)",
    ]
    for provider, model, calls, nano in s.by_model:
        lines.append(f"  {provider} {model}: {calls} attempt(s), {usd(nano)}")
    lines.append("Costs use the price table in pricing.py; see each row's tier and date.")
    return "\n".join(lines)


class BudgetedJudge:
    """Wraps a live judge so every attempt is reserved, capped and settled in the ledger."""

    def __init__(self, judge: Judge, ledger: CostLedger, price: Price | None = None):
        info = judge.model_info()
        self._judge = judge
        self._ledger = ledger
        self._price = price or price_for(info.provider, info.model_id)  # unknown price: refuse

    def model_info(self) -> ModelInfo:
        return self._judge.model_info()

    def complete(self, request: JudgeRequest) -> RawCompletion:
        attempt_id = uuid.uuid4().hex
        worst = self._price.cost_nano(
            input_token_bound(request.messages), request.settings.max_tokens
        )
        self._ledger.reserve(
            attempt_id,
            info=self.model_info(),
            price=self._price,
            worst_nano=worst,
            item_id=request.item_id,
        )
        try:
            raw = self._judge.complete(request)
        except JudgeError:
            self._ledger.settle(attempt_id, prompt_tokens=None, output_tokens=None)
            raise
        self._ledger.settle(
            attempt_id, prompt_tokens=raw.prompt_tokens, output_tokens=output_tokens(raw)
        )
        return raw
