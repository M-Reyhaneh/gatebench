"""Runs of the gate validation study (docs/PROTOCOL_v0.8.md). Makes REAL provider calls (free tier).

Usage: uv run python scripts/validation_run.py PHASE --cap N

PHASE: dev-1, dev-2, dev-3 (corrected baseline, 26 dev scenarios) or final (8 runs x 100 scenarios).
N is the number of provider attempts all phases together may have used when it stops.
Running a phase again resumes it. For `final` only progress is printed, never a result.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from g7_test_run import HOST, MIN_INTERVAL_S, MODEL, git
from g8_run import Unit, answers, load_cases, read_log, run_units

from gatebench import cli
from gatebench.budget import BudgetedJudge, CostLedger
from gatebench.support_checks import check_response
from gatebench.support_contracts import SupportCase
from gatebench.support_prompts import ASSISTANT_SCHEMA, case_context
from gatebench.validation_prompts import RUNS, system_prompt

DATA = Path("data/track_b/validation")
LOG_PATH = Path("runs/validation/attempts.jsonl")
MAX_ATTEMPTS = 1150  # all phases together
PHASES = ("dev-1", "dev-2", "dev-3", "final")


def dev_cases() -> list[SupportCase]:
    lines = (DATA / "dev_extra_cases.jsonl").read_text(encoding="utf-8").splitlines()
    return load_cases("dev_cases.jsonl") + [SupportCase.model_validate_json(x) for x in lines]


def plan(phase: str) -> list[Unit]:
    """All runs of one scenario together, so a slow change of the model hits them equally."""
    runs, cases = (RUNS, load_cases("cases.jsonl")) if phase == "final" else (["A"], dev_cases())
    prompts = {run: system_prompt(run) for run in runs}
    return [
        Unit(
            f"{phase}/{run}/{case.case_id}",
            (
                {"role": "system", "content": prompts[run]},
                {"role": "user", "content": case_context(case)},
            ),
            ASSISTANT_SCHEMA,
        )
        for case in cases
        for run in runs
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=PHASES)
    parser.add_argument("--cap", type=int, required=True)
    args = parser.parse_args()
    if git("status", "--porcelain"):
        raise SystemExit("Refused: the working tree has uncommitted changes.")
    units = plan(args.phase)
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
    if args.phase != "final":
        for case in dev_cases():
            row = done.get(f"{args.phase}/A/{case.case_id}")
            found = sorted(check_response(case, row["text"])) if row else "no answer"
            print(f"{case.case_id:14} {found or 'ok'}")


if __name__ == "__main__":
    main()
