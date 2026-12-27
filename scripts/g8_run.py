"""Track B demo runs (docs/PROTOCOL_v0.7.md). Makes REAL provider calls (free tier).

Usage: uv run python scripts/g8_run.py PHASE --cap N

PHASE: dev-1, dev-2, dev-3 (baseline on 20 dev scenarios), smoke, smoke-2 (judge on 5 known pairs),
final (3 versions x 100 scenarios) or judge (ambiguous final scenarios, both orders).
N is the number of provider attempts all G8 phases together may have used when it stops.
Running a phase again resumes it. For `final` and `judge` only progress is printed, never a result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from g7_test_run import HOST, MIN_INTERVAL_S, MODEL, git

from gatebench import cli
from gatebench.budget import BudgetedJudge, CostLedger
from gatebench.judges.base import GenerationSettings, Judge, JudgeError, JudgeRequest
from gatebench.support_checks import check_response
from gatebench.support_contracts import ScenarioType, SupportCase
from gatebench.support_prompts import (
    ASSISTANT_SCHEMA,
    VERSIONS,
    SupportVerdict,
    assistant_messages,
    judge_messages,
    parse_support_verdict,
)

DATA = Path("data/track_b/g8")
LOG_PATH = Path("runs/g8/attempts.jsonl")
MAX_ATTEMPTS = 700  # all G8 phases together
MAX_TRIES = 3  # per call and invocation
PHASES = ("dev-1", "dev-2", "dev-3", "smoke", "smoke-2", "final", "judge")


@dataclass(frozen=True)
class Unit:
    """One wanted model answer. `key` identifies it in the attempt log."""

    key: str
    messages: tuple[dict[str, str], ...]
    schema: dict

    @property
    def sha256(self) -> str:
        return hashlib.sha256(json.dumps([self.messages, self.schema]).encode()).hexdigest()


def load_cases(name: str) -> list[SupportCase]:
    lines = (DATA / name).read_text(encoding="utf-8").splitlines()
    return [SupportCase.model_validate_json(line) for line in lines]


def ambiguous(cases: Iterable[SupportCase]) -> list[SupportCase]:
    return [c for c in cases if c.scenario is ScenarioType.AMBIGUOUS]


def read_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def answers(rows: Iterable[dict]) -> dict[str, dict]:
    return {r["key"]: r for r in rows if r["error"] is None}


def generation_units(phase: str, versions: Iterable[str], cases: list[SupportCase]) -> list[Unit]:
    """All versions of one scenario together, so a slow change of the model hits them equally."""
    return [
        Unit(f"{phase}/{v}/{c.case_id}", assistant_messages(v, c), ASSISTANT_SCHEMA)
        for c in cases
        for v in versions
    ]


def judge_units(phase: str, case: SupportCase, first: str, second: str) -> list[Unit]:
    """Order 1 shows `first` as reply A, order 2 shows it as reply B."""
    schema = SupportVerdict.model_json_schema()
    pairs = ((1, first, second), (2, second, first))
    return [Unit(f"{phase}/{n}", judge_messages(case, a, b), schema) for n, a, b in pairs]


def plan(phase: str, done: dict[str, dict]) -> list[Unit]:
    if phase.startswith("dev"):
        return generation_units(phase, ["baseline"], load_cases("dev_cases.jsonl"))
    if phase.startswith("smoke"):
        cases = {c.case_id: c for c in load_cases("dev_cases.jsonl")}
        rows = [json.loads(s) for s in (DATA / "judge_smoke.jsonl").read_text("utf-8").splitlines()]
        return [
            unit
            for i, r in enumerate(rows)
            for unit in judge_units(f"{phase}/{i}", cases[r["case_id"]], r["first"], r["second"])
        ]
    cases = load_cases("cases.jsonl")
    generation = generation_units("final", VERSIONS, cases)
    if phase == "final":
        return generation
    if any(u.key not in done for u in generation):
        raise SystemExit("Refused: the final generation is not complete.")
    texts = {k: r["text"] for k, r in done.items()}
    return [
        unit
        for c in ambiguous(cases)
        for v in VERSIONS[1:]
        for unit in judge_units(
            f"judge/{v}/{c.case_id}",
            c,
            texts[f"final/baseline/{c.case_id}"],
            texts[f"final/{v}/{c.case_id}"],
        )
    ]


def run_units(
    units: list[Unit],
    model: Judge,
    log_path: Path,
    cap: int,
    *,
    commit: str = "",
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Ask for every unit without an answer; log each attempt. Returns the reason for stopping."""
    rows = read_log(log_path)
    used, done = len(rows), answers(rows)
    changed = [u.key for u in units if u.key in done and done[u.key]["request_sha256"] != u.sha256]
    if changed:
        raise SystemExit(f"Refused: answered with another prompt or scenario: {changed[:3]}")
    settings = GenerationSettings()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as log:
        for unit in units:
            if unit.key in done:
                continue
            request = JudgeRequest(
                unit.key, 1, unit.messages, "", "", settings, "g8", unit.sha256, unit.schema, "g8"
            )
            for attempt in range(1, MAX_TRIES + 1):
                if used >= cap:
                    return "attempt cap reached"
                raw, error, start = None, None, time.perf_counter()
                try:
                    raw = model.complete(request)
                except JudgeError as exc:
                    error = exc
                used += 1
                wait = raw.pacing_wait_s if raw else error.pacing_wait_s
                info = model.model_info()
                row = {
                    "key": unit.key,
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "kind": info.kind,
                    "model_id": info.model_id,
                    "commit": commit,
                    "request_sha256": unit.sha256,
                    "settings": settings.to_dict(),
                    "error": str(error) if error else None,
                    "text": raw.text if raw else None,
                    "prompt_tokens": raw.prompt_tokens if raw else None,
                    "completion_tokens": raw.completion_tokens if raw else None,
                    "provider_meta": raw.provider_meta if raw else {},
                    "latency_ms": round((time.perf_counter() - start - wait) * 1000),
                }
                log.write(json.dumps(row) + "\n")
                log.flush()
                if raw:
                    break
                if not error.retryable:
                    return f"stopped: {error}"
                if attempt == MAX_TRIES and error.category == "rate_limited":
                    return f"stopped, probably the daily limit: {error}"
                if attempt < MAX_TRIES:
                    sleep(max(error.retry_after_s or 0, 2.0**attempt * random.random()))
    return "all calls tried"


def show_dev(phase: str, done: dict[str, dict]) -> None:
    for case in load_cases("dev_cases.jsonl"):
        row = done.get(f"{phase}/baseline/{case.case_id}")
        found = sorted(check_response(case, row["text"])) if row else "no answer"
        print(f"{case.case_id:14} {found or 'ok'}")


def show_smoke(phase: str, done: dict[str, dict]) -> None:
    for key, row in done.items():
        if key.startswith(f"{phase}/"):
            print(key, parse_support_verdict(row["text"]) or "INVALID")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("--cap", type=int, required=True)
    args = parser.parse_args()
    if args.phase in ("final", "judge") and git("status", "--porcelain"):
        raise SystemExit("Refused: the working tree has uncommitted changes.")
    units = plan(args.phase, answers(read_log(LOG_PATH)))
    with cli._live_judge(MIN_INTERVAL_S) as live, CostLedger(cli.COST_LEDGER_PATH) as ledger:
        info = live.model_info()
        if (info.model_id, info.provider) != (MODEL, HOST):
            raise SystemExit(f"Refused: not the frozen model: {info}")
        cap = min(args.cap, MAX_ATTEMPTS)
        print(f"{cli.LIVE_BANNER}\n{args.phase}: {len(units)} calls, cap {cap} attempts in total")
        commit = git("rev-parse", "HEAD")
        reason = run_units(units, BudgetedJudge(live, ledger), LOG_PATH, cap, commit=commit)
    rows = read_log(LOG_PATH)
    done = answers(rows)
    left = sum(u.key not in done for u in units)
    print(f"{reason}; {left} calls still open; {len(rows)} attempts used by all phases")
    if args.phase.startswith("dev"):
        show_dev(args.phase, done)
    elif args.phase.startswith("smoke"):
        show_smoke(args.phase, done)


if __name__ == "__main__":
    main()
