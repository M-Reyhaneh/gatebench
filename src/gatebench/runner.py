"""Resumable, capped judge runs over a manifest subset (Track A).

Each unit (item, order, repeat) is executed at most once successfully. Its result and the
attempt counters are committed in one SQLite transaction, so an interrupted run can be resumed
with the same run id without repeating completed units. Units that ended in an execution error
are retried on resume, within the caps.

Caps: the per-run cap counts every provider attempt (fake or live, retries included; cache
hits cost nothing). The global Track A cap (protocol v0.4) counts live attempts only.
The dollar cap lives in budget.py (BudgetedJudge); when it refuses an attempt the run stops
with status `budget_capped`.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from pathlib import Path

from gatebench.budget import BudgetExceeded
from gatebench.cache import JudgeCache, call_with_cache
from gatebench.contracts import OutcomeStatus
from gatebench.data.mtbench import HumanVote, ItemKey, Message, item_conversations
from gatebench.evaluation import SealedSplitError
from gatebench.judges.base import GenerationSettings, Judge, JudgeCall, JudgeRequest
from gatebench.judges.prompts import PromptTemplate, render_item
from gatebench.judges.verdict import VERDICT_SCHEMA_VERSION, verdict_json_schema
from gatebench.split import item_id, parse_item_id, split_of, verify_manifest

TRACK_A_GLOBAL_CAP = 1600  # protocol v0.4 (was 700)
DEFAULT_RUN_DB = Path("runs/runs.sqlite")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts_used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_units (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    item_id TEXT NOT NULL,
    ord INTEGER NOT NULL,
    rep INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'done', 'error')),
    call_json TEXT,
    PRIMARY KEY (run_id, item_id, ord, rep)
);
CREATE TABLE IF NOT EXISTS budget (
    track TEXT PRIMARY KEY,
    live_attempts INTEGER NOT NULL
);
"""


class RunConfigError(ValueError):
    pass


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    subset: str
    call_cap: int
    orders: tuple[int, ...] = (1, 2)
    repeats: int = 1
    bypass_cache: bool = False
    max_retries: int = 2
    settings: GenerationSettings = field(default_factory=GenerationSettings)

    def __post_init__(self) -> None:
        if not self.orders or not set(self.orders) <= {1, 2}:
            raise RunConfigError("orders must be a non-empty subset of {1, 2}")
        if self.repeats < 1 or self.call_cap < 1:
            raise RunConfigError("repeats and call_cap must be >= 1")
        if self.repeats > 1 and not self.bypass_cache:
            raise RunConfigError("repeats > 1 requires bypass_cache (cache hits are not repeats)")

    def to_dict(self) -> dict:
        d = asdict(self)
        d["orders"] = list(self.orders)
        return d


@dataclass(frozen=True)
class RunItem:
    item_id: str
    key: ItemKey
    conv_first: tuple[Message, ...]
    conv_second: tuple[Message, ...]
    reference: str = ""  # note shown to the judge (stage G7.2, experiment E2)


def items_for_subset(
    votes: Sequence[HumanVote], manifest: dict, subset: str, *, allow_test: bool = False
) -> list[RunItem]:
    """Items of a manifest subset. Test subsets are sealed unless explicitly unlocked."""
    verify_manifest(manifest)
    if subset not in manifest["subsets"]:
        raise RunConfigError(f"unknown subset {subset!r}")
    keys = sorted(parse_item_id(i) for i in manifest["subsets"][subset])
    if not allow_test and any(split_of(manifest, k[0]) == "test" for k in keys):
        raise SealedSplitError(f"subset {subset!r} is sealed until the protocol is frozen")
    convs = item_conversations(votes)
    return [RunItem(item_id(k), k, *convs[k]) for k in keys]


def call_to_dict(call: JudgeCall) -> dict:
    d = {f.name: getattr(call, f.name) for f in fields(call)}
    d["outcome"] = call.outcome.model_dump(mode="json")
    return d


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class RunStore:
    def __init__(self, path: Path | str = DEFAULT_RUN_DB):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path))
        self._db.executescript(_SCHEMA)
        self._db.commit()

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> RunStore:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def begin(self, spec: RunSpec, fingerprint: str, units: Sequence[tuple[str, int, int]]) -> bool:
        """Create the run or validate a resume. Returns True when resuming."""
        row = self._db.execute(
            "SELECT fingerprint FROM runs WHERE run_id = ?", (spec.run_id,)
        ).fetchone()
        with self._db:
            if row is None:
                self._db.execute(
                    "INSERT INTO runs VALUES (?, ?, ?, 'running', 0, ?, ?)",
                    (spec.run_id, fingerprint, json.dumps(spec.to_dict()), _now(), _now()),
                )
                self._db.executemany(
                    "INSERT INTO run_units VALUES (?, ?, ?, ?, 'pending', NULL)",
                    [(spec.run_id, i, o, r) for i, o, r in units],
                )
                return False
            if row[0] != fingerprint:
                raise RunConfigError(
                    f"run {spec.run_id!r} exists with a different configuration; use a new run id"
                )
            self._db.execute(
                "UPDATE runs SET status = 'running', updated_at = ? WHERE run_id = ?",
                (_now(), spec.run_id),
            )
            return True

    def open_units(self, run_id: str) -> list[tuple[str, int, int]]:
        return self._db.execute(
            "SELECT item_id, ord, rep FROM run_units WHERE run_id = ? AND state != 'done'"
            " ORDER BY rep, item_id, ord",
            (run_id,),
        ).fetchall()

    def attempts_used(self, run_id: str) -> int:
        return self._db.execute(
            "SELECT attempts_used FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()[0]

    def live_attempts(self, track: str = "track_a") -> int:
        row = self._db.execute(
            "SELECT live_attempts FROM budget WHERE track = ?", (track,)
        ).fetchone()
        return row[0] if row else 0

    def record(self, run_id: str, call: JudgeCall, *, track: str = "track_a") -> None:
        state = "error" if call.outcome.status is OutcomeStatus.EXECUTION_ERROR else "done"
        with self._db:  # one transaction: unit result + counters
            self._db.execute(
                "UPDATE run_units SET state = ?, call_json = ?"
                " WHERE run_id = ? AND item_id = ? AND ord = ? AND rep = ?",
                (
                    state,
                    json.dumps(call_to_dict(call)),
                    run_id,
                    call.item_id,
                    call.order,
                    call.repeat,
                ),
            )
            self._db.execute(
                "UPDATE runs SET attempts_used = attempts_used + ?, updated_at = ?"
                " WHERE run_id = ?",
                (call.attempts, _now(), run_id),
            )
            if call.kind == "live" and call.attempts:
                self._db.execute(
                    "INSERT INTO budget VALUES (?, ?) ON CONFLICT(track)"
                    " DO UPDATE SET live_attempts = live_attempts + excluded.live_attempts",
                    (track, call.attempts),
                )

    def set_status(self, run_id: str, status: str) -> None:
        with self._db:
            self._db.execute(
                "UPDATE runs SET status = ?, updated_at = ? WHERE run_id = ?",
                (status, _now(), run_id),
            )

    def status(self, run_id: str) -> str:
        return self._db.execute("SELECT status FROM runs WHERE run_id = ?", (run_id,)).fetchone()[0]

    def calls(self, run_id: str) -> list[dict]:
        rows = self._db.execute(
            "SELECT call_json FROM run_units WHERE run_id = ? AND call_json IS NOT NULL"
            " ORDER BY rep, item_id, ord",
            (run_id,),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]


def run_fingerprint(spec: RunSpec, judge: Judge, template: PromptTemplate) -> str:
    info = judge.model_info()
    payload = {
        "spec": {k: v for k, v in spec.to_dict().items() if k != "call_cap"},
        "model": asdict(info),
        "prompt": [template.version, template.sha256],
        "schema": VERDICT_SCHEMA_VERSION,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: str  # completed | incomplete | capped | budget_capped
    resumed: bool
    calls: list[dict]


def execute_run(
    spec: RunSpec,
    items: Sequence[RunItem],
    judge: Judge,
    template: PromptTemplate,
    store: RunStore,
    cache: JudgeCache | None,
    *,
    global_cap: int = TRACK_A_GLOBAL_CAP,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.perf_counter,
) -> RunResult:
    by_id = {it.item_id: it for it in items}
    units = [(it.item_id, o, r) for r in range(spec.repeats) for it in items for o in spec.orders]
    resumed = store.begin(spec, run_fingerprint(spec, judge, template), units)
    live = judge.model_info().kind == "live"
    schema = verdict_json_schema()
    status = "completed"

    for iid, order, rep in store.open_units(spec.run_id):
        remaining = spec.call_cap - store.attempts_used(spec.run_id)
        if live:
            remaining = min(remaining, global_cap - store.live_attempts())
        if remaining <= 0:
            status = "capped"
            break
        it = by_id[iid]
        rendered = render_item(
            template,
            it.conv_first,
            it.conv_second,
            turn=it.key[3],
            order=order,
            reference=it.reference,
        )
        request = JudgeRequest(
            item_id=iid,
            order=order,
            messages=rendered.messages,
            answer_a=rendered.answer_a,
            answer_b=rendered.answer_b,
            settings=spec.settings,
            prompt_version=template.version,
            prompt_sha256=template.sha256,
            json_schema=schema,
            repeat=rep,
        )
        try:
            call = call_with_cache(
                judge,
                request,
                cache,
                bypass=spec.bypass_cache,
                sleep=sleep,
                clock=clock,
                max_retries=max(0, min(spec.max_retries, remaining - 1)),
            )
        except BudgetExceeded:
            # Raised before sending. Earlier failed attempts of this unit are in the cost
            # ledger but not in attempts_used, because the unit has no call record.
            status = "budget_capped"
            break
        store.record(spec.run_id, call)

    if status not in ("capped", "budget_capped") and store.open_units(spec.run_id):
        status = "incomplete"  # execution errors remain; resume to retry them
    store.set_status(spec.run_id, status)
    return RunResult(spec.run_id, status, resumed, store.calls(spec.run_id))
