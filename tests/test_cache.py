"""Cache correctness and invalidation tests (offline, FakeJudge only)."""

import sqlite3
from dataclasses import replace

import pytest

from gatebench.cache import JudgeCache, cache_key, call_with_cache
from gatebench.contracts import OutcomeStatus
from gatebench.data.mtbench import Message
from gatebench.judges.base import GenerationSettings, JudgeRequest, ModelInfo
from gatebench.judges.fake import FakeJudge, FakeStep, verdict_text
from gatebench.judges.prompts import MAX_RENDERED_CHARS, load_template, render_item
from gatebench.judges.verdict import verdict_json_schema

TEMPLATE = load_template()
INFO = ModelInfo(provider="fake", model_id="m", kind="fake", model_sha256="a" * 64, runtime="r1")


def conv(model):
    return (
        Message(role="user", content="Q1"),
        Message(role="assistant", content=f"{model} a1"),
        Message(role="user", content="Q2"),
        Message(role="assistant", content=f"{model} a2"),
    )


def request(order=1, **overrides) -> JudgeRequest:
    r = render_item(TEMPLATE, conv("alpha"), conv("beta"), turn=1, order=order)
    req = JudgeRequest(
        item_id="q81|alpha|beta|t1",
        order=order,
        messages=r.messages,
        answer_a=r.answer_a,
        answer_b=r.answer_b,
        settings=GenerationSettings(),
        prompt_version=TEMPLATE.version,
        prompt_sha256=TEMPLATE.sha256,
        json_schema=verdict_json_schema(),
    )
    return replace(req, **overrides)


class Clock:
    """Deterministic clock: each reading advances 0.5 s."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        self.t += 0.5
        return self.t


def no_sleep(_):
    return None


@pytest.fixture
def cache(tmp_path):
    with JudgeCache(tmp_path / "c.sqlite") as c:
        yield c


# ----------------------------------------------------------------- key invalidation

BASE_KEY = cache_key(INFO, request())


@pytest.mark.parametrize(
    ("info", "req"),
    [
        (replace(INFO, provider="other"), request()),
        (replace(INFO, model_id="m2"), request()),
        (replace(INFO, model_sha256="b" * 64), request()),
        (replace(INFO, runtime="r2"), request()),
        (INFO, request(prompt_version="v2")),
        (INFO, request(prompt_sha256="0" * 64)),
        (INFO, request(schema_version="other-schema")),
        (INFO, request(json_schema={"type": "object"})),
        (INFO, request(settings=GenerationSettings(temperature=0.7))),
        (INFO, request(settings=GenerationSettings(seed=1))),
        (INFO, request(settings=GenerationSettings(max_tokens=200))),
        (INFO, request(settings=GenerationSettings(top_p=0.9))),
        (INFO, request(order=2)),  # swapped answers -> different rendered messages
    ],
    ids=[
        "provider",
        "model_id",
        "model_sha256",
        "runtime",
        "prompt_version",
        "prompt_sha256",
        "schema_version",
        "json_schema",
        "temperature",
        "seed",
        "max_tokens",
        "top_p",
        "answer_order",
    ],
)
def test_every_key_component_invalidates(info, req):
    assert cache_key(info, req) != BASE_KEY


def test_key_is_content_addressed():
    # Item id and repeat index do not change the model input, so they do not change the key.
    assert cache_key(INFO, request(item_id="other", repeat=3)) == BASE_KEY


# ----------------------------------------------------------------- hit / miss


def test_miss_then_hit_serves_without_calling_judge(cache):
    judge = FakeJudge.always("B")
    first = call_with_cache(judge, request(), cache, clock=Clock(), sleep=no_sleep)
    second = call_with_cache(judge, request(), cache, clock=Clock(), sleep=no_sleep)
    assert len(judge.calls) == 1
    assert (first.cache_hit, second.cache_hit) == (False, True)
    assert second.outcome == first.outcome
    assert second.attempts == 0
    assert second.cached_live_latency_ms == first.latency_ms
    assert second.kind == "fake"  # provenance of the cached response is preserved
    assert (cache.stats.misses, cache.stats.hits, cache.stats.writes) == (1, 1, 1)


def test_invalid_output_is_cached_and_reparsed(cache):
    judge = FakeJudge(lambda req, attempt: FakeStep(text="not json"))
    call_with_cache(judge, request(), cache, sleep=no_sleep)
    hit = call_with_cache(judge, request(), cache, sleep=no_sleep)
    assert hit.cache_hit and hit.outcome.status is OutcomeStatus.INVALID_OUTPUT
    assert hit.invalid_reason == "json_decode"
    assert len(judge.calls) == 1


def test_execution_errors_are_not_cached(cache):
    judge = FakeJudge(lambda req, attempt: FakeStep(error="timeout", retryable=False))
    for _ in range(2):
        call = call_with_cache(judge, request(), cache, sleep=no_sleep)
        assert call.outcome.status is OutcomeStatus.EXECUTION_ERROR
    assert len(judge.calls) == 2 and len(cache) == 0


def test_oversized_abstention_is_not_cached(cache):
    big = request(messages=({"role": "user", "content": "x" * (MAX_RENDERED_CHARS + 1)},))
    call = call_with_cache(FakeJudge.always("A"), big, cache, sleep=no_sleep)
    assert call.outcome.status is OutcomeStatus.ABSTAIN
    assert len(cache) == 0


def test_orders_do_not_share_entries(cache):
    judge = FakeJudge.always("A")
    call_with_cache(judge, request(order=1), cache, sleep=no_sleep)
    call_with_cache(judge, request(order=2), cache, sleep=no_sleep)
    assert len(judge.calls) == 2 and len(cache) == 2


# ----------------------------------------------------------------- bypass


def test_bypass_neither_reads_nor_writes(cache):
    judge = FakeJudge.always("A")
    call_with_cache(judge, request(), cache, sleep=no_sleep)  # populate
    assert len(cache) == 1
    by = call_with_cache(judge, request(), cache, bypass=True, sleep=no_sleep)
    assert not by.cache_hit and len(judge.calls) == 2
    assert len(cache) == 1 and cache.stats.bypassed == 1

    other = request(settings=GenerationSettings(seed=99))
    call_with_cache(judge, other, cache, bypass=True, sleep=no_sleep)
    assert len(cache) == 1  # bypass did not write


# ----------------------------------------------------------------- integrity + persistence


def test_corrupted_row_is_a_miss_and_gets_replaced(tmp_path):
    path = tmp_path / "c.sqlite"
    judge = FakeJudge(lambda req, attempt: FakeStep(text=verdict_text("A")))
    with JudgeCache(path) as c:
        call_with_cache(judge, request(), c, sleep=no_sleep)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE judge_cache SET raw_text = ?", (verdict_text("B"),))
    with JudgeCache(path) as c:
        call = call_with_cache(judge, request(), c, sleep=no_sleep)
        assert not call.cache_hit and c.stats.corrupt == 1
        assert call.outcome.preference.value == "A"  # tampered "B" was never served
        assert len(judge.calls) == 2
        again = call_with_cache(judge, request(), c, sleep=no_sleep)
        assert again.cache_hit  # the replaced row is valid again


def test_cache_persists_across_reopen(tmp_path):
    path = tmp_path / "c.sqlite"
    judge = FakeJudge.always("TIE")
    with JudgeCache(path) as c:
        call_with_cache(judge, request(), c, sleep=no_sleep)
    with JudgeCache(path) as c:
        assert call_with_cache(judge, request(), c, sleep=no_sleep).cache_hit
    assert len(judge.calls) == 1


def test_no_cache_means_plain_call():
    judge = FakeJudge.always("A")
    call = call_with_cache(judge, request(), None, sleep=no_sleep)
    assert call.outcome.status is OutcomeStatus.OK and not call.cache_hit
