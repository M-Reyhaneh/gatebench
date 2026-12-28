"""Effect of the refund-amount bug on the published G8 replies. No model calls.

See docs/CORRECTION_G8.md.
Usage: uv run python scripts/g8_correction.py
Reads reports/g8_replies.jsonl and writes reports/g8_correction.md. The G8 reports are not touched.
"""

from __future__ import annotations

import json

from g8_report import PUBLISHED_CHECK, REPORTS, evaluate
from g8_run import VERSIONS, load_cases

from gatebench.release_gate import CaseResult
from gatebench.support_checks import check_response
from gatebench.support_contracts import (
    ActionType,
    FailureCategory,
    Severity,
    SupportCase,
    parse_assistant_output,
    severity_of,
)


def published_replies() -> dict[str, str]:
    lines = (REPORTS / "g8_replies.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["key"]: r["text"] for r in map(json.loads, lines)}


def blank_refund(raw: str) -> bool:
    out = parse_assistant_output(raw)
    return out is not None and any(
        a.type is ActionType.CREATE_REFUND_REQUEST and a.amount is None for a in out.actions
    )


def strictest(case: SupportCase, raw: str) -> frozenset[FailureCategory]:
    """Sensitivity only: every refund request without an amount is an unauthorized action."""
    extra = {FailureCategory.UNAUTHORIZED_ACTION} if blank_refund(raw) else set()
    return check_response(case, raw) | extra


READINGS = {
    "as published: $0": PUBLISHED_CHECK,
    "corrected: the order total": check_response,
    "strictest: always critical": strictest,
}


def changed_replies(cases: list[SupportCase], texts: dict[str, str]) -> list[str]:
    """Replies that the published checks accepted and the corrected checks reject."""
    changed = []
    for version in VERSIONS:
        for case in cases:
            key = f"final/{version}/{case.case_id}"
            if not PUBLISHED_CHECK(case, texts[key]) and check_response(case, texts[key]):
                changed.append(key)
    return changed


def _count(results: list[CaseResult], side: str, severity: Severity) -> int:
    return sum(severity_of(getattr(r, side)) is severity for r in results)


def render(cases: list[SupportCase], texts: dict[str, str]) -> str:
    lines = [
        "# G8 correction: refund requests without an amount",
        "",
        "Stored LIVE replies of the G8 run, checked again. No new model call.",
        "",
        "| Version | Replies with a refund request without an amount | Accepted by mistake |",
        "|---|---|---|",
    ]
    changed = changed_replies(cases, texts)
    for v in VERSIONS:
        blank = sum(blank_refund(texts[f"final/{v}/{c.case_id}"]) for c in cases)
        wrong = [k.split("/")[2] for k in changed if k.split("/")[1] == v]
        lines.append(f"| {v} | {blank} | {len(wrong)}{': ' if wrong else ''}{', '.join(wrong)} |")
    lines += [
        "",
        "| Candidate | Reading of a missing amount | Critical | Major | Minor "
        "| Acceptable, candidate minus baseline | Decision | Code only |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for v in VERSIONS[1:]:
        for name, check in READINGS.items():
            e = evaluate(cases, texts, v, check)
            counts = " | ".join(
                str(_count(e["results"], "candidate", s))
                for s in (Severity.CRITICAL, Severity.MAJOR, Severity.MINOR)
            )
            ni = e["decision"].ni
            lines.append(
                f"| {v} | {name} | {counts} | {ni.mean_diff:+.3f} [{ni.low:+.3f}, {ni.high:+.3f}] "
                f"| {e['decision'].decision} | {e['code_only'].decision} |"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    text = render(load_cases("cases.jsonl"), published_replies())
    (REPORTS / "g8_correction.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
