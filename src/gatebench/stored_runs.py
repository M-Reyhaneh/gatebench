"""Read stored judge runs and format their numbers for the report scripts. No model calls."""

from __future__ import annotations

from gatebench import cli
from gatebench.contracts import Preference
from gatebench.judges.prompts import to_canonical
from gatebench.runner import RunStore

GEMINI, GPT4 = "Gemini 3.5 Flash-Lite", "GPT-4 (published, 2023)"


def load_calls(run_id: str, max_attempts: int) -> tuple[list[dict], dict]:
    """Calls of a run that is complete or has used all its attempts; otherwise refuse."""
    with RunStore(cli.RUN_DB_PATH) as store:
        if not store.calls(run_id):
            raise SystemExit(f"Refused: no stored calls for {run_id}.")
        left, used = len(store.open_units(run_id)), store.attempts_used(run_id)
        if left and used < max_attempts:
            raise SystemExit(f"Refused: {left} calls of {run_id} are still open; resume the run.")
        return store.calls(run_id), {"run_id": run_id, "attempts": used, "unanswered": left}


def slots_by_item(calls: list[dict], ids: list[str]) -> list[tuple[str | None, str | None]]:
    got = {(c["item_id"], c["order"]): c["outcome"]["preference"] for c in calls}
    return [(got.get((i, 1)), got.get((i, 2))) for i in ids]


def canonical(slot: str | None, order: int) -> str | None:
    return None if slot is None else to_canonical(Preference(slot), order)


def num(x: float | None) -> str:
    return "undefined" if x is None else f"{x:.3f}"


def ci(b: dict, sign: str = "") -> str:
    if b["point"] is None or b["ci95"][0] is None:
        return "undefined"
    low, high = b["ci95"]
    flag = " (unreliable)" if b["unreliable"] else ""
    return f"{b['point']:{sign}.3f} [{low:{sign}.3f}, {high:{sign}.3f}]{flag}"


def frac(b: dict) -> str:
    return f"{b['numerator']:g}/{b['denominator']:g}, {ci(b)}"
