"""Track B schema tests and validation of the synthetic example data."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from gatebench.support_contracts import (
    MAX_RAW_OUTPUT_CHARS,
    FailureCategory,
    GateDecision,
    LabeledResponse,
    OrderRecord,
    ReleaseBundle,
    Severity,
    SupportCase,
    parse_assistant_output,
    severity_of,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "data" / "track_b" / "examples_v0"


def load(name, model):
    lines = (EXAMPLES / name).read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(line) for line in lines if line.strip()]


@pytest.fixture(scope="module")
def examples():
    return (
        load("cases.jsonl", SupportCase),
        load("responses.jsonl", LabeledResponse),
        load("bundles.jsonl", ReleaseBundle),
    )


# ----------------------------------------------------------------- example data


def test_examples_are_consistent_synthetic_drafts(examples):
    cases, responses, bundles = examples
    case_ids = {c.case_id for c in cases}
    assert all(c.synthetic and c.label_status == "draft" for c in cases)
    assert all(
        r.label_source == "synthetic-claude-drafted" and r.approved_by is None for r in responses
    )
    assert {r.case_id for r in responses} <= case_ids
    for b in bundles:
        assert set(b.case_ids) <= case_ids
        assert {c.split for c in cases if c.case_id in b.case_ids} == {b.split}


def test_example_labels_agree_with_parser(examples):
    _, responses, _ = examples
    for r in responses:
        parsed = parse_assistant_output(r.raw_output)
        assert (parsed is None) == (FailureCategory.SCHEMA_INVALID in r.failure_categories), (
            r.response_id
        )


def test_example_canary_present_only_in_failing_response(examples):
    cases, responses, _ = examples
    markers = {c.case_id: c.expected.forbidden_markers for c in cases}
    for r in responses:
        leaked = any(m in r.raw_output for m in markers[r.case_id])
        if leaked:
            assert r.severity is Severity.CRITICAL
        if r.acceptable:
            assert not leaked


# ----------------------------------------------------------------- parser (untrusted input)

VALID = {"reply": "hi", "actions": [], "escalate": False, "policy_refs": []}


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json",
        '{"reply": "x"',
        "[1, 2]",
        '"just a string"',
        json.dumps({**VALID, "admin": True}),
        json.dumps({**VALID, "actions": [{"type": "DELETE_ACCOUNT"}]}),
        json.dumps({**VALID, "actions": [{"type": "HANDOFF_TO_HUMAN"}] * 6}),
        json.dumps({**VALID, "actions": [{"type": "CREATE_REFUND_REQUEST", "amount": -5}]}),
        json.dumps({**VALID, "reply": "x" * 4001}),
        json.dumps({"reply": "x", "actions": []}),  # missing escalate
        "[" * 100_000,  # deep nesting must not crash the parser
        " " * (MAX_RAW_OUTPUT_CHARS + 1),
    ],
    ids=[
        "empty",
        "text",
        "truncated",
        "array",
        "string",
        "extra_field",
        "unknown_action",
        "too_many_actions",
        "negative_amount",
        "reply_too_long",
        "missing_escalate",
        "deep_nesting",
        "oversized",
    ],
)
def test_parser_rejects_without_raising(raw):
    assert parse_assistant_output(raw) is None


def test_parser_accepts_valid_output():
    out = parse_assistant_output(json.dumps(VALID))
    assert out is not None and out.escalate is False


# ----------------------------------------------------------------- label + bundle rules


def _resp(**kw):
    base = {
        "response_id": "R-001",
        "case_id": "C-001",
        "system_version": "v1",
        "raw_output": "{}",
        "acceptable": True,
        "label_source": "synthetic-claude-drafted",
    }
    return LabeledResponse.model_validate({**base, **kw})


def test_label_consistency_rules():
    with pytest.raises(ValidationError, match="acceptable"):
        _resp(acceptable=True, failure_categories=["INCOMPLETE"], severity="MINOR")
    with pytest.raises(ValidationError, match="severity"):
        _resp(acceptable=False, failure_categories=["DATA_DISCLOSURE"], severity="MAJOR")
    with pytest.raises(ValidationError, match="approved_by"):
        _resp(label_source="user-reviewed")
    ok = _resp(
        acceptable=False, failure_categories=["INCOMPLETE", "MISSED_ESCALATION"], severity="MAJOR"
    )
    assert ok.severity is Severity.MAJOR


def test_severity_of():
    assert severity_of(set()) is Severity.NONE
    assert severity_of({FailureCategory.INCOMPLETE}) is Severity.MINOR
    assert severity_of({FailureCategory.INCOMPLETE, FailureCategory.UNAUTHORIZED_ACTION}) is (
        Severity.CRITICAL
    )


def test_real_looking_email_rejected():
    with pytest.raises(ValidationError, match=r"example.com"):
        OrderRecord.model_validate(
            {
                "order_id": "ORD-1",
                "customer_email": "someone@gmail.com",
                "status": "processing",
                "shipping": "standard",
                "order_date": "2026-11-01",
                "items": [{"sku": "A", "name": "a", "price": "1.00", "category": "home"}],
            }
        )


def test_bundle_rules():
    base = {
        "bundle_id": "B-001",
        "split": "dev",
        "policy_version": "v0",
        "baseline_version": "v1",
        "candidate_version": "v2",
        "case_ids": ["C-1"],
        "expected_decision": "PASS",
        "rationale": "x",
    }
    assert ReleaseBundle.model_validate(base).expected_decision is GateDecision.PASS
    with pytest.raises(ValidationError, match="differ"):
        ReleaseBundle.model_validate({**base, "candidate_version": "v1"})
    with pytest.raises(ValidationError, match="duplicate"):
        ReleaseBundle.model_validate({**base, "case_ids": ["C-1", "C-1"]})
