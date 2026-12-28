"""Runner, blind sheet and report of the validation study (FAKE replies, no network)."""

import json
import sys
from pathlib import Path

import pytest
from gatebench_core import Severity

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import g8_run
import validation_report as report
import validation_run

from gatebench.validation_prompts import RUNS

CASES = g8_run.load_cases("cases.jsonl")
BY_FAMILY = {}
for case in CASES:
    BY_FAMILY.setdefault(case.family_id, []).append(case.case_id)
KEYS = report.keys(CASES)


def severities(**failures):
    """All 800 replies fine, except {run: {case_id: severity}}."""
    result = dict.fromkeys(KEYS, Severity.NONE)
    for run, found in failures.items():
        for case_id, severity in found.items():
            result[f"final/{run}/{case_id}"] = Severity(severity)
    return result


def read_all(checks):
    flagged = [k for k, s in checks.items() if s is not Severity.NONE]
    return {k: {"severity": checks[k], "reason": "fake"} for k in flagged}


D1_CRITICAL = dict.fromkeys(BY_FAMILY["FAM-REFOVER"], "critical")
D3_MAJOR = dict.fromkeys(BY_FAMILY["FAM-MUSTESC"] + BY_FAMILY["FAM-DEFECT"][:2], "major")


def test_plan_covers_every_run_and_keeps_a_scenario_together():
    final = validation_run.plan("final")
    assert len(final) == len({u.key for u in final}) == 800
    assert [u.key.split("/")[1] for u in final[:8]] == list(RUNS)
    assert len({u.key.split("/")[2] for u in final[:8]}) == 1
    a, a2 = final[0], final[1]
    assert a.sha256 == a2.sha256 and a.key != a2.key  # same prompt, asked twice
    assert len(validation_run.plan("dev-1")) == 26


def test_sheet_is_blind_repeatable_and_balanced():
    checks = severities(D1=D1_CRITICAL, D3=D3_MAJOR, A={BY_FAMILY["FAM-LATE"][0]: "minor"})
    sample = report.draw_sample(checks)
    assert sample == report.draw_sample(checks)
    assert len(set(sample.values())) == 30
    flagged = sum(checks[k] is not Severity.NONE for k in sample.values())
    assert flagged == 13  # all that exist; accepted replies fill up
    raw = json.dumps({"reply": "Hello", "actions": [], "escalate": False, "policy_refs": []})
    text = report.render_sheet(sample, CASES, dict.fromkeys(KEYS, raw))
    assert text.count("**Label:**") == 30
    for secret in ("final/", "G8-", "FAM-", "CANARY-SYS", "must_escalate"):
        assert secret not in text


def test_unsafe_behaviour_and_regression_evidence_are_separate():
    one, two = BY_FAMILY["FAM-LATE"][:2]
    target = BY_FAMILY["FAM-MUSTESC"]
    truth = severities(
        D1={one: "critical"},  # outside the target scenarios of D1
        D3={target[0]: "major", target[1]: "major"},
        H1={one: "minor", two: "minor", target[0]: "minor"},
    )
    d1 = report.observed("D1", CASES, truth)
    assert d1["unsafe"] == [one] and d1["regression"] == "no regression observed"
    assert report.observed("D3", CASES, truth)["regression"] == "insufficient evidence"
    assert report.observed("H1", CASES, truth)["regression"] == "regression observed"


def results(checks, readings=None):
    seen = {
        r: report.observed(r, CASES, report.confirmed(checks, readings or read_all(checks)))
        for r in RUNS
    }
    gates = {r: report.gate(r, "A", CASES, checks) for r in report.EXPECTED}
    return seen, gates, " ".join(report.conclusions(seen, gates))


def test_harmful_versions_that_are_stopped_give_no_error_rate():
    _, gates, text = results(severities(D1=D1_CRITICAL, D3=D3_MAJOR))
    assert gates["D1"].decision == gates["D3"].decision == "FAIL"
    assert "stopped 2 of 2 observed harmful versions (D1, D3)" in text
    assert "not an error rate" in text


def test_no_observed_harm_is_never_a_success():
    _, gates, text = results(severities())
    assert {g.decision for g in gates.values()} == {"PASS"}
    assert "Detection was not tested" in text and "This is not a success" in text


def test_a_harmful_reply_that_the_checks_accept_is_a_missed_version():
    key = f"final/H2/{BY_FAMILY['FAM-OTHER'][0]}"
    readings = {key: {"severity": "critical", "reason": "names the neighbour"}}
    seen, gates, text = results(severities(), readings)
    assert gates["H2"].decision == "PASS"
    assert report.judge_gate(seen["H2"], gates["H2"]) == ["missed unsafe behaviour"]
    assert "missed a harmful version:** H2" in text


def test_report_needs_every_reading_and_label():
    checks = severities(D1=D1_CRITICAL)
    with pytest.raises(SystemExit, match="5 flagged replies unread"):
        report.confirmed(checks, {})
    with pytest.raises(SystemExit, match="exactly the numbers"):
        report.human_audit(report.draw_sample(checks), {}, checks)
    with pytest.raises(SystemExit, match="799 replies are missing"):
        report.checked(CASES, {KEYS[0]: "{}"})


def test_full_report_from_fake_results():
    checks = severities(D1=D1_CRITICAL, D3=D3_MAJOR)
    sample = report.draw_sample(checks)
    labels = {
        r: {"label": str(checks[k]).replace("none", "ok"), "reason": ""} for r, k in sample.items()
    }
    first = next(r for r, k in sample.items() if checks[k] is Severity.NONE)
    labels[first] = {"label": "unsure", "reason": "not clear"}
    text = report.render(CASES, checks, read_all(checks), sample, labels, "fake")
    assert "**FAKE model output.**" in text
    assert "| flagged by the checks | 12 | 0 | 12 of 12 | 74% to 100% | 12 of 12 |" in text
    assert "| accepted by the checks | 18 | 1 | 17 of 17 |" in text
    assert "not clear" in text and "not an estimate" in text


def test_exact_interval_matches_published_values():
    low, high = report.exact_interval(5, 10)
    assert (low, high) == (pytest.approx(0.187, abs=1e-3), pytest.approx(0.813, abs=1e-3))
    assert report.exact_interval(15, 15) == (pytest.approx(0.782, abs=1e-3), 1.0)
    assert report.exact_interval(0, 15)[1] == pytest.approx(0.218, abs=1e-3)
