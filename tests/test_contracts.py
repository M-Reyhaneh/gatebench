import pytest
from pydantic import ValidationError

from gatebench.contracts import JudgeOutcome, OutcomeStatus, Preference

NON_OK = [OutcomeStatus.INVALID_OUTPUT, OutcomeStatus.EXECUTION_ERROR, OutcomeStatus.ABSTAIN]


def test_tie_is_a_preference_not_an_outcome_status():
    assert Preference.TIE.value not in {s.value for s in OutcomeStatus}
    assert {p.value for p in Preference} == {"A", "B", "TIE"}


@pytest.mark.parametrize("pref", list(Preference))
def test_ok_outcome_carries_preference(pref):
    outcome = JudgeOutcome(status=OutcomeStatus.OK, preference=pref)
    assert outcome.is_valid_verdict
    assert outcome.preference is pref


def test_ok_without_preference_is_rejected():
    with pytest.raises(ValidationError):
        JudgeOutcome(status=OutcomeStatus.OK)


@pytest.mark.parametrize("status", NON_OK)
def test_non_ok_outcome_cannot_be_a_tie(status):
    with pytest.raises(ValidationError):
        JudgeOutcome(status=status, preference=Preference.TIE)


@pytest.mark.parametrize("status", NON_OK)
def test_non_ok_outcome_is_not_a_valid_verdict(status):
    outcome = JudgeOutcome(status=status, detail="example")
    assert not outcome.is_valid_verdict
    assert outcome.preference is None


def test_json_round_trip():
    original = JudgeOutcome(status=OutcomeStatus.OK, preference=Preference.B)
    restored = JudgeOutcome.model_validate_json(original.model_dump_json())
    assert restored == original


def test_unknown_values_and_extra_fields_rejected():
    with pytest.raises(ValidationError):
        JudgeOutcome.model_validate({"status": "OK", "preference": "C"})
    with pytest.raises(ValidationError):
        JudgeOutcome.model_validate({"status": "OK", "preference": "A", "confidence": 0.9})


def test_outcome_is_immutable():
    outcome = JudgeOutcome(status=OutcomeStatus.OK, preference=Preference.A)
    with pytest.raises(ValidationError):
        outcome.preference = Preference.B
