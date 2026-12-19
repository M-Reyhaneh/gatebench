"""Price table, cost ledger and the dollar cap. MOCK ONLY: httpx.MockTransport and FakeJudge."""

import sqlite3
from decimal import Decimal

import httpx
import pytest

from gatebench import cli
from gatebench.budget import (
    MESSAGE_OVERHEAD_TOKENS,
    REQUEST_OVERHEAD_TOKENS,
    BudgetedJudge,
    BudgetExceeded,
    CostLedger,
    input_token_bound,
    output_tokens,
)
from gatebench.judges.base import (
    GenerationSettings,
    JudgeRequest,
    ModelInfo,
    RawCompletion,
    call_judge,
)
from gatebench.judges.fake import FakeJudge, verdict_text
from gatebench.judges.openai_compat import OpenAICompatibleJudge
from gatebench.judges.prompts import load_template
from gatebench.judges.verdict import verdict_json_schema
from gatebench.pricing import PRICES, Price, UnknownPriceError, price_for
from gatebench.runner import RunSpec, RunStore, execute_run, items_for_subset

GEMINI = ("generativelanguage.googleapis.com", "gemini-3.5-flash-lite")
PRICE = PRICES[GEMINI]
INFO = ModelInfo(provider=GEMINI[0], model_id=GEMINI[1], kind="live")
TEST_PRICE = Price(Decimal("1"), Decimal("2"), tier="test", source="test", verified_on="2026-12-19")


def make_request(content: str = "judge this", max_tokens: int = 400) -> JudgeRequest:
    return JudgeRequest(
        item_id="q81|alpha|beta|t1",
        order=1,
        messages=({"role": "system", "content": "sys"}, {"role": "user", "content": content}),
        answer_a="alpha answer",
        answer_b="beta answer",
        settings=GenerationSettings(max_tokens=max_tokens),
        prompt_version="v-test",
        prompt_sha256="0" * 64,
        json_schema=verdict_json_schema(),
    )


def worst_case(request: JudgeRequest, price: Price = PRICE) -> int:
    return price.cost_nano(input_token_bound(request.messages), request.settings.max_tokens)


class Counting:
    """MockTransport handler that counts the HTTP requests that actually reach the 'network'."""

    def __init__(self, status=200, usage=None):
        self.requests = 0
        self.status = status
        self.usage = {"prompt_tokens": 100, "completion_tokens": 50} if usage is None else usage

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests += 1
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "boom"}})
        body = {
            "id": "r1",
            "model": GEMINI[1],
            "choices": [{"finish_reason": "stop", "message": {"content": verdict_text("A")}}],
            "usage": self.usage,
        }
        return httpx.Response(200, json=body)


def gemini_judge(handler) -> OpenAICompatibleJudge:
    return OpenAICompatibleJudge(
        base_url="https://mock.test/v1beta/openai",
        model=GEMINI[1],
        api_key="test-key-not-real",
        provider=GEMINI[0],
        transport=httpx.MockTransport(handler),
    )


@pytest.fixture
def ledger(tmp_path):
    with CostLedger(tmp_path / "ledger.sqlite") as led:
        yield led


def rows(ledger: CostLedger) -> list[tuple]:
    return ledger._db.execute(
        "SELECT state, reserved_nano, actual_nano, cost_basis, exceeded_reservation"
        " FROM cost_ledger ORDER BY created_at"
    ).fetchall()


# ----------------------------------------------------------------- prices and bounds


def test_gemini_price_is_the_verified_paid_tier_price():
    assert price_for(*GEMINI) is PRICE
    assert (PRICE.input_usd_per_mtok, PRICE.output_usd_per_mtok) == (
        Decimal("0.30"),
        Decimal("2.50"),
    )
    assert PRICE.verified_on == "2026-12-19"
    # $0.30 / 1M tokens = 300 nano-USD per token; integer arithmetic is exact.
    assert PRICE.cost_nano(1_000_000, 0) == 300_000_000
    assert PRICE.cost_nano(557, 278) == 557 * 300 + 278 * 2500


def test_unknown_model_has_no_price_and_cannot_be_wrapped():
    with pytest.raises(UnknownPriceError):
        price_for(GEMINI[0], "some-unlisted-model")
    judge = OpenAICompatibleJudge(
        base_url="https://mock.test", model="unlisted", api_key="k", provider="mock"
    )
    with pytest.raises(UnknownPriceError):
        BudgetedJudge(judge, CostLedger(":memory:"))


def test_price_finer_than_one_nano_per_token_is_rejected():
    with pytest.raises(ValueError):
        _ = Price(Decimal("0.0001"), Decimal("1"), "t", "s", "d").input_nano_per_token


def test_input_bound_counts_utf8_bytes_not_characters():
    messages = [{"role": "user", "content": "سلام"}]  # 4 characters, 8 bytes
    assert input_token_bound(messages) == 8 + MESSAGE_OVERHEAD_TOKENS + REQUEST_OVERHEAD_TOKENS


def test_output_tokens_include_thinking_tokens_reported_only_in_total():
    raw = RawCompletion(
        "x", prompt_tokens=100, completion_tokens=50, provider_meta={"total_tokens": 400}
    )
    assert output_tokens(raw) == 300
    assert output_tokens(RawCompletion("x", prompt_tokens=100, completion_tokens=50)) == 50
    assert output_tokens(RawCompletion("x", prompt_tokens=100)) is None


# ----------------------------------------------------------------- the cap (stage G3 "done" test)


def test_over_cap_call_is_refused_before_any_http_request(tmp_path):
    request = make_request()
    handler = Counting()
    # Cap one nano-USD below this request's worst case: the call must not be sent.
    cap_usd = Decimal(worst_case(request) - 1) / 10**9
    with CostLedger(tmp_path / "ledger.sqlite", cap_usd=cap_usd) as ledger:
        judge = BudgetedJudge(gemini_judge(handler), ledger)
        with pytest.raises(BudgetExceeded):
            call_judge(judge, request, max_retries=2)
        assert handler.requests == 0
        assert rows(ledger) == []


def test_call_exactly_at_the_cap_is_allowed(tmp_path):
    request = make_request()
    handler = Counting()
    cap_usd = Decimal(worst_case(request)) / 10**9
    with CostLedger(tmp_path / "ledger.sqlite", cap_usd=cap_usd) as ledger:
        call_judge(BudgetedJudge(gemini_judge(handler), ledger), request)
        assert handler.requests == 1


def test_spent_cost_persists_and_blocks_later_calls(tmp_path):
    path = tmp_path / "ledger.sqlite"
    request = make_request()
    actual = PRICE.cost_nano(100, 50)
    cap_usd = Decimal(actual + worst_case(request) - 1) / 10**9  # room for one call, not two
    with CostLedger(path, cap_usd=cap_usd) as ledger:
        call_judge(BudgetedJudge(gemini_judge(Counting()), ledger), request)
    handler = Counting()
    with CostLedger(path, cap_usd=cap_usd) as ledger:  # a new process sees the old spending
        assert ledger.summary().settled_nano == actual
        with pytest.raises(BudgetExceeded):
            call_judge(BudgetedJudge(gemini_judge(handler), ledger), request)
    assert handler.requests == 0


def test_open_reservation_counts_against_the_cap(ledger):
    ledger.cap_nano = 1000
    ledger.reserve("crashed", info=INFO, price=PRICE, worst_nano=900)  # never settled
    with pytest.raises(BudgetExceeded):
        ledger.reserve("next", info=INFO, price=PRICE, worst_nano=101)
    assert ledger.summary().open_reserved_nano == 900


# ----------------------------------------------------------------- settlement


def test_successful_call_is_settled_with_the_reported_usage(ledger):
    request = make_request()
    call = call_judge(BudgetedJudge(gemini_judge(Counting()), ledger), request)
    assert call.outcome.status.value == "OK"
    assert rows(ledger) == [("settled", worst_case(request), PRICE.cost_nano(100, 50), "usage", 0)]


def test_failed_attempts_are_each_charged_the_worst_case(ledger):
    request = make_request()
    handler = Counting(status=500)
    call = call_judge(
        BudgetedJudge(gemini_judge(handler), ledger), request, max_retries=1, sleep=lambda _: None
    )
    assert call.outcome.status.value == "EXECUTION_ERROR"
    assert handler.requests == 2
    w = worst_case(request)
    assert rows(ledger) == [("settled", w, w, "worst_case", 0)] * 2


def test_missing_usage_is_charged_the_worst_case(ledger):
    request = make_request()
    call_judge(BudgetedJudge(gemini_judge(Counting(usage={})), ledger), request)
    w = worst_case(request)
    assert rows(ledger) == [("settled", w, w, "worst_case", 0)]


def test_usage_above_the_reservation_is_recorded_and_flagged(ledger):
    request = make_request(max_tokens=10)
    handler = Counting(usage={"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 5000})
    call_judge(BudgetedJudge(gemini_judge(handler), ledger), request)
    ((_, reserved, actual, basis, exceeded),) = rows(ledger)
    assert actual == PRICE.cost_nano(20, 4980) > reserved
    assert (basis, exceeded) == ("usage", 1)
    assert ledger.summary().exceeded_calls == 1


def test_reserve_and_settle_are_idempotent(ledger):
    ledger.reserve("a1", info=INFO, price=PRICE, worst_nano=500)
    ledger.reserve("a1", info=INFO, price=PRICE, worst_nano=500)
    ledger.settle("a1", prompt_tokens=1, output_tokens=0)
    ledger.settle("a1", prompt_tokens=1000, output_tokens=1000)
    assert rows(ledger) == [("settled", 500, 300, "usage", 0)]


def test_ledger_rejects_invalid_state(ledger):
    with pytest.raises(sqlite3.IntegrityError):
        ledger._db.execute(
            "INSERT INTO cost_ledger (attempt_id, created_at, provider, model_id, state,"
            " input_nano_per_token, output_nano_per_token, price_tier, price_verified_on,"
            " reserved_nano) VALUES ('x', 't', 'p', 'm', 'paid', 1, 1, 't', 'd', 1)"
        )


# ----------------------------------------------------------------- runner and CLI


def test_runner_stops_with_budget_capped_and_sends_nothing(synthetic, tmp_path):
    votes, manifest = synthetic
    items = items_for_subset(votes, manifest, "dev_eval")
    fake = FakeJudge.always("A")
    spec = RunSpec(run_id="r-budget", subset="dev_eval", call_cap=100)
    with (
        RunStore(tmp_path / "runs.sqlite") as store,
        CostLedger(":memory:", cap_usd=Decimal(0)) as led,
    ):
        result = execute_run(
            spec, items, BudgetedJudge(fake, led, TEST_PRICE), load_template(), store, None
        )
        assert result.status == "budget_capped"
        assert fake.calls == []
        assert store.open_units("r-budget")  # resumable once the budget allows it


def test_runner_records_one_ledger_row_per_attempt(synthetic, tmp_path):
    votes, manifest = synthetic
    items = items_for_subset(votes, manifest, "dev_eval")
    fake = FakeJudge.always("A")
    spec = RunSpec(run_id="r-ok", subset="dev_eval", call_cap=100_000)
    with RunStore(tmp_path / "runs.sqlite") as store, CostLedger(":memory:") as led:
        result = execute_run(
            spec, items, BudgetedJudge(fake, led, TEST_PRICE), load_template(), store, None
        )
        assert result.status == "completed"
        assert led.summary().settled_calls == len(fake.calls)


def test_cli_budget_report(tmp_path, monkeypatch, capsys):
    path = tmp_path / "cost_ledger.sqlite"
    monkeypatch.setattr(cli, "COST_LEDGER_PATH", path)
    assert cli.main(["budget", "report"]) == 0
    assert "No cost ledger yet" in capsys.readouterr().out
    assert not path.exists()  # the report never creates the ledger

    with CostLedger(path) as led:
        led.reserve("a1", info=INFO, price=PRICE, worst_nano=10_000)
        led.settle("a1", prompt_tokens=10, output_tokens=2)  # 10*300 + 2*2500 = 8000 nano
    assert cli.main(["budget", "report"]) == 0
    out = capsys.readouterr().out
    assert "Budget cap:          $15.000000" in out
    assert "Spent (settled):     $0.000008 over 1 attempt(s)" in out
    assert "Remaining:           $14.999992" in out
