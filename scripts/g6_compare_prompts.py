"""Compare the G6 prompt versions on dev_eval from stored REAL runs (no model call here).

Usage: uv run python scripts/g6_compare_prompts.py RUN_ID_1 [RUN_ID_2]

Rules: docs/PROTOCOL_v0.5.md section 3. Only the dev half whose errors may be read is called
"read"; the other half is "unread". Writes reports/g6_prompt_comparison.{json,md}.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from gatebench import cli
from gatebench import metrics as M
from gatebench.contracts import Preference
from gatebench.data import mtbench
from gatebench.data.gpt4_pair import subset_verdicts
from gatebench.evaluation import build_records
from gatebench.judges.prompts import to_canonical
from gatebench.split import item_id

SUBSET = "dev_eval"


def read_questions(dev: list[int], categories: dict[int, str]) -> set[int]:
    """1st and 3rd dev question of each category, in id order."""
    by_cat = defaultdict(list)
    for q in sorted(dev):
        by_cat[categories[q]].append(q)
    return {qs[i] for qs in by_cat.values() for i in (0, 2)}


def load_run(run_id: str) -> tuple[dict, list[dict]]:
    folder = cli.RUNS_DIR / run_id
    meta = json.loads((folder / "summary.json").read_text(encoding="utf-8"))["run"]
    if meta["kind"] != "live" or meta["status"] != "completed" or meta["subset"] != SUBSET:
        raise SystemExit(f"{run_id}: need a completed live {SUBSET} run, got {meta}")
    lines = (folder / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    return meta, [json.loads(line) for line in lines]


def per_order(calls: list[dict], ids: list[str]) -> list[tuple[str | None, str | None]]:
    got = {}
    for c in calls:
        pref = c["outcome"]["preference"]
        got[c["item_id"], c["order"]] = pref and to_canonical(Preference(pref), c["order"])
    return [(got[i, 1], got[i, 2]) for i in ids]


def score(y_true, primary, tie_rule, halves) -> dict:
    out = {"sensitivity1": M.effective_agreement(y_true, tie_rule).numerator}
    for name, idx in halves.items():
        r = M.effective_agreement([y_true[i] for i in idx], [primary[i] for i in idx])
        out[name] = [r.numerator, r.denominator]
    out["kappa_covered"] = M.cohen_kappa(M.confusion_matrix(y_true, primary))
    out["no_vote"] = sum(p is None for p in primary)
    out["labels"] = dict(Counter(str(p) for p in primary))
    return out


def main(run_ids: list[str]) -> None:
    human = cli._read_manifest()
    votes = mtbench.normalize_frame(mtbench.load_raw(cli.RAW_PATH, expected_sha256=human["sha256"]))
    manifest = json.loads(cli.SPLIT_PATH.read_text(encoding="utf-8"))
    cats = json.loads(cli.CATEGORIES_PATH.read_text(encoding="utf-8"))["categories"]
    records = build_records(votes, manifest, scope=SUBSET)
    ids = [item_id(r.key) for r in records]
    y_true = [r.label for r in records]
    questions = [r.question_id for r in records]
    read = read_questions(manifest["questions"]["dev"], {int(k): v for k, v in cats.items()})
    halves = {
        "all": list(range(len(ids))),
        "read": [i for i, q in enumerate(questions) if q in read],
        "unread": [i for i, q in enumerate(questions) if q not in read],
    }

    report = {"read_questions": sorted(read), "human": dict(Counter(y_true)), "systems": {}}
    primaries = []
    for run_id in run_ids:
        meta, calls = load_run(run_id)
        pairs = per_order(calls, ids)
        primary = [M.aggregate_swap(a, b) for a, b in pairs]
        ties = [M.aggregate_swap(a, b, rule="tie") for a, b in pairs]
        swap = M.swap_consistency(pairs)
        slot = M.first_slot_preference([c["outcome"]["preference"] for c in calls])
        primaries.append(primary)
        report["systems"][meta["prompt_version"]] = {
            "run_id": run_id,
            "prompt_sha256": meta["prompt_sha256"],
            "valid": sum(c["outcome"]["status"] == "OK" for c in calls),
            "calls": len(calls),
            "swap_consistency": [swap.numerator, swap.denominator],
            "first_slot": [slot.numerator, slot.denominator],
            "unverified_quotes": sum(c["evidence_verified"] is False for c in calls),
            **score(y_true, primary, ties, halves),
        }

    gpt4_manifest = json.loads(cli.GPT4_MANIFEST_PATH.read_text(encoding="utf-8"))
    if mtbench.sha256_file(cli.GPT4_PATH) != gpt4_manifest["sha256"]:
        raise SystemExit("gpt4_pair file does not match its manifest")
    columns = ["question_id", "model_a", "model_b", "turn", "winner"]
    rows = pd.read_parquet(cli.GPT4_PATH, columns=columns).to_dict("records")
    verdicts = subset_verdicts(rows, manifest, SUBSET)
    gpt4 = [verdicts[i] for i in ids]
    report["systems"]["published GPT-4"] = score(y_true, gpt4, [p or "TIE" for p in gpt4], halves)

    if len(primaries) == 2:
        hit = [[int(p == t) for p, t in zip(ps, y_true, strict=True)] for ps in primaries]
        diff = [b - a for a, b in zip(*hit, strict=True)]
        boot = M.cluster_bootstrap(questions, lambda idx: sum(diff[i] for i in idx) / len(idx))
        report["paired_difference"] = {
            "point": boot.point,
            "ci95": [boot.low, boot.high],
            "gained": diff.count(1),
            "lost": diff.count(-1),
        }

    text = json.dumps(report, indent=2) + "\n"
    Path("reports/g6_prompt_comparison.json").write_text(text, encoding="utf-8")
    Path("reports/g6_prompt_comparison.md").write_text(render(report), encoding="utf-8")
    print(render(report))


def render(report: dict) -> str:
    def frac(v):
        return "-" if v is None else f"{v[0]}/{v[1]} ({v[0] / v[1]:.3f})"

    lines = [
        "# G6: prompt versions on `dev_eval`",
        "",
        "> REAL runs, dev only (64 items, 32 questions). Agreement with the human majority;",
        "> no vote and invalid output count as a miss. Small sample: differences are noisy.",
        "",
        "| System | Valid outputs | Agreement (primary) | Read half | Unread half | Sensitivity 1"
        " | No vote | Same answer in both orders | Slot A chosen |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, s in report["systems"].items():
        valid = f"{s['valid']}/{s['calls']}" if "valid" in s else "-"
        lines.append(
            f"| {name} | {valid} | {frac(s['all'])} | {frac(s['read'])} | {frac(s['unread'])} |"
            f" {s['sensitivity1']}/64 | {s['no_vote']} | {frac(s.get('swap_consistency'))} |"
            f" {frac(s.get('first_slot'))} |"
        )
    lines += [
        "",
        "Baselines on the same items: longer answer 39/64, model strength 44/64.",
    ]
    if d := report.get("paired_difference"):
        lines += [
            "",
            f"Second minus first version: {d['point']:+.3f}, 95% question-cluster CI"
            f" [{d['ci95'][0]:+.3f}, {d['ci95'][1]:+.3f}]; {d['gained']} items gained,"
            f" {d['lost']} lost.",
        ]
    for name, s in report["systems"].items():
        lines += ["", f"- {name}: labels {s['labels']}; kappa on covered {s['kappa_covered']:.3f}"]
    lines += ["", f"Human labels: {report['human']}."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main(sys.argv[1:])
