"""Run one arm of the exploratory G7.2 study on dev. Makes REAL provider calls (free tier).

Usage: uv run python scripts/g72_run.py ARM --cap N        ARM is E0r, E1 or E2

N is the total number of provider attempts this arm may have used when it stops, over all days.
Running it again with the same arm resumes it. Design: docs/DESIGN_G7.2.md.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal

from g7_test_run import HOST, MODEL, git

from gatebench import cli
from gatebench.budget import BudgetedJudge, CostLedger
from gatebench.cache import JudgeCache
from gatebench.data import mtbench
from gatebench.data.references import QUESTIONS_PATH, load_references
from gatebench.judges.prompts import load_template
from gatebench.judges.verdict import VERDICT_SCHEMA_VERSION
from gatebench.runner import RunItem, RunSpec, RunStore, execute_run, items_for_subset

MIN_INTERVAL_S = 4.5  # account limit: 15 requests per minute
PHASE_ATTEMPTS = 700  # all G7.2 arms together
PHASE_LEDGER_CAP_USD = Decimal("6.14")  # $1.14 used before G7.2 + $5; billed $0 on the free tier
SCHEMA = "verdict-v2"
# (question, turn). 145/2 says only "Not easy to do this"; 101/2 and 142/1 look doubtful to Claude.
# If the user sends a list of wrong notes before E2 starts, it replaces the last two.
UNUSABLE_NOTES = {(145, 2), (101, 2), (142, 1)}

# arm: (dev subset, prompt version, prompt sha256)
ARMS = {
    "E0r": (
        "repeatability",
        "mtbench-pairwise-v2",
        "a8e9e8747c61ba41930a5986ef9a068a8e0d1f442e52e7170aa87e3454aebcbd",
    ),
    "E1": (
        "dev_eval",
        "mtbench-pairwise-v4",
        "b1bb265b8e2b48ff4531ed29b2bf129491850ddb7ec9c88b1973d46794d47dc7",
    ),
    "E2": (
        "dev_eval",
        "mtbench-pairwise-v4-ref",
        "2e35d6dc013a6012eb309c328145522f7d31dbca71c2d830c63559bbb12ef7c6",
    ),
}


def run_id(arm: str) -> str:
    return f"g72-{arm.lower()}"


def usable_notes() -> dict[tuple[int, int], str]:
    pinned = json.loads(cli.CATEGORIES_PATH.read_text(encoding="utf-8"))["sha256"]
    notes = load_references(QUESTIONS_PATH, expected_sha256=pinned)
    return {k: v for k, v in notes.items() if k not in UNUSABLE_NOTES}


def with_notes(items: list[RunItem], notes: dict[tuple[int, int], str]) -> list[RunItem]:
    """Only the items that have a note for the judged turn."""
    keyed = [(it, notes.get((it.key[0], it.key[3]))) for it in items]
    return [replace(it, reference=note) for it, note in keyed if note]


def capped(arm: str, cap: int, used_by_arm: dict[str, int]) -> int:
    """The arm's cap, lowered so that all arms together stay within PHASE_ATTEMPTS."""
    others = sum(n for a, n in used_by_arm.items() if a != arm)
    return min(cap, PHASE_ATTEMPTS - others)


def refuse_unless_fixed(arm: str, judge, template) -> None:
    if git("status", "--porcelain"):
        raise SystemExit("Refused: the working tree has uncommitted changes.")
    info = judge.model_info()
    got = (info.model_id, info.provider, template.sha256, VERDICT_SCHEMA_VERSION)
    if got != (MODEL, HOST, ARMS[arm][2], SCHEMA):
        raise SystemExit(f"Refused: not the configuration of {arm}: {got}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=sorted(ARMS))
    parser.add_argument("--cap", type=int, required=True)
    args = parser.parse_args()
    subset, version, _ = ARMS[args.arm]
    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    items = items_for_subset(votes, manifest, subset)  # dev only: test subsets stay sealed
    if args.arm == "E2":
        items = with_notes(items, usable_notes())
    template = load_template(version=version)
    with (
        cli._live_judge(MIN_INTERVAL_S) as live,
        CostLedger(cli.COST_LEDGER_PATH, cap_usd=PHASE_LEDGER_CAP_USD) as ledger,
        RunStore(cli.RUN_DB_PATH) as store,
        JudgeCache(cli.LIVE_CACHE_PATH) as cache,
    ):
        refuse_unless_fixed(args.arm, live, template)
        started = [a for a in ARMS if store.calls(run_id(a))]
        cap = capped(args.arm, args.cap, {a: store.attempts_used(run_id(a)) for a in started})
        if cap < 1:
            raise SystemExit(f"Refused: the phase cap of {PHASE_ATTEMPTS} attempts is used up.")
        spec = RunSpec(
            run_id=run_id(args.arm),
            subset=subset,
            call_cap=cap,
            bypass_cache=args.arm == "E0r",  # a repeat must be a new call, not a cache hit
        )
        print(f"{cli.LIVE_BANNER}\n{args.arm}: {len(items)} items, 2 orders, cap {cap} attempts")
        result = execute_run(spec, items, BudgetedJudge(live, ledger), template, store, cache)
        attempts, left = store.attempts_used(spec.run_id), len(store.open_units(spec.run_id))
    print(f"Status {result.status}; attempts {attempts}; calls still open {left}")
    print(f"Outcomes {dict(Counter(c['outcome']['status'] for c in result.calls))}")


if __name__ == "__main__":
    main()
