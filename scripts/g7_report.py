"""Score the Track A test run from stored calls (protocol v0.6). No model call here.

Usage: uv run python scripts/g7_report.py             final report, only after the run is finished
       uv run python scripts/g7_report.py --rehearse  same code on the G6 dev run, for checking

The final report goes to reports/g7_test_results.{json,md}. The rehearsal and the reading sheet
of disagreements go to runs/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd
from g7_test_run import MAX_ATTEMPTS, RUN_ID, SUBSET

from gatebench import cli
from gatebench import judge_validation as V
from gatebench import metrics as M
from gatebench.baselines import BASELINES, leave_one_question_out
from gatebench.contracts import Preference
from gatebench.data import mtbench
from gatebench.data.gpt4_pair import subset_verdicts
from gatebench.evaluation import build_records, evaluate_predictions
from gatebench.judges.prompts import to_canonical
from gatebench.runner import RunStore
from gatebench.split import item_id

GEMINI, GPT4 = "Gemini 3.5 Flash-Lite", "GPT-4 (published, 2023)"
SINGLE = "Gemini, one order only"
N_TO_READ = 36


def load_calls(run_id: str) -> tuple[list[dict], dict]:
    with RunStore(cli.RUN_DB_PATH) as store:
        if not store.calls(run_id):
            raise SystemExit(f"Refused: no stored calls for {run_id}.")
        left, used = len(store.open_units(run_id)), store.attempts_used(run_id)
        if left and used < MAX_ATTEMPTS:
            raise SystemExit(f"Refused: {left} calls of {run_id} are still open; resume the run.")
        return store.calls(run_id), {"run_id": run_id, "attempts": used, "unanswered": left}


def slots_by_item(calls: list[dict], ids: list[str]) -> list[tuple[str | None, str | None]]:
    got = {(c["item_id"], c["order"]): c["outcome"]["preference"] for c in calls}
    return [(got.get((i, 1)), got.get((i, 2))) for i in ids]


def canonical(slot: str | None, order: int) -> str | None:
    return None if slot is None else to_canonical(Preference(slot), order)


def ledger_cost(run_calls: list[dict]) -> dict:
    return {
        "billed_usd": 0,
        "prompt_tokens": sum(c["prompt_tokens"] or 0 for c in run_calls),
        "completion_tokens": sum(c["completion_tokens"] or 0 for c in run_calls),
        "calls_without_token_counts": sum(c["prompt_tokens"] is None for c in run_calls),
        "median_latency_ms": pd.Series([c["latency_ms"] for c in run_calls]).median(),
    }


def analyse(rehearse: bool, n_resamples: int) -> tuple[dict, str]:
    run_id, subset = ("g6-dev64-v2", "dev_eval") if rehearse else (RUN_ID, SUBSET)
    calls, run = load_calls(run_id)  # refuses first: no test label is read before this line
    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    cats = json.loads(cli.CATEGORIES_PATH.read_text(encoding="utf-8"))["categories"]
    records = build_records(votes, manifest, scope=subset, allow_test=not rehearse)
    pool = build_records(votes, manifest, scope="dev_pool")
    ids = [item_id(r.key) for r in records]

    slots = slots_by_item(calls, ids)
    pairs = [(canonical(a, 1), canonical(b, 2)) for a, b in slots]
    gpt4_manifest = json.loads(cli.GPT4_MANIFEST_PATH.read_text(encoding="utf-8"))
    if mtbench.sha256_file(cli.GPT4_PATH) != gpt4_manifest["sha256"]:
        raise SystemExit("gpt4_pair file does not match its manifest")
    columns = ["question_id", "model_a", "model_b", "turn", "winner"]
    rows = pd.read_parquet(cli.GPT4_PATH, columns=columns).to_dict("records")
    published = subset_verdicts(rows, manifest, subset, allow_test=not rehearse)
    gpt4 = [published[i] for i in ids]

    systems = {
        GEMINI: {
            "primary": [M.aggregate_swap(a, b) for a, b in pairs],
            "sensitivity1": [M.aggregate_swap(a, b, rule="tie") for a, b in pairs],
        },
        GPT4: {"primary": gpt4, "sensitivity1": [p or M.TIE for p in gpt4]},
        SINGLE: {key: [a for a, _ in pairs] for key in ("primary", "sensitivity1")},
    }
    for name, (fit, predict) in BASELINES.items():
        if rehearse:  # dev items are in the training pool, so predict them out of fold
            loqo = leave_one_question_out(pool, fit, predict)
            by_key = {r.key: p for r, p in zip(pool, loqo, strict=True)}
            pred = [by_key[r.key] for r in records]
        else:
            params = fit(pool)
            pred = [predict(params, r) for r in records]
        systems[name] = dict.fromkeys(("primary", "sensitivity1"), pred)

    gemini = systems[GEMINI]
    keep = [
        i for i, r in enumerate(records) if cats[str(r.question_id)] not in V.REFERENCE_CATEGORIES
    ]
    sub_records = [records[i] for i in keep]

    def part(system: dict) -> dict:
        return {rule: [pred[i] for i in keep] for rule, pred in system.items()}

    report = {
        "kind": "REHEARSAL on dev, not a result" if rehearse else "REAL RUN, test, run once",
        "run": run,
        "outcomes": dict(Counter(c["outcome"]["status"] for c in calls)),
        "cost": ledger_cost(calls),
        "human_labels": dict(Counter(r.label for r in records)),
        "n_items": len(records),
        "n_questions": len({r.question_id for r in records}),
        "order_disagreements": sum(None not in p and p[0] != p[1] for p in pairs),
        "systems": {},
        "gemini_minus": {},
    }
    for name, preds in systems.items():
        report["systems"][name] = {
            "effective_agreement": V.effective_agreement(records, preds["primary"], n_resamples),
            "effective_agreement_sensitivity1": V.effective_agreement(
                records, preds["sensitivity1"], n_resamples
            ),
            "labels": dict(Counter(str(p) for p in preds["primary"])),
            "details": evaluate_predictions(records, preds["primary"], n_resamples=n_resamples),
        }
        if name != GEMINI:
            report["gemini_minus"][name] = V.compare_all_rules(records, gemini, preds, n_resamples)
    report["without_reference_categories"] = {
        "excluded": list(V.REFERENCE_CATEGORIES),
        GEMINI: V.effective_agreement(sub_records, part(gemini)["primary"], n_resamples),
        GPT4: V.effective_agreement(sub_records, part(systems[GPT4])["primary"], n_resamples),
        "gemini_minus_gpt4": V.compare_all_rules(
            sub_records, part(gemini), part(systems[GPT4]), n_resamples
        ),
    }
    report["position_bias"] = V.position_bias(records, slots, n_resamples)
    for key, fn in (
        ("verbosity", V.verbosity),
        ("single_vote", lambda r, p: V.single_vote_comparison(r, p, n_resamples)),
        ("family_gpt", lambda r, p: V.family_gap(r, p, "gpt-", n_resamples)),
        ("family_claude", lambda r, p: V.family_gap(r, p, "claude-", n_resamples)),
    ):
        report[key] = {j: fn(records, systems[j]["primary"]) for j in (GEMINI, GPT4)}

    drawn = V.draw_disagreements(records, gemini["primary"], n=N_TO_READ)
    report["drawn_for_reading"] = [ids[i] for i in drawn]
    sheet = reading_sheet([ids[i] for i in drawn], [records[i] for i in drawn], calls, votes, cats)
    return report, sheet


def reading_sheet(ids, records, calls, votes, cats) -> str:
    convs = mtbench.item_conversations(votes)
    by_item = {(c["item_id"], c["order"]): c for c in calls}
    out = ["# Disagreements to read (untrusted dataset and model text)"]
    for n, (iid, r) in enumerate(zip(ids, records, strict=True), start=1):
        out.append(f"\n## {n}. {iid} ({cats[str(r.question_id)]})")
        out.append(f"Human: {r.label}, votes {list(r.votes)}")
        first, second = convs[r.key]
        for name, conv in ((f"FIRST = {r.key[1]}", first), (f"SECOND = {r.key[2]}", second)):
            out.append(f"\n### {name}")
            out += [f"[{m.role}] {m.content}" for m in conv[: 2 * r.key[3]]]
        for order in (1, 2):
            c = by_item.get((iid, order), {"outcome": None, "raw_text": None})
            out.append(f"\n### Judge, order {order}: {json.dumps(c['outcome'])}")
            out.append(c["raw_text"] or "(no answer)")
            if order == 2:
                out.append("(order 2: slot A is the SECOND model)")
    return "\n".join(out) + "\n"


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


def render(rep: dict) -> str:
    lines = [
        "# Track A test results (stage G7)",
        "",
        f"> **{rep['kind']}.** {rep['n_items']} items from {rep['n_questions']} questions. Brackets"
        " are 95% intervals from resampling questions.",
        "> Rules: `docs/PROTOCOL_v0.6.md`. Agreement counts a missing vote as a miss.",
        "",
        "## Agreement with the human majority",
        "| System | Agreement | If order disagreement = TIE | Items with a vote |"
        " Kappa (with a vote) | Macro-F1 (with a vote) |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rep["systems"].items():
        d = s["details"]
        lines.append(
            f"| {name} | {frac(s['effective_agreement'])} |"
            f" {frac(s['effective_agreement_sensitivity1'])} | {d['coverage']['numerator']} |"
            f" {ci(d['bootstrap']['kappa'])} | {ci(d['bootstrap']['macro_f1'])} |"
        )
    lines += [
        "",
        "## Gemini minus each other system, same items",
        "| Compared with | Primary | Order disagreement = TIE | Without ties | Macro-F1 (primary) |"
        " Conclusion (primary) | Same under all 3 rules |",
        "|---|---|---|---|---|---|---|",
    ]
    compared = dict(rep["gemini_minus"])
    compared["GPT-4, no math/reasoning/coding"] = rep["without_reference_categories"][
        "gemini_minus_gpt4"
    ]
    for name, c in compared.items():
        cells = " | ".join(ci(c[rule]["effective_agreement"], "+") for rule in V.RULES)
        lines.append(
            f"| {name} | {cells} | {ci(c['primary']['macro_f1'], '+')} |"
            f" {c['primary']['conclusion']} | {'yes' if c['robust'] else 'NO'} |"
        )
    pb = rep["position_bias"]
    lines += [
        "",
        "## Position bias (Gemini)",
        f"- Same answer in both orders: {frac(pb['swap_consistency'])}",
        f"- Answer in slot A chosen (0.5 = no bias): {frac(pb['first_slot_preference'])}",
        "",
        "## Judge against one human vote (items with 2+ votes and a judge vote)",
        "Items without a human majority are not in the set, which raises human-human agreement.",
        "",
        "| Judge | Items | Judge-human | Human-human | Difference |"
        " Kappa: judge, human, difference |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in rep["single_vote"].items():
        a, k = s["agreement"], s["kappa"]
        lines.append(
            f"| {name} | {s['items']} | {ci(a['judge_human'])} | {ci(a['human_human'])} |"
            f" {ci(a['difference'], '+')} | {num(k['judge_human']['point'])},"
            f" {num(k['human_human']['point'])}, {ci(k['difference'], '+')} |"
        )
    lines += [
        "",
        "## Win rate of a model family, judge minus humans",
        "| Judge | Family | Items | Judge | Humans | Gap |",
        "|---|---|---|---|---|---|",
    ]
    for key, family in (("family_gpt", "gpt-*"), ("family_claude", "claude-v1")):
        for name, f in rep[key].items():
            lines.append(
                f"| {name} | {family} | {f['items']} | {num(f['judge_win_rate'])} |"
                f" {num(f['human_win_rate'])} | {ci(f['gap'], '+')} |"
            )
    lines += ["", "## Longer answer preferred (both sides chose a winner)"]
    for name, v in rep["verbosity"].items():
        lines.append(f"- {name}: judge {v['judge']}/{v['items']}, humans {v['human']}/{v['items']}")
    lines += ["", "## Labels, turns and per-class scores"]
    lines.append(f"- Humans: {rep['human_labels']}")
    for name, s in rep["systems"].items():
        d = s["details"]
        turns = {
            t: f"{r['numerator']}/{r['denominator']}" for t, r in d["agreement_by_turn"].items()
        }
        f1 = {c["label"]: c["f1"] for c in d["per_class"]}
        lines.append(f"- {name}: {s['labels']}; right per turn (with a vote) {turns}; F1 {f1}")
    c = rep["cost"]
    lines += [
        "",
        "## Run and cost",
        f"- Run `{rep['run']['run_id']}`: {rep['run']['attempts']} provider attempts, outcomes"
        f" {rep['outcomes']}, {rep['run']['unanswered']} calls without an answer.",
        f"- Gemini gave different answers in the two orders on {rep['order_disagreements']} items.",
        f"- Billed $0 (free tier). Tokens of answered calls: {c['prompt_tokens']} in,"
        f" {c['completion_tokens']} out. Median latency {c['median_latency_ms']:.0f} ms.",
        "- Repeatability was not measured.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--resamples", type=int, default=2000)
    args = parser.parse_args()
    report, sheet = analyse(args.rehearse, args.resamples)
    local = cli.RUNS_DIR / ("g7-rehearsal" if args.rehearse else RUN_ID)
    local.mkdir(parents=True, exist_ok=True)
    out = local if args.rehearse else Path("reports")
    (out / "g7_test_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "g7_test_results.md").write_text(render(report), encoding="utf-8")
    (local / "disagreements.md").write_text(sheet, encoding="utf-8")
    print(f"Wrote {out / 'g7_test_results.md'} and {local / 'disagreements.md'}")


if __name__ == "__main__":
    main()
