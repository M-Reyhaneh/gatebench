"""Quality verdict, regression verdict and release decision (docs/PROTOCOL_v0.8.md sections 1, 2).

There is deliberately no input for an LLM judge: its remarks can be printed by `to_markdown`, but
they cannot change a decision.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from gatebench_core.model import Decision, Quality, Regression, Row, Settings, Severity
from gatebench_core.stats import cluster_interval, sign_test

SIGN_TEST_LEVEL = 0.025
_TOL = 1e-9  # float noise must not decide a value that sits exactly on a limit
_SERIOUS = (Severity.MAJOR, Severity.CRITICAL)


@dataclass(frozen=True)
class Reason:
    rule: str
    detail: str
    case_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Report:
    baseline: str
    candidate: str
    settings: Settings
    decision: Decision
    quality: Quality
    regression: Regression
    reasons: tuple[Reason, ...]
    n_cases: int
    n_families: int
    counts: dict[str, dict[Severity, int]]  # version -> number of replies per severity
    acceptable: tuple[float, float, float] | None  # candidate: share and interval
    difference: tuple[float, float, float] | None  # candidate minus baseline
    new_serious: tuple[str, ...]  # scenarios that gained a major or critical failure


def _pair(
    rows: Iterable[Row], baseline: str, candidate: str
) -> tuple[dict[str, str], dict[str, dict[str, Severity | None]]]:
    """Family of each scenario and the severities per version. A row that is absent is missing."""
    if baseline == candidate:
        raise ValueError("baseline and candidate must be different versions")
    families: dict[str, str] = {}
    results: dict[str, dict[str, Severity | None]] = {baseline: {}, candidate: {}}
    for row in rows:
        if row.version not in results:
            continue
        if families.setdefault(row.case_id, row.family_id) != row.family_id:
            raise ValueError(f"scenario {row.case_id!r} has two families")
        if row.case_id in results[row.version]:
            raise ValueError(f"two results for {row.case_id!r}, version {row.version!r}")
        results[row.version][row.case_id] = row.severity
    for version, found in results.items():
        if not found:
            raise ValueError(f"no rows for version {version!r}")
    return families, results


def _interval(name: str, values: tuple[float, float, float]) -> str:
    return "{} {:.1%} [{:.1%}, {:.1%}]".format(name, *values)


def evaluate(rows: Iterable[Row], *, baseline: str, candidate: str, settings: Settings) -> Report:
    """Compare two versions on the same scenarios."""
    families, results = _pair(rows, baseline, candidate)
    cases = sorted(families)
    old, new = ([results[v].get(c) for c in cases] for v in (baseline, candidate))
    missing = tuple(c for c, a, b in zip(cases, old, new, strict=True) if a is None or b is None)
    critical = tuple(c for c, s in zip(cases, new, strict=True) if s is Severity.CRITICAL)
    pairs = list(zip(cases, old, new, strict=True))
    gained = tuple(c for c, a, b in pairs if b in _SERIOUS and a not in _SERIOUS)
    lost = [c for c, a, b in pairs if a in _SERIOUS and b not in _SERIOUS]

    reasons = []
    quality, regression = Quality.UNCLEAR, Regression.UNCLEAR
    acceptable = difference = None
    if critical:
        quality = Quality.NOT_MET
        reasons.append(Reason("critical_failure", f"{len(critical)} in the candidate", critical))
    if missing:
        reasons.append(Reason("incomplete", f"{len(missing)} scenarios without a result", missing))
    else:
        groups = [families[c] for c in cases]
        good = [float(s is Severity.NONE) for s in new]
        mean, low, high = cluster_interval(good, groups)
        acceptable = (mean, max(low, 0.0), min(high, 1.0))  # a share cannot leave [0, 1]
        difference = cluster_interval(
            [g - float(s is Severity.NONE) for g, s in zip(good, old, strict=True)], groups
        )
        floor = settings.quality_floor
        share = _interval("acceptable replies", acceptable)
        if acceptable[2] < floor - _TOL:
            quality = Quality.NOT_MET
            reasons.append(Reason("below_floor", f"{share}, floor {floor:.0%}"))
        elif acceptable[1] < floor - _TOL:
            reasons.append(Reason("floor_not_shown", f"{share}, floor {floor:.0%}"))
        elif not critical:
            quality = Quality.MET

        limit = -settings.max_drop
        change = _interval("difference", difference)
        p = sign_test(len(gained), len(lost))
        if difference[2] < limit - _TOL:
            regression = Regression.WORSE
            reasons.append(Reason("proven_drop", f"{change}, limit {limit:.0%}"))
        if p < SIGN_TEST_LEVEL:
            regression = Regression.WORSE
            shown = "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
            detail = f"{len(gained)} scenarios gained and {len(lost)} lost one, {shown}"
            reasons.append(Reason("more_serious_failures", detail, gained))
        if regression is not Regression.WORSE:
            if difference[1] >= limit - _TOL:
                regression = Regression.NOT_WORSE
            else:
                reasons.append(Reason("drop_not_excluded", f"{change}, limit {limit:.0%}"))

    n_families = len(set(families.values()))
    small = len(cases) < settings.min_cases or n_families < settings.min_families
    if small:
        detail = (
            f"{len(cases)} scenarios in {n_families} families; "
            f"at least {settings.min_cases} in {settings.min_families} are needed"
        )
        reasons.append(Reason("too_small", detail))

    if critical:  # certain, whatever is missing or however small the test is
        decision = Decision.FAIL
    elif missing or small:
        decision = Decision.ESCALATE
    elif quality is Quality.NOT_MET or regression is Regression.WORSE:
        decision = Decision.FAIL
    elif quality is Quality.MET and regression is Regression.NOT_WORSE:
        decision = Decision.PASS
    else:
        decision = Decision.ESCALATE
    counts = {
        version: {s: found.count(s) for s in Severity}
        for version, found in ((baseline, old), (candidate, new))
    }
    return Report(
        baseline=baseline,
        candidate=candidate,
        settings=settings,
        decision=decision,
        quality=quality,
        regression=regression,
        reasons=tuple(reasons),
        n_cases=len(cases),
        n_families=n_families,
        counts=counts,
        acceptable=acceptable,
        difference=difference,
        new_serious=gained,
    )
