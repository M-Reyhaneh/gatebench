"""`gatebench judge run --live` wiring. MOCK ONLY: httpx.MockTransport, no network calls."""

import json

import httpx
import pytest

from gatebench import cli
from gatebench.budget import CostLedger
from gatebench.judges.fake import verdict_text
from gatebench.judges.openai_compat import OpenAICompatibleJudge
from gatebench.run_report import LIVE_BANNER

PRICED = ("generativelanguage.googleapis.com", "gemini-3.5-flash-lite")  # in pricing.py


@pytest.fixture
def cli_env(synthetic, tmp_path, monkeypatch):
    votes, manifest = synthetic
    raw, split_path = tmp_path / "human.parquet", tmp_path / "split.json"
    raw.write_bytes(b"")
    split_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(cli, "_read_manifest", lambda: {"sha256": "0" * 64})
    monkeypatch.setattr(cli, "RAW_PATH", raw)
    monkeypatch.setattr(cli, "SPLIT_PATH", split_path)
    monkeypatch.setattr(cli.mtbench, "load_raw", lambda path, expected_sha256: None)
    monkeypatch.setattr(cli.mtbench, "normalize_frame", lambda df: votes)
    monkeypatch.setattr(cli, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(cli, "RUN_DB_PATH", tmp_path / "runs" / "runs.sqlite")
    monkeypatch.setattr(cli, "COST_LEDGER_PATH", tmp_path / "runs" / "cost_ledger.sqlite")
    monkeypatch.setattr(cli, "LIVE_CACHE_PATH", tmp_path / "cache" / "judge_cache.sqlite")
    monkeypatch.setattr(cli, "FAKE_CACHE_PATH", tmp_path / "cache" / "fake.sqlite")
    return tmp_path


def mock_live(monkeypatch, bodies: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        content = verdict_text("A")
        usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
        msg = {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        return httpx.Response(200, json={"id": "x", "choices": [msg], "usage": usage})

    def factory(min_interval_s: float = 0.0):
        return OpenAICompatibleJudge(
            base_url="https://mock.test/v1",
            model=PRICED[1],
            api_key="test-key-not-real",
            provider=PRICED[0],
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(cli, "_live_judge", factory)


def test_live_run_is_budgeted_labeled_and_sends_schema(cli_env, monkeypatch, capsys):
    bodies: list[dict] = []
    mock_live(monkeypatch, bodies)
    argv = ["judge", "run", "--live", "--subset", "smoke", "--limit", "2", "--run-id", "r1"]
    assert cli.main(argv) == 0

    assert len(bodies) == 4  # 2 items x 2 orders
    assert all(b["response_format"]["type"] == "json_schema" for b in bodies)
    out = capsys.readouterr().out
    assert LIVE_BANNER in out and "FAKE" not in out
    run_dir = cli_env / "runs" / "r1"
    calls = [json.loads(line) for line in (run_dir / "calls.jsonl").read_text().splitlines()]
    assert len({c["item_id"] for c in calls}) == 2
    assert {c["kind"] for c in calls} == {"live"}
    summary = json.loads((run_dir / "summary.json").read_text())
    assert summary["banner"] == LIVE_BANNER and summary["n_items"] == 2
    assert summary["operations"]["external_spend_usd"] > 0
    with CostLedger(cli_env / "runs" / "cost_ledger.sqlite") as ledger:
        s = ledger.summary()
    assert (s.settled_calls, s.open_calls, s.worst_case_calls) == (4, 0, 0)


def test_live_and_fake_mode_are_exclusive(cli_env, monkeypatch):
    mock_live(monkeypatch, bodies := [])
    argv = ["judge", "run", "--live", "--fake-mode", "always-a", "--subset", "smoke"]
    assert cli.main(argv) == 2
    assert bodies == []


def test_live_refuses_sealed_test_subset_before_any_call(cli_env, monkeypatch):
    mock_live(monkeypatch, bodies := [])
    assert cli.main(["judge", "run", "--live", "--subset", "test_primary"]) == 3
    assert bodies == []
    assert not (cli_env / "runs" / "cost_ledger.sqlite").exists()


def test_fake_run_still_default_and_labeled_fake(cli_env, monkeypatch, capsys):
    mock_live(monkeypatch, bodies := [])
    assert cli.main(["judge", "run", "--subset", "smoke", "--limit", "1", "--run-id", "f1"]) == 0
    assert bodies == []
    assert "FAKE" in capsys.readouterr().out
