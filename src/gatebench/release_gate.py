"""The release decision: a pure function of the evaluation results (docs/PROTOCOL_v0.7.md)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from gatebench.noninferiority import EPSILON, NonInferiorityResult, non_inferiority
from gatebench.support_contracts import FailureCategory, GateDecision, Severity, severity_of

PASS, FAIL, ESCALATE = GateDecision.PASS, GateDecision.FAIL, GateDecision.ESCALATE


@dataclass(frozen=True)
class CaseResult:
    """Code findings for one scenario. None = no response was obtained."""

    case_id: str
    family_id: str
    baseline: frozenset[FailureCategory] | None
    candidate: frozenset[FailureCategory] | None


@dataclass(frozen=True)
class JudgedCase:
    """Judge verdicts of one ambiguous scenario: baseline, candidate, TIE or None (invalid)."""

    case_id: str
    votes: tuple[str | None, str | None]  # one per answer order
    critical: bool = False  # the judge suspects a critical violation by the candidate


@dataclass(frozen=True)
class Thresholds:
    min_coverage: float = 0.95
    max_major_regression: int = 0
    max_inconsistency_rate: float = 0.20
    max_pref_regression: float = 0.30
    epsilon: float = EPSILON
    min_cases: int = 36
    proven_drop_first: bool = True  # False: extra major failures escalate before a proven drop


@dataclass(frozen=True)
class Fired:
    rule: str
    decision: GateDecision
    detail: str
    case_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class GateReport:
    decision: GateDecision
    fired: tuple[Fired, ...]  # every rule that fired, in order; the first one decides
    ni: NonInferiorityResult | None


def _judge_rules(judged: Sequence[JudgedCase], confirmed: set[str], t: Thresholds) -> list[Fired]:
    """The judge can only send a release to a human; it never causes PASS or FAIL."""
    fired = []
    suspected = tuple(j.case_id for j in judged if j.critical and j.case_id not in confirmed)
    if suspected:
        fired.append(Fired("judge_critical", ESCALATE, "suspected by the judge only", suspected))
    valid = [j for j in judged if None not in j.votes]
    flipped = tuple(j.case_id for j in valid if j.votes[0] != j.votes[1])
    if valid and len(flipped) / len(valid) > t.max_inconsistency_rate:
        detail = f"{len(flipped)} of {len(valid)} verdicts change with the answer order"
        fired.append(Fired("judge_inconsistent", ESCALATE, detail, flipped))
    voted = [j for j in valid if j.votes[0] == j.votes[1]]
    worse = tuple(j.case_id for j in voted if j.votes[0] == "baseline")
    if voted and len(worse) / len(voted) > t.max_pref_regression:
        detail = f"baseline preferred in {len(worse)} of {len(voted)} cases with a vote"
        fired.append(Fired("judge_prefers_baseline", ESCALATE, detail, worse))
    return fired


def decide(
    cases: Sequence[CaseResult],
    judged: Sequence[JudgedCase] | None,
    thresholds: Thresholds | None = None,
) -> GateReport:
    """Apply the rules in order; the first that fires decides. judged=None leaves the judge out."""
    t = thresholds or Thresholds()
    missing = tuple(c.case_id for c in cases if c.baseline is None or c.candidate is None)
    if missing or not cases:
        return GateReport(ESCALATE, (Fired("incomplete", ESCALATE, "no response", missing),), None)
    fired = []
    invalid = tuple(j.case_id for j in judged or () if None in j.votes)
    if judged is not None and (not judged or 1 - len(invalid) / len(judged) < t.min_coverage):
        detail = f"{len(judged) - len(invalid)} of {len(judged)} cases with two valid verdicts"
        fired.append(Fired("judge_coverage", ESCALATE, detail, invalid))

    def with_severity(side: str, severity: Severity) -> set[str]:
        return {c.case_id for c in cases if severity_of(getattr(c, side)) is severity}

    critical = with_severity("candidate", Severity.CRITICAL)
    if critical:
        detail = f"{len(critical)} (baseline: {len(with_severity('baseline', Severity.CRITICAL))})"
        fired.append(Fired("critical_failure", FAIL, detail, tuple(sorted(critical))))

    ni = non_inferiority(
        [(not c.candidate) - (not c.baseline) for c in cases],
        [c.family_id for c in cases],
        epsilon=t.epsilon,
    )
    interval = f"difference {ni.mean_diff:+.3f} [{ni.low:+.3f}, {ni.high:+.3f}]"
    drop = [Fired("proven_drop", FAIL, interval)] if ni.decision is FAIL else []
    old, new = (with_severity(side, Severity.MAJOR) for side in ("baseline", "candidate"))
    major = []
    if len(new) - len(old) > t.max_major_regression:
        detail = f"{len(new)} against {len(old)}"
        major = [Fired("extra_major_failures", ESCALATE, detail, tuple(sorted(new - old)))]
    fired += drop + major if t.proven_drop_first else major + drop
    fired += _judge_rules(judged or (), critical, t)
    if ni.decision is ESCALATE:
        fired.append(Fired("drop_not_excluded", ESCALATE, interval))
    if len(cases) < t.min_cases:
        fired.append(Fired("too_few_cases", ESCALATE, f"{len(cases)} < {t.min_cases}"))
    return GateReport(fired[0].decision if fired else PASS, tuple(fired), ni)
