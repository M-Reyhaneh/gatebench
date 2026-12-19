"""`.env` parsing and provider settings (offline, no real secrets)."""

import os

import pytest

from gatebench.env import load_env, parse_env, provider_settings

VARS = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")


@pytest.fixture
def clean_env(monkeypatch):
    for name in VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_parse_skips_comments_and_strips_quotes():
    text = "# comment\n\nA=1\nB = 'two'\nC=\"x=y\"\nD=\n"
    assert parse_env(text) == {"A": "1", "B": "two", "C": "x=y", "D": ""}


def test_parse_error_does_not_echo_the_line():
    with pytest.raises(ValueError) as exc:
        parse_env("sk-secret-without-equals")
    assert "sk-secret" not in str(exc.value)


def test_load_env_does_not_override_existing(tmp_path, clean_env):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=from-file\nLLM_BASE_URL=http://file/\n", encoding="utf-8")
    clean_env.setenv("LLM_MODEL", "from-shell")
    load_env(env_file)
    assert os.environ["LLM_MODEL"] == "from-shell"
    assert os.environ["LLM_BASE_URL"] == "http://file/"


def test_load_env_missing_file_is_ignored(tmp_path):
    load_env(tmp_path / "nope.env")


def test_provider_settings_hides_key_and_strips_slash(clean_env):
    clean_env.setenv("LLM_BASE_URL", "https://example.test/v1/")
    clean_env.setenv("LLM_MODEL", "some/model:free")
    clean_env.setenv("LLM_API_KEY", "test-key-123")
    s = provider_settings()
    assert s.base_url == "https://example.test/v1"
    assert "test-key-123" not in repr(s)


@pytest.mark.parametrize(("value", "expected"), [(None, True), ("false", False), ("TRUE", True)])
def test_send_seed_flag(clean_env, value, expected):
    for name in VARS:
        clean_env.setenv(name, "x")
    clean_env.delenv("LLM_SEND_SEED", raising=False)
    if value is not None:
        clean_env.setenv("LLM_SEND_SEED", value)
    assert provider_settings().send_seed is expected


def test_provider_settings_reports_missing_names(clean_env):
    clean_env.setenv("LLM_MODEL", "m")
    with pytest.raises(RuntimeError, match="LLM_BASE_URL, LLM_API_KEY"):
        provider_settings()
