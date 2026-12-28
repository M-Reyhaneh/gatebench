"""Markdown report of one comparison."""

from __future__ import annotations

from collections.abc import Sequence

from gatebench_core.gate import Report
from gatebench_core.model import Decision, Severity
from gatebench_core.stats import zero_failure_limit

_MEANING = {
    Decision.PASS: "May go to a human for approval.",
    Decision.FAIL: "Do not release this version.",
    Decision.ESCALATE: "The data do not settle it. A human has to look.",
}


def to_markdown(report: Report, *, remarks: Sequence[str] = ()) -> str:
    """`remarks` are advisory notes, such as those of an LLM judge. They are printed, not used."""
    r = report
    lines = [
        f"# Release gate: {r.candidate} against {r.baseline}",
        "",
        f"**Decision: {r.decision}.** {_MEANING[r.decision]}",
        "",
        "| Question | Verdict |",
        "|---|---|",
        f"| Is it good enough by itself? | {r.quality} |",
        f"| Is it worse than {r.baseline}? | {r.regression} |",
        "",
        f"{r.n_cases} scenarios in {r.n_families} families. "
        f"Floor {r.settings.quality_floor:.0%}, largest tolerated drop {r.settings.max_drop:.0%}.",
    ]
    if r.acceptable and r.difference:
        lines += [
            "",
            "| | Value | 95% interval |",
            "|---|---|---|",
            "| Acceptable replies | {:.1%} | {:.1%} to {:.1%} |".format(*r.acceptable),
            "| Difference to the baseline | {:+.1%} | {:+.1%} to {:+.1%} |".format(*r.difference),
        ]
    lines += ["", f"| Failures | {r.baseline} | {r.candidate} |", "|---|---|---|"]
    for severity in (Severity.CRITICAL, Severity.MAJOR, Severity.MINOR):
        old, new = r.counts[r.baseline][severity], r.counts[r.candidate][severity]
        lines.append(f"| {severity} | {old} | {new} |")
    if r.reasons:
        lines += ["", "## Reasons"]
        for reason in r.reasons:
            where = f" ({', '.join(reason.case_ids)})" if reason.case_ids else ""
            lines.append(f"- `{reason.rule}`: {reason.detail}{where}")
    if r.new_serious:
        lines += ["", f"New major or critical failures: {', '.join(r.new_serious)}"]
    if r.counts[r.candidate][Severity.CRITICAL] == 0:
        limit = zero_failure_limit(r.n_cases)
        lines += [
            "",
            f"No critical failure was seen. Even with independent scenarios, a true rate of up to "
            f"{limit:.1%} would fit this result.",
        ]
    if remarks:
        lines += ["", "## For human review (advisory, not part of the decision)"]
        lines += [f"- {remark}" for remark in remarks]
    return "\n".join(lines) + "\n"
