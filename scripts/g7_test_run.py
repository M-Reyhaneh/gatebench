"""The one REAL test run of Track A (protocol v0.6). Makes provider calls.

Usage: uv run python scripts/g7_test_run.py --cap N

N is the total number of provider attempts this run may have used when it stops, over all days.
Running it again with a higher N resumes the same run. Only progress is printed, never a verdict
or a score; `g7_report.py` refuses to score before the run is finished.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter

from gatebench import cli
from gatebench.budget import BudgetedJudge, CostLedger
from gatebench.cache import JudgeCache
from gatebench.data import mtbench
from gatebench.judges.prompts import load_template
from gatebench.judges.verdict import VERDICT_SCHEMA_VERSION
from gatebench.runner import RunSpec, RunStore, execute_run, items_for_subset

RUN_ID = "g7-test-primary"
SUBSET = "test_primary"
MAX_ATTEMPTS = 800
MIN_INTERVAL_S = 4.5  # account limit: 15 requests per minute
MODEL = "gemini-3.5-flash-lite"
HOST = "generativelanguage.googleapis.com"
SCHEMA = "verdict-v2"
PROMPT = "mtbench-pairwise-v2"
PROMPT_SHA256 = "a8e9e8747c61ba41930a5986ef9a068a8e0d1f442e52e7170aa87e3454aebcbd"
PROTOCOL = "docs/PROTOCOL_v0.6.md"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def refuse_unless_frozen(judge, template) -> None:
    """Everything the protocol fixes must be committed and equal to the frozen values."""
    if git("status", "--porcelain"):
        raise SystemExit("Refused: the working tree has uncommitted changes.")
    if not git("ls-files", PROTOCOL):
        raise SystemExit(f"Refused: {PROTOCOL} is not in git.")
    info = judge.model_info()
    got = (info.model_id, info.provider, template.sha256, VERDICT_SCHEMA_VERSION)
    if got != (MODEL, HOST, PROMPT_SHA256, SCHEMA):
        raise SystemExit(f"Refused: not the frozen configuration: {got}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cap", type=int, required=True)
    cap = parser.parse_args().cap
    if not 1 <= cap <= MAX_ATTEMPTS:
        raise SystemExit(f"--cap must be between 1 and {MAX_ATTEMPTS}")

    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    items = items_for_subset(votes, manifest, SUBSET, allow_test=True)
    template = load_template(version=PROMPT)
    spec = RunSpec(run_id=RUN_ID, subset=SUBSET, call_cap=cap)
    with (
        cli._live_judge(MIN_INTERVAL_S) as live,
        CostLedger(cli.COST_LEDGER_PATH) as ledger,
        RunStore(cli.RUN_DB_PATH) as store,
        JudgeCache(cli.LIVE_CACHE_PATH) as cache,
    ):
        refuse_unless_frozen(live, template)
        print(f"REAL TEST RUN {RUN_ID} at commit {git('rev-parse', '--short', 'HEAD')}")
        result = execute_run(spec, items, BudgetedJudge(live, ledger), template, store, cache)
        used = store.attempts_used(RUN_ID)
        left = len(store.open_units(RUN_ID))
    outcomes = dict(Counter(c["outcome"]["status"] for c in result.calls))
    errors = dict(Counter(c["error_category"] for c in result.calls if c["error_category"]))
    print(f"Status {result.status}; attempts {used}/{MAX_ATTEMPTS}; calls still open {left}")
    print(f"Outcomes {outcomes}; errors {errors}")


if __name__ == "__main__":
    main()
