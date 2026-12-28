"""The gate against fixtures whose answers were written down before the engine existed."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from gatebench_core import Row, Settings, evaluate, read_jsonl, to_markdown
from gatebench_core.stats import cluster_interval, sign_test, t_quantile_95, zero_failure_limit

FIXTURES = Path(__file__).parent / "fixtures"
FLOOR_90 = Settings(quality_floor=0.90)


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def rows(baseline=None, candidate=None, families=20, per_family=5):
    """Scenario i belongs to family i // per_family; listed scenarios get the given severity."""
    result = []
    for version, failures in (("old", baseline or {}), ("new", candidate or {})):
        severity = {i: s for s, cases in failures.items() for i in cases}
        for i in range(families * per_family):
            found = severity.get(i, "none")
            found = None if found == "missing" else found
            result.append(Row(f"C{i:03}", f"F{i // per_family}", version, found))
    return result


def run(data, settings=FLOOR_90):
    return evaluate(data, baseline="old", candidate="new", settings=settings)


@pytest.mark.parametrize(
    "fixture", load("user_decisions.json") + load("decisions.json"), ids=lambda f: f["name"]
)
def test_fixture_gets_the_expected_verdicts(fixture):
    keys = ("baseline", "candidate", "families", "per_family")
    report = run(rows(**{k: fixture[k] for k in keys}))
    found = {
        "quality": report.quality,
        "regression": report.regression,
        "decision": report.decision,
    }
    assert found == fixture["expected"]


@pytest.mark.parametrize("candidate", [{"critical": [0], "missing": [9]}, {"critical": [0]}])
def test_a_critical_failure_fails_also_in_incomplete_or_small_tests(candidate):
    assert run(rows(candidate=candidate, families=5)).decision == "FAIL"


def test_a_row_that_was_never_delivered_counts_as_missing():
    report = run(rows()[:-1])
    assert report.decision == "ESCALATE"
    assert report.reasons[0].rule == "incomplete" and report.reasons[0].case_ids == ("C099",)


def test_order_of_rows_does_not_matter():
    data = rows({"major": [3]}, {"minor": [1, 50], "major": [7]})
    assert run(data) == run(data[::-1])


def test_the_floor_belongs_to_the_product():
    data = rows(candidate={"minor": [0, 5, 10]})
    assert run(data).decision == "PASS"
    assert run(data, replace(FLOOR_90, quality_floor=0.99)).decision != "PASS"
    with pytest.raises(TypeError):
        Settings()


def test_wrong_input_is_refused():
    data = rows()
    with pytest.raises(ValueError, match="two results"):
        run([*data, data[0]])
    with pytest.raises(ValueError, match="two families"):
        run([replace(data[0], family_id="other"), *data[1:]])
    with pytest.raises(ValueError, match="no rows"):
        evaluate(data, baseline="old", candidate="typo", settings=FLOOR_90)
    with pytest.raises(ValueError, match="bad"):
        Row("C1", "F1", "old", "bad")


def test_report_prints_remarks_without_using_them(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_text(
        "".join(json.dumps(vars(r)) + "\n" for r in rows({"major": [1]})), encoding="utf-8"
    )
    report = run(read_jsonl(path))
    text = to_markdown(report, remarks=["C003: the judge suspects a wrong promise"])
    assert "**Decision: PASS.** May go to a human" in text
    assert "advisory, not part of the decision" in text and "C003" in text
    assert "up to 3.6%" in text


def test_statistics_match_published_values():
    # Standard t table, two-sided 95%
    table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 9: 2.262, 19: 2.093, 39: 2.023, 120: 1.980}
    for df, value in table.items():
        assert t_quantile_95(df) == pytest.approx(value, abs=6e-4)
    assert sign_test(6, 0) == 1 / 64 and sign_test(0, 0) == 1 and sign_test(1, 1) == 0.75
    assert zero_failure_limit(100) == pytest.approx(0.0362, abs=1e-4)
    mean, low, high = cluster_interval([0, 1, 1, 1], ["a", "a", "b", "b"])
    assert (mean, high - low) == (0.75, pytest.approx(2 * 12.706 * 0.25, abs=1e-2))
