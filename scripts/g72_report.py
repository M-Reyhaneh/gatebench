"""Compare the G7.2 arms on dev from stored calls. No model call here.

Usage: uv run python scripts/g72_report.py             needs finished runs E0r, E1 and E2
       uv run python scripts/g72_report.py --rehearse  G6 runs stand in for the arms

Reading rules: docs/DESIGN_G7.2.md. The rehearsal goes to runs/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from g72_run import ARMS, run_id, usable_notes

from gatebench import cli
from gatebench import diagnostics as D
from gatebench import judge_validation as V
from gatebench import metrics as M
from gatebench.data import mtbench
from gatebench.evaluation import build_records
from gatebench.runner import RunStore
from gatebench.split import item_id
from gatebench.stored_runs import canonical, ci, frac, num, slots_by_item

BASE_RUN = "g6-dev64-v2"  # E0: stored in G6, not repeated
REHEARSAL = {"E0": BASE_RUN, "E0r": BASE_RUN, "E1": "g6-dev64-v3", "E2": BASE_RUN}
# (new arm, reference arm, what the comparison isolates)
COMPARISONS = (
    ("E1", "E0", "prompt"),
    ("E2", "E1", "reference note"),
    ("E0r", "E0", "noise: the same setup twice"),
)


def finished_calls(store: RunStore, run: str) -> list[dict]:
    calls = store.calls(run)
    if not calls or store.open_units(run):
        raise SystemExit(f"Refused: {run} has no calls or is not finished.")
    return calls


def arm_summary(records, calls: list[dict], attempts: int, n_resamples: int) -> dict:
    ids = [item_id(r.key) for r in records]
    slots = slots_by_item(calls, ids)
    pairs = [(canonical(a, 1), canonical(b, 2)) for a, b in slots]
    primary = [M.aggregate_swap(a, b) for a, b in pairs]
    as_tie = [M.aggregate_swap(a, b, rule="tie") for a, b in pairs]
    table = M.confusion_matrix([r.label for r in records], primary)
    voted = M.coverage(primary)
    return {
        "items": len(records),
        "primary": primary,
        "as_tie": as_tie,
        "wrong_votes": sum(p not in (None, r.label) for p, r in zip(primary, records, strict=True)),
        "agreement": V.effective_agreement(records, primary, n_resamples),
        "agreement_order_disagreement_is_tie": V.effective_agreement(records, as_tie, n_resamples),
        "macro_f1": M.macro_f1(table).value,
        "kappa": M.cohen_kappa(table),
        "ties": D.tie_scores(records, primary, n_resamples),
        "coverage": [voted.numerator, voted.denominator],
        "position": V.position_bias(records, slots, n_resamples),
        "invalid": sum(c["outcome"]["status"] != "OK" for c in calls),
        "calls": len(calls),
        "attempts": attempts,
        "median_latency_ms": float(pd.Series([c["latency_ms"] for c in calls]).median()),
        "prompt_tokens": sum(c["prompt_tokens"] or 0 for c in calls),
        "completion_tokens": sum(c["completion_tokens"] or 0 for c in calls),
    }


def analyse(runs: dict[str, str], n_resamples: int) -> dict:
    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    dev = build_records(votes, manifest, scope="dev_eval")
    repeat = set(manifest["subsets"]["repeatability"])
    notes = usable_notes()
    scopes = {
        "E0": dev,
        "E1": dev,
        "E2": [r for r in dev if (r.question_id, r.key[3]) in notes],
        "E0r": [r for r in dev if item_id(r.key) in repeat],
    }
    with RunStore(cli.RUN_DB_PATH) as store:
        calls = {arm: finished_calls(store, run) for arm, run in runs.items()}
        attempts = {arm: store.attempts_used(run) for arm, run in runs.items()}

    def summary(arm: str, records) -> dict:
        wanted = {item_id(r.key) for r in records}
        part = [c for c in calls[arm] if c["item_id"] in wanted]
        return arm_summary(records, part, attempts[arm], n_resamples)

    report = {"runs": runs, "arms": {a: summary(a, scopes[a]) for a in runs}, "comparisons": {}}
    for new, old, what in COMPARISONS:
        records = min(scopes[new], scopes[old], key=len)  # the matched subset
        a, b = summary(new, records), summary(old, records)
        diff = V.paired_difference(records, a["primary"], b["primary"], n_resamples)
        tie_diff = V.paired_difference(records, a["as_tie"], b["as_tie"], n_resamples)
        report["comparisons"][f"{new} - {old}"] = {
            "isolates": what,
            "items": len(records),
            "right": [a["agreement"]["numerator"], b["agreement"]["numerator"]],
            "improved": diff["only_first_right"],
            "regressed": diff["only_second_right"],
            "labels_changed": sum(x != y for x, y in zip(a["primary"], b["primary"], strict=True)),
            "agreement": diff["effective_agreement"],
            "macro_f1": diff["macro_f1"],
            "agreement_order_disagreement_is_tie": tie_diff["effective_agreement"],
            "votes": [a["coverage"][0], b["coverage"][0]],
            "wrong_votes": [a["wrong_votes"], b["wrong_votes"]],  # added after seeing the results
            "conclusion": V.verdict(diff["effective_agreement"]["ci95"]),
        }
    return report


def render(rep: dict, rehearse: bool) -> str:
    kind = (
        "REHEARSAL on G6 runs, not a result"
        if rehearse
        else "REAL RUNS, dev only, EXPLORATORY. The primary benchmark stays the G7 test result"
    )
    lines = [
        "# G7.2: prompt and reference experiments on dev",
        "",
        f"> **{kind}.** A missing vote counts as a miss. Brackets: 95% intervals from resampling"
        " questions.",
        "> E3 and E4 (stronger model) are not part of this report.",
        "> No human checked the reference notes of E2.",
        "",
        "## Arms",
        "Arms have different items: compare them only in the next table.",
        "",
        "| Arm | Items | Agreement | If order disagreement = TIE | Macro-F1 | Kappa | TIE recall |"
        " Coverage | Same answer in both orders | Slot A | Invalid | Median latency |",
        "|" + "---|" * 12,
    ]
    for name, a in rep["arms"].items():
        p = a["position"]
        lines.append(
            f"| {name} | {a['items']} | {frac(a['agreement'])} |"
            f" {frac(a['agreement_order_disagreement_is_tie'])} | {num(a['macro_f1'])} |"
            f" {num(a['kappa'])} | {frac(a['ties']['recall'])} |"
            f" {a['coverage'][0]}/{a['coverage'][1]} | {frac(p['swap_consistency'])} |"
            f" {frac(p['first_slot_preference'])} | {a['invalid']}/{a['calls']} |"
            f" {a['median_latency_ms']:.0f} ms |"
        )
    lines += [
        "",
        "## Paired comparisons on the same items",
        "",
        "| Comparison | Isolates | Items | Right (new, old) | Improved | Regressed |"
        " Final labels changed | Agreement | Macro-F1 | Conclusion |",
        "|" + "---|" * 10,
    ]
    for name, c in rep["comparisons"].items():
        lines.append(
            f"| {name} | {c['isolates']} | {c['items']} | {c['right'][0]}, {c['right'][1]} |"
            f" {c['improved']} | {c['regressed']} | {c['labels_changed']} |"
            f" {ci(c['agreement'], '+')} | {ci(c['macro_f1'], '+')} | {c['conclusion']} |"
        )
    lines += [
        "",
        "## What happens to the errors (new, old)",
        "The wrong-vote counts were added after the results were seen.",
        "",
        "| Comparison | Items with a vote | Wrong votes | Agreement if order disagreement = TIE |",
        "|---|---|---|---|",
    ]
    for name, c in rep["comparisons"].items():
        lines.append(
            f"| {name} | {c['votes'][0]}, {c['votes'][1]} |"
            f" {c['wrong_votes'][0]}, {c['wrong_votes'][1]} |"
            f" {ci(c['agreement_order_disagreement_is_tie'], '+')} |"
        )
    lines += ["", "## Calls", ""]
    for name, a in rep["arms"].items():
        lines.append(
            f"- {name}: run `{rep['runs'][name]}`, {a['attempts']} attempts in the whole run;"
            f" {a['prompt_tokens']} tokens in, {a['completion_tokens']} out for the items above."
        )
    lines.append("- Billed $0 (free tier).")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rehearse", action="store_true")
    parser.add_argument("--resamples", type=int, default=2000)
    args = parser.parse_args()
    runs = REHEARSAL if args.rehearse else {"E0": BASE_RUN, **{a: run_id(a) for a in ARMS}}
    report = analyse(runs, args.resamples)
    out = cli.RUNS_DIR / "g72-rehearsal" if args.rehearse else Path("reports")
    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(report, indent=2) + "\n"
    (out / "g72_experiments.json").write_text(text, encoding="utf-8")
    (out / "g72_experiments.md").write_text(render(report, args.rehearse), encoding="utf-8")
    print(f"Wrote {out / 'g72_experiments.md'}")


if __name__ == "__main__":
    main()
