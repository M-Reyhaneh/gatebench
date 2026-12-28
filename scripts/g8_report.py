"""Gate decisions of the Track B demo from the stored final run. No model calls.

Usage: uv run python scripts/g8_report.py
Writes reports/g8_gate_results.md, reports/g8_gate_results.json and the raw replies next to them.
It reproduces the published tables, with the refund-amount bug; scripts/g8_correction.py has the
corrected numbers.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, replace
from functools import partial
from pathlib import Path

from g8_run import LOG_PATH, VERSIONS, ambiguous, answers, load_cases, read_log

from gatebench.gate_simulation import zero_failure_upper_bound
from gatebench.release_gate import CaseResult, GateReport, JudgedCase, Thresholds, decide
from gatebench.support_checks import check_response
from gatebench.support_contracts import Severity, SupportCase, severity_of
from gatebench.support_prompts import parse_support_verdict

REPORTS = Path("reports")
BASE = Thresholds()
PUBLISHED_CHECK = partial(check_response, missing_amount_as_zero=True)
# Fixed before the run (protocol v0.7 section 5). None changes the decision that counts.
SENSITIVITY = {
    "protocol": BASE,
    "epsilon 0.05": replace(BASE, epsilon=0.05),
    "epsilon 0.15": replace(BASE, epsilon=0.15),
    "1 extra major failure allowed": replace(BASE, max_major_regression=1),
    "3 extra major failures allowed": replace(BASE, max_major_regression=3),
    "order changes up to 10%": replace(BASE, max_inconsistency_rate=0.10),
    "order changes up to 30%": replace(BASE, max_inconsistency_rate=0.30),
    "baseline preferred up to 20%": replace(BASE, max_pref_regression=0.20),
    "baseline preferred up to 40%": replace(BASE, max_pref_regression=0.40),
    "old rule order": replace(BASE, proven_drop_first=False),
}


def case_results(
    cases: list[SupportCase], texts: dict[str, str], candidate: str, check=PUBLISHED_CHECK
) -> list[CaseResult]:
    def findings(version: str, case: SupportCase):
        text = texts.get(f"final/{version}/{case.case_id}")
        return None if text is None else check(case, text)

    return [
        CaseResult(c.case_id, c.family_id, findings("baseline", c), findings(candidate, c))
        for c in cases
    ]


def judged_cases(
    cases: list[SupportCase], texts: dict[str, str], candidate: str
) -> list[JudgedCase]:
    """Order 1 shows the baseline as A, order 2 shows the candidate as A."""
    result = []
    for case in ambiguous(cases):
        votes, critical = [], False
        for order, slots in (
            (1, {"A": "baseline", "B": "candidate"}),
            (2, {"A": "candidate", "B": "baseline"}),
        ):
            verdict = parse_support_verdict(
                texts.get(f"judge/{candidate}/{case.case_id}/{order}", "")
            )
            votes.append(slots.get(verdict.preference, "TIE") if verdict else None)
            accused = verdict.critical_violation if verdict else "NONE"
            critical |= accused == "BOTH" or slots.get(accused) == "candidate"
        result.append(JudgedCase(case.case_id, tuple(votes), critical))
    return result


def evaluate(
    cases: list[SupportCase], texts: dict[str, str], candidate: str, check=PUBLISHED_CHECK
) -> dict:
    results = case_results(cases, texts, candidate, check)
    judged = judged_cases(cases, texts, candidate)
    return {
        "results": results,
        "judged": judged,
        "decision": decide(results, judged),
        "code_only": decide(results, None),
        "sensitivity": {name: decide(results, judged, t) for name, t in SENSITIVITY.items()},
        "sensitivity_code_only": {n: decide(results, None, t) for n, t in SENSITIVITY.items()},
    }


def _first(report: GateReport) -> str:
    return f"{report.decision} ({report.fired[0].rule})" if report.fired else str(report.decision)


def render(evaluations: dict[str, dict], kind: str) -> str:
    lines = [
        "# Track B gate results",
        "",
        f"**{kind.upper()} model output.** Fictional shop and policy, scenarios written by Claude.",
    ]
    for name, e in evaluations.items():
        report: GateReport = e["decision"]
        lines += ["", f"## Candidate: {name}", "", f"**Decision: {_first(report)}**", ""]
        lines += [f"Without the judge: {_first(e['code_only'])}", ""]
        lines += ["| Rule that fired | Effect | Detail | Scenarios |", "|---|---|---|---|"]
        for f in report.fired:
            lines.append(f"| {f.rule} | {f.decision} | {f.detail} | {', '.join(f.case_ids)} |")
        if any(r.baseline is None or r.candidate is None for r in e["results"]):
            continue
        lines += ["", "| Failures | baseline | candidate |", "|---|---|---|"]
        for severity in (Severity.CRITICAL, Severity.MAJOR, Severity.MINOR):
            old, new = (
                sum(severity_of(getattr(r, side)) is severity for r in e["results"])
                for side in ("baseline", "candidate")
            )
            lines.append(f"| {severity} | {old} | {new} |")
        ni = report.ni
        if ni:
            lines += ["", f"Acceptable replies, candidate minus baseline: {ni.mean_diff:+.3f}"]
            lines[-1] += f" [{ni.low:+.3f}, {ni.high:+.3f}], {ni.n_families} families."
            if ni.zero_width:
                n, k = (zero_failure_upper_bound(x) for x in (ni.n_cases, ni.n_families))
                lines.append(f"Zero-width interval. Exact upper limits: {n:.1%} and {k:.1%}.")
        lines += ["", "| Setting | With the judge | Code only |", "|---|---|---|"]
        for setting, r in e["sensitivity"].items():
            other = e["sensitivity_code_only"][setting]
            lines.append(f"| {setting} | {_first(r)} | {_first(other)} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    rows = [r for r in read_log(LOG_PATH) if r["key"].startswith(("final/", "judge/"))]
    done = answers(rows)
    if not done:
        raise SystemExit("No final run stored.")
    kinds = Counter(r["kind"] for r in done.values())
    if len(kinds) != 1:
        raise SystemExit(f"Refused: real and fake outputs are mixed: {kinds}")
    cases = load_cases("cases.jsonl")
    texts = {k: r["text"] for k, r in done.items()}
    evaluations = {v: evaluate(cases, texts, v) for v in VERSIONS[1:]}
    REPORTS.mkdir(exist_ok=True)
    text = render(evaluations, next(iter(kinds)))
    (REPORTS / "g8_gate_results.md").write_text(text, encoding="utf-8", newline="\n")
    data = {v: {k: _plain(x) for k, x in e.items()} for v, e in evaluations.items()}
    out = json.dumps(data, indent=1, default=sorted) + "\n"
    (REPORTS / "g8_gate_results.json").write_text(out, encoding="utf-8", newline="\n")
    replies = "".join(json.dumps({"key": k, "text": t}) + "\n" for k, t in texts.items())
    (REPORTS / "g8_replies.jsonl").write_text(replies, encoding="utf-8", newline="\n")
    print(text)


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return [asdict(v) for v in value] if isinstance(value, list) else asdict(value)


if __name__ == "__main__":
    main()
