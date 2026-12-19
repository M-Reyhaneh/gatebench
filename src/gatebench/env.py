"""Minimal `.env` loader and provider settings (no third-party dependency).

Values already set in the process environment win over the file, so a key exported in the
shell is never silently replaced. Secret values are never printed or logged.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ENV_PATH = Path(".env")


def parse_env(text: str) -> dict[str, str]:
    """Parse KEY=VALUE lines. Blank lines and '#' comments are skipped; quotes are stripped."""
    values: dict[str, str] = {}
    for n, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key:
            raise ValueError(f".env line {n}: expected KEY=VALUE")  # line number only, no value
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values


def load_env(path: Path | str = DEFAULT_ENV_PATH) -> None:
    """Copy missing variables from the file into os.environ. A missing file is not an error."""
    path = Path(path)
    if not path.exists():
        return
    for key, value in parse_env(path.read_text(encoding="utf-8")).items():
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class ProviderSettings:
    base_url: str
    model: str
    api_key: str = field(repr=False)  # never shown in repr, logs or tracebacks
    send_seed: bool = True


def provider_settings() -> ProviderSettings:
    """Read LLM_BASE_URL, LLM_MODEL, LLM_API_KEY and optional LLM_SEND_SEED (default true)."""
    names = ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise RuntimeError(f"missing environment variables: {', '.join(missing)} (.env.example)")
    return ProviderSettings(
        base_url=os.environ["LLM_BASE_URL"].rstrip("/"),
        model=os.environ["LLM_MODEL"],
        api_key=os.environ["LLM_API_KEY"],
        send_seed=os.environ.get("LLM_SEND_SEED", "true").strip().lower() != "false",
    )
