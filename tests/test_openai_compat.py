"""OpenAI-compatible adapter tests. MOCK ONLY: httpx.MockTransport, no network calls."""

import json

import httpx
import pytest

from gatebench.contracts import OutcomeStatus
from gatebench.judges.base import GenerationSettings, JudgeError, JudgeRequest, call_judge
from gatebench.judges.fake import verdict_text
from gatebench.judges.openai_compat import OpenAICompatibleJudge
from gatebench.judges.verdict import verdict_json_schema

BASE = "https://mock.test/api/v1"
KEY = "test-key-not-real"


def make_request() -> JudgeRequest:
    return JudgeRequest(
        item_id="q81|alpha|beta|t1",
        order=1,
        messages=({"role": "system", "content": "sys"}, {"role": "user", "content": "judge"}),
        answer_a="alpha answer",
        answer_b="beta answer",
        settings=GenerationSettings(),
        prompt_version="v-test",
        prompt_sha256="0" * 64,
        json_schema=verdict_json_schema(),
    )


def ok_body(content: str = "hello", **extra) -> dict:
    body = {
        "id": "gen-1",
        "model": "served/model",
        "provider": "SomeHost",
        "choices": [
            {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3},
    }
    body.update(extra)
    return body


def judge_with(handler) -> OpenAICompatibleJudge:
    return OpenAICompatibleJudge(
        base_url=BASE + "/",
        model="some/model:free",
        api_key=KEY,
        provider="mock",
        transport=httpx.MockTransport(handler),
    )


def respond(status: int, body=None, headers=None):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body, headers=headers)

    return handler


def raise_(exc_type):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc_type("simulated", request=request)

    return handler


def error_of(handler) -> JudgeError:
    with pytest.raises(JudgeError) as exc:
        judge_with(handler).complete(make_request())
    return exc.value


# ----------------------------------------------------------------- request shape


def test_request_url_headers_and_body():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body())

    judge_with(handler).complete(make_request())
    assert seen["url"] == BASE + "/chat/completions"
    assert seen["auth"] == f"Bearer {KEY}"
    body = seen["body"]
    assert body["model"] == "some/model:free"
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert (body["temperature"], body["max_tokens"], body["top_p"], body["seed"]) == (
        0.0,
        1024,
        1.0,
        20261203,
    )
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "judge_verdict", "schema": verdict_json_schema(), "strict": True},
    }


def test_min_interval_spaces_request_starts():
    now = [100.0]
    waits = []

    def sleep(s):
        waits.append(s)
        now[0] += s

    judge = OpenAICompatibleJudge(
        base_url=BASE,
        model="m",
        api_key=KEY,
        provider="mock",
        transport=httpx.MockTransport(respond(200, ok_body())),
        min_interval_s=4.0,
        sleep=sleep,
        clock=lambda: now[0],
    )
    judge.complete(make_request())  # first request: no wait
    now[0] += 1.5  # the response took 1.5 s
    judge.complete(make_request())
    now[0] += 10.0  # slower than the interval: no wait
    judge.complete(make_request())
    assert waits == [2.5]


def test_gemini_list_wrapped_error_message_is_extracted():
    body = [{"error": {"code": 429, "message": "quota metric x, limit: 15", "status": "R"}}]
    err = error_of(respond(429, body))
    assert err.category == "rate_limited"
    assert str(err) == "rate_limited: HTTP 429: quota metric x, limit: 15"


def test_seed_can_be_omitted_for_providers_that_reject_it():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=ok_body())

    judge = OpenAICompatibleJudge(
        base_url=BASE,
        model="m",
        api_key=KEY,
        provider="mock",
        transport=httpx.MockTransport(handler),
        send_seed=False,
    )
    raw = judge.complete(make_request())
    assert "seed" not in seen["body"]
    assert raw.provider_meta["seed_sent"] is False


def test_success_parses_text_usage_and_meta():
    raw = judge_with(respond(200, ok_body())).complete(make_request())
    assert raw.text == "hello"
    assert (raw.prompt_tokens, raw.completion_tokens) == (12, 3)
    assert raw.inference_ms is None
    assert raw.provider_meta["served_model"] == "served/model"
    assert raw.provider_meta["finish_reason"] == "stop"


def test_missing_usage_is_none_not_zero():
    body = ok_body()
    del body["usage"]
    raw = judge_with(respond(200, body)).complete(make_request())
    assert (raw.prompt_tokens, raw.completion_tokens) == (None, None)


def test_model_info_is_live_and_hides_key():
    judge = judge_with(respond(200, ok_body()))
    info = judge.model_info()
    assert (info.kind, info.provider, info.model_id) == ("live", "mock", "some/model:free")
    assert KEY not in repr(info)


# ----------------------------------------------------------------- error classification


@pytest.mark.parametrize("exc_type", [httpx.ConnectTimeout, httpx.ReadTimeout])
def test_timeouts_are_retryable(exc_type):
    err = error_of(raise_(exc_type))
    assert (err.category, err.retryable) == ("timeout", True)


def test_connection_error_is_retryable():
    err = error_of(raise_(httpx.ConnectError))
    assert (err.category, err.retryable) == ("connection", True)


def test_429_reads_retry_after():
    body = {"error": {"code": 429, "message": "Rate limit exceeded"}}
    err = error_of(respond(429, body, {"Retry-After": "7"}))
    assert (err.category, err.retryable, err.retry_after_s) == ("rate_limited", True, 7.0)
    assert "Rate limit exceeded" in str(err)


def test_429_without_retry_after():
    err = error_of(respond(429, {"error": {"code": 429, "message": "slow down"}}))
    assert err.retry_after_s is None


@pytest.mark.parametrize("status", [500, 502, 503])
def test_server_errors_are_retryable(status):
    err = error_of(respond(status, {"error": {"code": status, "message": "down"}}))
    assert (err.category, err.retryable) == ("server_error", True)


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404])
def test_client_errors_are_not_retried(status):
    err = error_of(respond(status, {"error": {"code": status, "message": "no"}}))
    assert (err.category, err.retryable) == ("client_error", False)
    assert KEY not in str(err)


def test_error_inside_200_is_detected():
    err = error_of(respond(200, {"error": {"code": 502, "message": "all providers failed"}}))
    assert (err.category, err.retryable) == ("server_error", True)


def test_finish_reason_error_is_detected():
    body = ok_body()
    body["choices"][0]["finish_reason"] = "error"
    err = error_of(respond(200, body))
    assert err.category == "server_error"


@pytest.mark.parametrize(
    "body", [{"choices": []}, {"choices": [{"message": {"content": None}}]}, ["not", "a", "dict"]]
)
def test_malformed_200_is_bad_response(body):
    err = error_of(respond(200, body))
    assert (err.category, err.retryable) == ("bad_response", False)


# ----------------------------------------------------------------- end to end via call_judge


def test_call_judge_retries_429_then_parses_verdict():
    responses = iter(
        [
            httpx.Response(429, json={"error": {"code": 429, "message": "busy"}}),
            httpx.Response(200, json=ok_body(verdict_text("A"))),
        ]
    )
    waits = []
    call = call_judge(
        judge_with(lambda request: next(responses)),
        make_request(),
        sleep=waits.append,
        rand=lambda: 1.0,
        base_backoff_s=1,
    )
    assert call.outcome.status is OutcomeStatus.OK
    assert (call.attempts, call.kind, call.provider) == (2, "live", "mock")
    assert waits == [1]
    assert call.prompt_tokens == 12


def test_call_judge_records_each_failed_attempt():
    responses = iter(
        [
            httpx.Response(503, json={"error": {"message": "overloaded"}}),
            httpx.Response(429, json={"error": {"message": "busy"}}),
            httpx.Response(200, json=ok_body(verdict_text("B"))),
        ]
    )
    req = make_request()
    call = call_judge(
        judge_with(lambda r: next(responses)), req, sleep=lambda s: None, rand=lambda: 0.0
    )
    assert call.outcome.status is OutcomeStatus.OK and call.error_category is None
    assert call.attempt_errors == (
        "server_error: HTTP 503: overloaded",
        "rate_limited: HTTP 429: busy",
    )


def test_call_judge_stops_on_401_without_retry():
    waits = []
    call = call_judge(
        judge_with(respond(401, {"error": {"code": 401, "message": "bad key"}})),
        make_request(),
        sleep=waits.append,
    )
    assert call.outcome.status is OutcomeStatus.EXECUTION_ERROR
    assert (call.attempts, call.error_category, waits) == (1, "client_error", [])
    assert "HTTP 401: bad key" in call.outcome.detail  # diagnosable without the key
    assert KEY not in call.outcome.detail


def _clocked_judge(handler, now, **kwargs):
    def sleep(s):
        now[0] += s

    judge = OpenAICompatibleJudge(
        base_url=BASE,
        model="m",
        api_key=KEY,
        provider="mock",
        transport=httpx.MockTransport(handler),
        min_interval_s=4.0,
        sleep=sleep,
        clock=lambda: now[0],
        **kwargs,
    )
    return judge, sleep


def test_latency_excludes_pacing_wait_of_failed_and_successful_attempts():
    now = [100.0]
    statuses = iter([200, 503, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        now[0] += 1.0  # every HTTP exchange takes 1 s
        status = next(statuses)
        return httpx.Response(status, json=ok_body() if status == 200 else {})

    judge, sleep = _clocked_judge(handler, now)
    kwargs = {"sleep": sleep, "clock": lambda: now[0], "rand": lambda: 0.5}
    first = call_judge(judge, make_request(), **kwargs)
    assert (first.latency_ms, first.pacing_wait_ms) == (1000.0, 0.0)

    # 3 s pacing, 1 s 503, 1 s backoff, 2 s pacing, 1 s success: 8 s wall clock.
    second = call_judge(judge, make_request(), **kwargs)
    assert second.attempts == 2
    assert (second.latency_ms, second.pacing_wait_ms) == (3000.0, 5000.0)


@pytest.mark.parametrize(("reported", "stored"), [("length", "length"), (None, None), (7, None)])
def test_finish_reason_is_stored_in_the_call_record(reported, stored):
    body = ok_body()
    body["choices"][0]["finish_reason"] = reported
    call = call_judge(judge_with(respond(200, body)), make_request())
    assert call.finish_reason == stored
