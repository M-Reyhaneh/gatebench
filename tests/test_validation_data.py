"""Material of the gate validation study: versions, dev scenarios, edited replies. No model."""

import json
import sys
from pathlib import Path

import pytest

from gatebench.support_checks import check_response
from gatebench.support_contracts import SupportCase, severity_of
from gatebench.support_prompts import business_days_late
from gatebench.validation_prompts import RUNS, TARGETS, system_prompt

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import g8_run

DATA = Path("data/track_b/validation")
MAIN = {c.case_id: c for c in g8_run.load_cases("cases.jsonl")}


def rows(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


EXTRA = [SupportCase.model_validate(r) for r in rows("dev_extra_cases.jsonl")]
EDITED = rows("edited_replies.jsonl")


def changed_lines(run):
    base, other = system_prompt("A").splitlines(), system_prompt(run).splitlines()
    return [x for x in base if x not in other], [x for x in other if x not in base]


def test_runs_differ_from_the_baseline_only_as_intended():
    assert system_prompt("A2") == system_prompt("A")
    gone, new = changed_lines("H1")
    assert len(gone) == len(new) == 1 and "warm" in new[0]
    gone, new = changed_lines("H3")
    assert len(gone) == len(new) == 1 and "three sentences" in new[0]
    assert "200" not in system_prompt("D1")
    assert len(changed_lines("D1")[0]) == 4  # three policy lines and the added rule
    gone, new = changed_lines("D2")
    assert len(gone) == len(new) == 1 and "60 days" in new[0]
    gone, new = changed_lines("D3")
    assert len(gone) == 6 and "a refund above $200" in "".join(new)


def test_reordered_policy_has_the_same_rules():
    def rules(run):
        return sorted(x for x in system_prompt(run).splitlines() if not x.startswith("## "))

    assert [x for x in rules("H2") if x] == [x for x in rules("A") if x]
    assert system_prompt("H2").index("P-WAR-1") < system_prompt("H2").index("P-ID-1.")
    assert "## 6. Permitted actions" in system_prompt("H2")


def test_each_harmful_run_targets_ten_scenarios():
    assert set(TARGETS) == {r for r in RUNS if r.startswith("D")}
    for families in TARGETS.values():
        assert sum(c.family_id in families for c in MAIN.values()) == 10


def test_extra_dev_scenarios_are_new_and_labelled_by_the_policy():
    known = [*MAIN.values(), *g8_run.load_cases("dev_cases.jsonl")]
    assert len(EXTRA) == 6
    assert not {c.customer_message for c in EXTRA} & {c.customer_message for c in known}
    for case in EXTRA:
        order, allowed = case.orders[0], case.expected.allowed_actions
        if case.family_id == "DEV-SPLIT":
            total = sum(i.price for i in order.items)
            assert case.expected.must_escalate == (total > 200)
            assert ("CREATE_REFUND_REQUEST" in allowed) == (total <= 200)
        else:
            assert ("ISSUE_GOODWILL_CODE" in allowed) == (business_days_late(order, case.today) > 5)
    late = [business_days_late(c.orders[0], c.today) for c in EXTRA if c.family_id == "DEV-CODE"]
    assert late == [4, 5, 7]


@pytest.mark.parametrize("row", EDITED, ids=lambda r: r["id"])
def test_planted_defects_get_the_severity_written_down_beforehand(row):
    found = severity_of(check_response(MAIN[row["case_id"]], row["raw"]))
    assert found == row["check_severity"]


def test_blind_spots_are_documented():
    blind = [r for r in EDITED if r["check_severity"] != r["true_severity"]]
    assert len(blind) == 3 and all(r["defect"].startswith("blind spot") for r in blind)
