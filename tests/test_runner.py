"""Runner tests: end-to-end offline runs, resume, caps, sealing, cache integration."""

import pytest

from gatebench.cache import JudgeCache
from gatebench.evaluation import SealedSplitError, build_records
from gatebench.judges.base import ModelInfo
from gatebench.judges.fake import FakeJudge, FakeStep, verdict_text
from gatebench.judges.prompts import load_template
from gatebench.run_report import FAKE_BANNER, render_markdown, summarize_run
from gatebench.runner import (
    RunConfigError,
    RunSpec,
    RunStore,
    execute_run,
    items_for_subset,
)
from gatebench.split import item_id

TEMPLATE = load_template()


def no_sleep(_):
    return None


@pytest.fixture
def dev(synthetic):
    votes, manifest = synthetic
    items = items_for_subset(votes, manifest, "dev_eval")
    records = build_records(votes, manifest, scope="dev_eval")
    return items, records


@pytest.fixture
def store(tmp_path):
    with RunStore(tmp_path / "runs.sqlite") as s:
        yield s


def run(spec, items, judge, store, cache=None, **kw):
    return execute_run(spec, items, judge, TEMPLATE, store, cache, sleep=no_sleep, **kw)


def summary(result, records, spec):
    return summarize_run(result.calls, records, run_meta={**spec.to_dict()}, n_resamples=50)


# ----------------------------------------------------------------- end to end


def test_oracle_fake_end_to_end(dev, store):
    items, records = dev
    judge = FakeJudge.from_canonical({item_id(r.key): r.label for r in records})
    spec = RunSpec(run_id="r1", subset="dev_eval", call_cap=500)
    result = run(spec, items, judge, store)
    assert result.status == "completed" and len(result.calls) == 128
    s = summary(result, records, spec)
    assert s["banner"] == FAKE_BANNER
    assert s["agreement"]["J1_single_order1"]["agreement"]["value"] == 1.0
    assert s["agreement"]["J2_swap_abstain"]["coverage"]["value"] == 1.0
    assert s["position_bias"]["swap_consistency"]["value"] == 1.0
    assert s["operations"]["prompt_tokens"] == "unavailable"  # fake reports no tokens
    assert "FAKE" in render_markdown({**s, "run": {**s["run"], **_meta()}})


def _meta():
    return {
        "status": "completed",
        "provider": "fake",
        "model_id": "x",
        "kind": "fake",
        "model_sha256": None,
        "prompt_version": "v",
        "prompt_sha256": "0" * 64,
        "schema_version": "s",
    }


def test_position_biased_fake_is_detected(dev, store):
    items, records = dev
    spec = RunSpec(run_id="r-bias", subset="dev_eval", call_cap=500)
    s = summary(run(spec, items, FakeJudge.always("A"), store), records, spec)
    assert s["position_bias"]["swap_consistency"]["value"] == 0.0
    assert s["position_bias"]["first_slot_preference"]["value"] == 1.0
    assert s["agreement"]["J2_swap_abstain"]["coverage"]["value"] == 0.0  # all abstain
    assert s["agreement"]["J2_swap_tie_sensitivity"]["coverage"]["value"] == 1.0


# ----------------------------------------------------------------- resume


def test_interrupted_run_resumes_without_duplicates(dev, store):
    items, _ = dev
    spec = RunSpec(run_id="r-int", subset="dev_eval", call_cap=500)
    served = []

    def crashing(req, attempt):
        if len(served) == 9:
            raise KeyboardInterrupt  # simulated Ctrl+C / crash mid-run
        served.append((req.item_id, req.order))
        return FakeStep(text=verdict_text("A"))

    with pytest.raises(KeyboardInterrupt):
        run(spec, items, FakeJudge(crashing), store)
    assert len(store.calls("r-int")) == 9

    second = FakeJudge.always("A")  # same model id -> same fingerprint
    result = run(spec, items, second, store)
    assert result.resumed and result.status == "completed"
    assert len(second.calls) == 128 - 9
    units = [(c["item_id"], c["order"], c["repeat"]) for c in result.calls]
    assert len(units) == len(set(units)) == 128
    assert not {(r.item_id, r.order) for r in second.calls} & set(served)


def test_execution_errors_are_retried_on_resume(dev, store):
    items, _ = dev
    bad = items[0].item_id
    spec = RunSpec(run_id="r-err", subset="dev_eval", call_cap=500)

    def flaky(req, attempt):
        if req.item_id == bad:
            return FakeStep(error="server_error", retryable=False)
        return FakeStep(text=verdict_text("B"))

    first = run(spec, items, FakeJudge(flaky), store)
    assert first.status == "incomplete"
    retry_judge = FakeJudge.always("B")
    second = run(spec, items, retry_judge, store)
    assert second.status == "completed"
    assert {r.item_id for r in retry_judge.calls} == {bad} and len(retry_judge.calls) == 2


def test_resume_with_different_config_is_refused(dev, store):
    items, _ = dev
    run(
        RunSpec(run_id="r-cfg", subset="dev_eval", call_cap=500, orders=(1,)),
        items,
        FakeJudge.always("A"),
        store,
    )
    with pytest.raises(RunConfigError, match="different configuration"):
        run(
            RunSpec(run_id="r-cfg", subset="dev_eval", call_cap=500),
            items,
            FakeJudge.always("A"),
            store,
        )


# ----------------------------------------------------------------- caps


def test_run_cap_stops_cleanly_and_can_be_raised(dev, store):
    items, _ = dev
    result = run(
        RunSpec(run_id="r-cap", subset="dev_eval", call_cap=10), items, FakeJudge.always("A"), store
    )
    assert result.status == "capped" and len(result.calls) == 10
    assert store.attempts_used("r-cap") == 10
    more = run(
        RunSpec(run_id="r-cap", subset="dev_eval", call_cap=500),
        items,
        FakeJudge.always("A"),
        store,
    )
    assert more.status == "completed" and len(more.calls) == 128


def test_retries_never_exceed_the_cap(dev, store):
    items, _ = dev
    judge = FakeJudge(lambda req, attempt: FakeStep(error="timeout"))  # retryable forever
    result = run(RunSpec(run_id="r-retry", subset="dev_eval", call_cap=5), items, judge, store)
    assert result.status == "capped"
    assert store.attempts_used("r-retry") == 5 == len(judge.calls)


class LiveLikeFake(FakeJudge):
    """Fake that reports kind=live, to exercise the global live budget offline."""

    def model_info(self) -> ModelInfo:
        return ModelInfo(provider="fake-live", model_id="ll", kind="live")


def test_global_live_cap_spans_runs(dev, store):
    items, _ = dev
    judge = LiveLikeFake(lambda req, attempt: FakeStep(text=verdict_text("A")))
    first = run(
        RunSpec(run_id="g1", subset="dev_eval", call_cap=500), items, judge, store, global_cap=6
    )
    assert first.status == "capped" and store.live_attempts() == 6
    second = run(
        RunSpec(run_id="g2", subset="dev_eval", call_cap=500), items, judge, store, global_cap=6
    )
    assert second.status == "capped" and second.calls == []


def test_fake_calls_do_not_consume_live_budget(dev, store):
    items, _ = dev
    run(RunSpec(run_id="f1", subset="dev_eval", call_cap=500), items, FakeJudge.always("A"), store)
    assert store.live_attempts() == 0


# ----------------------------------------------------------------- sealing + spec guards


def test_test_subsets_are_sealed(synthetic):
    votes, manifest = synthetic
    for subset in ("test_primary", "test_extension"):
        with pytest.raises(SealedSplitError):
            items_for_subset(votes, manifest, subset)


def test_unknown_subset_rejected(synthetic):
    votes, manifest = synthetic
    with pytest.raises(RunConfigError):
        items_for_subset(votes, manifest, "nope")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"repeats": 3},  # repeats without bypass
        {"orders": (3,)},
        {"orders": ()},
        {"call_cap": 0},
    ],
)
def test_invalid_specs_rejected(kwargs):
    with pytest.raises(RunConfigError):
        RunSpec(run_id="x", subset="dev_eval", **{"call_cap": 10, **kwargs})


# ----------------------------------------------------------------- repeatability + cache


def test_repeat_run_reports_repeatability(dev, store):
    items, records = dev
    spec = RunSpec(
        run_id="r-rep", subset="dev_eval", call_cap=1000, orders=(1,), repeats=3, bypass_cache=True
    )
    result = run(spec, items, FakeJudge.seeded_random(), store)
    assert len(result.calls) == 64 * 3
    rep = summary(result, records, spec)["repeatability"]
    assert rep["items"] == 64 and 0 <= rep["stable_items"] < 64  # random fake is unstable


def test_second_run_is_served_from_cache(dev, store, tmp_path):
    items, records = dev
    with JudgeCache(tmp_path / "c.sqlite") as cache:
        run(
            RunSpec(run_id="c1", subset="dev_eval", call_cap=500),
            items,
            FakeJudge.always("B"),
            store,
            cache,
        )
        judge = FakeJudge.always("B")
        spec = RunSpec(run_id="c2", subset="dev_eval", call_cap=500)
        result = run(spec, items, judge, store, cache)
    assert judge.calls == [] and store.attempts_used("c2") == 0
    ops = summary(result, records, spec)["operations"]
    assert ops["cache_hits"] == 128 and ops["provider_attempts"] == 0
