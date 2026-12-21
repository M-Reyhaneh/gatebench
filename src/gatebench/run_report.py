"""Summaries of judge runs: agreement (J1, J2, J2-tie), position bias, reliability, cost."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from collections.abc import Sequence
from decimal import Decimal

from gatebench import metrics as M
from gatebench.baselines import ItemRecord
from gatebench.contracts import Preference
from gatebench.evaluation import evaluate_predictions
from gatebench.judges.prompts import to_canonical
from gatebench.split import item_id

FAKE_BANNER = "FAKE: simulated judge outputs from FakeJudge, not LLM results."
LIVE_BANNER = "REAL RUN: live provider calls through the dollar budget (not a mock)."


def _canonical(call: dict) -> str | None:
    pref = call["outcome"].get("preference")
    return None if pref is None else to_canonical(Preference(pref), call["order"])


def _dist(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    q = sorted(values)
    return {
        "n": len(q),
        "median": round(statistics.median(q), 1),
        "p90": round(q[min(len(q) - 1, int(0.9 * len(q)))], 1),
        "max": round(q[-1], 1),
    }


def _sum_or_unavailable(values: list[int | None]) -> int | str:
    if not values:
        return 0
    return "unavailable" if any(v is None for v in values) else int(sum(values))


def summarize_run(
    calls: Sequence[dict],
    records: Sequence[ItemRecord],
    *,
    run_meta: dict,
    n_resamples: int = 2000,
    seed: int = 20261203,
    live_spend_usd: Decimal | None = None,
) -> dict:
    rep0 = [c for c in calls if c["repeat"] == 0]
    by_unit = {(c["item_id"], c["order"]): c for c in rep0}
    rec_ids = [item_id(r.key) for r in records]

    def pred(iid: str, order: int) -> str | None:
        c = by_unit.get((iid, order))
        return None if c is None else _canonical(c)

    j1 = [pred(i, 1) for i in rec_ids]
    systems = {"J1_single_order1": j1}
    has_swap = any(o == 2 for _, o in by_unit)
    pairs = [(pred(i, 1), pred(i, 2)) for i in rec_ids]
    if has_swap:
        systems["J2_swap_abstain"] = [M.aggregate_swap(a, b) for a, b in pairs]
        systems["J2_swap_tie_sensitivity"] = [M.aggregate_swap(a, b, rule="tie") for a, b in pairs]

    agreement = {
        name: evaluate_predictions(records, preds, n_resamples=n_resamples, seed=seed)
        for name, preds in systems.items()
    }

    bias: dict = {}
    if has_swap:
        sc = M.swap_consistency(pairs)
        fs = M.first_slot_preference([c["outcome"].get("preference") for c in rep0])
        bias = {
            "swap_consistency": {
                "numerator": sc.numerator,
                "denominator": sc.denominator,
                "value": sc.value,
            },
            "first_slot_preference": {
                "numerator": fs.numerator,
                "denominator": fs.denominator,
                "value": fs.value,
            },
        }

    repeat_block: dict = {}
    reps = defaultdict(dict)
    for c in calls:
        if c["order"] == 1:
            reps[c["item_id"]][c["repeat"]] = _canonical(c)
    if any(len(v) > 1 for v in reps.values()):
        series = [[v.get(r) for r in sorted(v)] for v in reps.values()]
        ratio, invalid = M.repeatability(series)
        repeat_block = {
            "stable_items": ratio.numerator,
            "items": ratio.denominator,
            "rate": ratio.value,
            "non_verdicts_among_repeats": invalid,
        }

    live_calls = [c for c in calls if not c["cache_hit"] and c["attempts"] > 0]
    cached = [c for c in calls if c["cache_hit"]]
    kinds = sorted({c["kind"] for c in calls})
    ops = {
        "inference_kinds": kinds,
        "calls": len(calls),
        "outcomes": dict(Counter(c["outcome"]["status"] for c in calls)),
        "invalid_reasons": dict(Counter(c["invalid_reason"] for c in calls if c["invalid_reason"])),
        "error_categories": dict(
            Counter(c["error_category"] for c in calls if c["error_category"])
        ),
        "provider_attempts": sum(c["attempts"] for c in calls),
        "cache_hits": len(cached),
        "evidence_unverified_calls": sum(1 for c in calls if c["evidence_verified"] is False),
        "latency_ms_uncached_calls": _dist([c["latency_ms"] for c in live_calls]),
        "latency_ms_cache_lookups": _dist([c["latency_ms"] for c in cached]),
        "prompt_tokens": _sum_or_unavailable([c["prompt_tokens"] for c in live_calls]),
        "completion_tokens": _sum_or_unavailable([c["completion_tokens"] for c in live_calls]),
        "external_spend_usd": 0.0 if live_spend_usd is None else float(live_spend_usd),
        "external_spend_basis": (
            "no paid provider is configured; local or fake inference only"
            if live_spend_usd is None
            else "cost ledger for this invocation, at the paid-tier price (an upper bound)"
        ),
    }
    return {
        "banner": {"fake": FAKE_BANNER, "live": LIVE_BANNER}.get("".join(kinds)),
        "run": run_meta,
        "n_items": len(records),
        "agreement": agreement,
        "position_bias": bias,
        "repeatability": repeat_block,
        "operations": ops,
    }


def render_markdown(summary: dict) -> str:
    run = summary["run"]
    lines = [f"# Judge run `{run['run_id']}`", ""]
    if summary["banner"]:
        lines += [f"> **{summary['banner']}**", ""]
    lines += [
        f"- Status: **{run['status']}**; subset `{run['subset']}` ({summary['n_items']} items);"
        f" orders {run['orders']}; repeats {run['repeats']}; cache bypass {run['bypass_cache']}",
        f"- Judge: {run['provider']} / `{run['model_id']}` (kind {run['kind']});"
        f" model sha256 {run['model_sha256'] or 'unavailable'}",
        f"- Prompt `{run['prompt_version']}` sha256 `{run['prompt_sha256'][:12]}…`;"
        f" schema `{run['schema_version']}`; settings {run['settings']}",
        "",
        "| System | Coverage | Agreement (covered) | Effective agreement | Kappa | Macro-F1 |",
        "|---|---|---|---|---|---|",
    ]

    def f(r):
        v = r["value"]
        return (
            "undefined" if v is None else f"{v:.3f}"
        ) + f" ({r['numerator']:g}/{r['denominator']:g})"

    for name, e in summary["agreement"].items():
        k = "undefined" if e["kappa"] is None else f"{e['kappa']:.3f}"
        m = "undefined" if e["macro_f1"] is None else f"{e['macro_f1']:.3f}"
        lines.append(
            f"| {name} | {f(e['coverage'])} | {f(e['agreement'])} |"
            f" {f(e['effective_agreement'])} | {k} | {m} |"
        )
    if summary["position_bias"]:
        b = summary["position_bias"]
        lines += [
            "",
            f"- Swap consistency: {f(b['swap_consistency'])}",
            f"- First-slot preference: {f(b['first_slot_preference'])}",
        ]
    if summary["repeatability"]:
        lines.append(f"- Repeatability: {summary['repeatability']}")
    o = summary["operations"]
    lines += [
        "",
        "## Operations",
        "",
        f"- Calls {o['calls']}; provider attempts {o['provider_attempts']};"
        f" cache hits {o['cache_hits']}; outcomes {o['outcomes']}",
        f"- Invalid reasons {o['invalid_reasons'] or '-'}; errors {o['error_categories'] or '-'};"
        f" unverified-evidence calls {o['evidence_unverified_calls']}",
        f"- Latency (uncached) {o['latency_ms_uncached_calls']};"
        f" cache lookups {o['latency_ms_cache_lookups']}",
        f"- Tokens: prompt {o['prompt_tokens']}, completion {o['completion_tokens']}",
        f"- External spend: ${o['external_spend_usd']:.6f} ({o['external_spend_basis']})",
        "",
        "Small subsets carry no statistical meaning; CIs are in the JSON summary.",
    ]
    return "\n".join(lines) + "\n"
