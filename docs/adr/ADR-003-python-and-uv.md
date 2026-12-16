# ADR-003: Python 3.12 with uv

- Status: accepted (2026-12-03)

## Context
The system Python is 3.14, but wheel support for the planned stack (pandas, pyarrow, later streamlit) is broadest on 3.12, and `python:3.12-slim` is a standard container base. A uv-managed CPython 3.12.16 was already installed, so no download was needed.

## Decision
- Pin `.python-version` to 3.12 and set `requires-python >=3.12`.
- Manage dependencies with uv: `pyproject.toml` plus a committed `uv.lock`, and a project-local `.venv`. The uv cache already lives on D: (`UV_CACHE_DIR`).
- Commands: `uv sync`, `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`

## Consequences
- Reproducible, cross-platform installs. CI can use the same commands.
- Contributors need uv. A plain-pip fallback can be documented later if required.
