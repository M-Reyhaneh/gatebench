"""Exploratory diagnostics on the stored G6 and G7 runs (stage G7.1). No model call here.

Usage: uv run python scripts/g71_diagnostics.py

Writes reports/g71_diagnostics.{json,md}. The G7 report files are not touched.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd
from g7_test_run import MAX_ATTEMPTS

from gatebench import cli
from gatebench import diagnostics as D
from gatebench import judge_validation as V
from gatebench import metrics as M
from gatebench.baselines import BASELINES, leave_one_question_out
from gatebench.data import mtbench
from gatebench.data.gpt4_pair import subset_verdicts
from gatebench.evaluation import build_records
from gatebench.split import item_id, split_of
from gatebench.stored_runs import (
    GEMINI,
    GPT4,
    canonical,
    ci,
    frac,
    load_calls,
    num,
    slots_by_item,
)

B1, B2 = "B1_length", "B2_model_strength"
RUNS = {
    "test": ("g7-test-primary", "test_primary"),
    "dev": ("g6-dev64-v2", "dev_eval"),
}


def analyse(part: str, votes, manifest: dict, cats: dict, n_resamples: int) -> dict:
    run_id, subset = RUNS[part]
    calls, _ = load_calls(run_id, MAX_ATTEMPTS)
    records = build_records(votes, manifest, scope=subset, allow_test=part == "test")
    pool = build_records(votes, manifest, scope="dev_pool")
    ids = [item_id(r.key) for r in records]
    clusters = [r.question_id for r in records]
    slots = slots_by_item(calls, ids)
    pairs = [(canonical(a, 1), canonical(b, 2)) for a, b in slots]

    columns = ["question_id", "model_a", "model_b", "turn", "winner"]
    rows = pd.read_parquet(cli.GPT4_PATH, columns=columns).to_dict("records")
    published = subset_verdicts(rows, manifest, subset, allow_test=part == "test")
    systems = {
        GEMINI: [M.aggregate_swap(a, b) for a, b in pairs],
        GPT4: [published[i] for i in ids],
    }
    for name in (B1, B2):
        fit, predict = BASELINES[name]
        if part == "dev":  # dev items are in the training pool: predict them out of fold
            loqo = leave_one_question_out(pool, fit, predict)
            by_key = {r.key: p for r, p in zip(pool, loqo, strict=True)}
            systems[name] = [by_key[r.key] for r in records]
        else:
            params = fit(pool)
            systems[name] = [predict(params, r) for r in records]

    gemini = systems[GEMINI]
    as_tie = [M.aggregate_swap(a, b, rule="tie") for a, b in pairs]
    reasons = [p or D.abstention_reason(pair) for p, pair in zip(gemini, pairs, strict=True)]
    kept = [i for i, p in enumerate(gemini) if p is not None]
    kept_records = [records[i] for i in kept]

    question_ids = set(manifest["questions"][part])
    all_votes = {
        k: [v.value for v in vs]
        for k, vs in mtbench.item_votes(votes).items()
        if k[0] in question_ids
    }
    assert all(split_of(manifest, k[0]) == part for k in all_votes)
    split_slots = [s for s, r in zip(slots, reasons, strict=True) if r == "ORDER_DISAGREEMENT"]

    return {
        "run_id": run_id,
        "n_items": len(records),
        "n_questions": len(set(clusters)),
        "by_category": {
            name: D.by_category(records, pred, lambda q: cats[str(q)], n_resamples)
            for name, pred in systems.items()
        },
        "confusion": {
            GEMINI: D.confusion_with_abstentions(records, reasons),
            GPT4: D.confusion_with_abstentions(
                records, [p or "ORDER_DISAGREEMENT" for p in systems[GPT4]]
            ),
        },
        "ties": {
            GEMINI: D.tie_scores(records, gemini, n_resamples),
            f"{GEMINI}, order disagreement = TIE": D.tie_scores(records, as_tie, n_resamples),
            GPT4: D.tie_scores(records, systems[GPT4], n_resamples),
            f"{GPT4}, order disagreement = TIE": D.tie_scores(
                records, [p or M.TIE for p in systems[GPT4]], n_resamples
            ),
            B1: D.tie_scores(records, systems[B1], n_resamples),
        },
        "position": {
            **V.position_bias(records, slots, n_resamples),
            "slots_in_order_disagreements": {
                f"{a}/{b}": n for (a, b), n in sorted(Counter(split_slots).items())
            },
        },
        "human_human": {
            "eligible items of this run": D.human_human(
                [r.votes for r in records], clusters, n_resamples
            ),
            "all items of these questions, no-majority items included": D.human_human(
                list(all_votes.values()), [k[0] for k in all_votes], n_resamples
            ),
        },
        "paired": {
            name: {
                "all_items": V.paired_difference(records, gemini, pred, n_resamples),
                "items_with_a_vote": V.paired_difference(
                    kept_records, [gemini[i] for i in kept], [pred[i] for i in kept], n_resamples
                ),
            }
            for name, pred in systems.items()
            if name != GEMINI
        },
        "selective": D.selective(records, pairs, systems[B2], n_resamples),
        "no_vote_items": [
            {"item": i, "human": r.label, "slots": list(s), "category": cats[str(r.question_id)]}
            for i, r, s, p in zip(ids, records, slots, gemini, strict=True)
            if p is None
        ],
    }


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(r) + " |" for r in rows),
        "",
    ]


def render_part(part: str, d: dict) -> list[str]:
    systems = list(d["by_category"])
    lines = [
        f"# {part.upper()}: run `{d['run_id']}`, {d['n_items']} items,"
        f" {d['n_questions']} questions",
        "",
        "## Per category",
        "Cells: right / all items (no vote = miss); then macro-F1 over items with a vote."
        " Too few questions per category for an interval.",
        "",
    ]
    rows = []
    for cat, g in d["by_category"][GEMINI].items():
        humans = "/".join(str(g["human_labels"].get(x, 0)) for x in M.LABELS)
        cells = []
        for s in systems:
            c = d["by_category"][s][cat]
            e = c["effective_agreement"]
            cells.append(
                f"{e['numerator']}/{e['denominator']}; {num(c['macro_f1_with_vote'])}"
                f" (n={c['agreement_with_vote']['denominator']})"
            )
        rows.append([cat, str(g["questions"]), humans, *cells])
    lines += table(["Category", "Questions", "Human F/S/T", *systems], rows)

    lines += ["## Confusion matrix (rows = human label)", ""]
    for name, cm in d["confusion"].items():
        cols = list(cm["FIRST"])
        lines += [f"**{name}**", ""]
        lines += table(["Human", *cols], [[h, *(str(cm[h][c]) for c in cols)] for h in cm])

    lines += ["## TIE precision and recall", "Recall is over all human ties.", ""]
    lines += table(
        ["System", "Precision", "Recall"],
        [[n, frac(t["precision"]), frac(t["recall"])] for n, t in d["ties"].items()],
    )

    p = d["position"]
    lines += [
        "## Position and order",
        f"- Same answer in both orders: {frac(p['swap_consistency'])}",
        f"- Slot A chosen among decisions: {frac(p['first_slot_preference'])}",
        "- Order disagreements, slot chosen in order 1/order 2:"
        f" {p['slots_in_order_disagreements']}",
        "",
        "## Human-human agreement (vote pairs, items with 2+ votes)",
    ]
    lines += [f"- {n}: {h['items']} items, {ci(h)}" for n, h in d["human_human"].items()]

    lines += ["", "## Gemini minus each other system", ""]
    rows = []
    for name, c in d["paired"].items():
        a, k = c["all_items"], c["items_with_a_vote"]
        rows.append(
            [
                name,
                ci(a["effective_agreement"], "+"),
                ci(a["macro_f1"], "+"),
                f"{ci(k['effective_agreement'], '+')} (n={k['items']})",
            ]
        )
    lines += table(
        ["Compared with", "Agreement, all items", "Macro-F1", "Agreement, where Gemini has a vote"],
        rows,
    )

    s = d["selective"]
    o = s["order_disagreements"]
    lines += [
        "## Keep only items where both orders agree",
        f"- Coverage: {frac(s['coverage'])}",
        f"- Escalation rate: {frac(s['escalation_rate'])}",
        f"- Selective risk (wrong among kept): {frac(s['selective_risk'])}",
        f"- Risk of one order, no escalation: {frac(s['single_order_risk'])}",
        f"- Risk reduction: {ci(s['risk_drop'], '+')}",
        f"- Risk of {B2} on the same kept items: {frac(s['other_risk_on_kept'])}",
        f"- Order disagreements: human labels {o['human_labels']};"
        f" order 1 right {frac(o['order1_right'])}; order 2 right {frac(o['order2_right'])};"
        f" TIE right {frac(o['tie_right'])}",
        "",
    ]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--resamples", type=int, default=2000)
    args = parser.parse_args()
    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    cats = json.loads(cli.CATEGORIES_PATH.read_text(encoding="utf-8"))["categories"]
    report = {p: analyse(p, votes, manifest, cats, args.resamples) for p in RUNS}
    lines = [
        "> **EXPLORATORY (stage G7.1), computed after the G7 result was known.** Stored predictions"
        " only, no model call. The confirmatory result stays `g7_test_results.md`.",
        "> Brackets: 95% intervals from resampling questions, not corrected for many comparisons.",
        "",
    ]
    for part in RUNS:
        lines += render_part(part, report[part])
    out = Path("reports")
    (out / "g71_diagnostics.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "g71_diagnostics.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print("Wrote reports/g71_diagnostics.{json,md}")


if __name__ == "__main__":
    main()
