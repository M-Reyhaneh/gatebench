# ADR-004: Remote OpenAI-compatible provider and judge selection

- Status: accepted (2026-12-16, user decision in plan stage G1)
- Supersedes: the judge-model part of ADR-001 (local Qwen3-4B is frozen; see `docs/BACKLOG.md`)

## Context
- The budget changed from $0 to a hard cap of $15 for the whole project.
- Local CPU inference (ADR-001) is slow on this machine and needs ≥8 GB free on D:.
- Free hosted models can be removed without notice, so they cannot back a frozen test run.

## Decision
- One OpenAI-compatible adapter with a configurable `base_url` and `model`.
  - Primary provider: OpenRouter.
  - Free fallbacks through the same adapter: Groq and GitHub Models.
- Free models for the smoke test and dev iteration. Paid models with pinned exact model IDs for
  the frozen test run.
- Record provider, exact model ID, date and generation parameters in the protocol for every run.
- Judges:
  - cheap: an open-weight model from a family that is not among the judged models
    (for example Qwen, DeepSeek or gpt-oss);
  - strong: one Claude or GPT model.
  - Exact IDs are chosen and verified against the provider's official model list in a later
    stage (G5), not here.
- Hard spending cap of $15, enforced in code before each call (stage G3).
- Failed `:free` attempts count toward the provider's daily request limit.

## Consequences
- The adapter is no longer loopback-only. Network access, secrets (`.env`) and HTTP timeouts
  become part of the design (stage G2).
- Provider limits and prices are verified in official docs when they are used; none are recorded
  here.
- Local `llama-server` (ADR-001 runtime) stays possible through the same adapter but is not planned.

## Amendment (2026-12-19, user decision in plan stage G2)
- Google Gemini API (OpenAI-compatible endpoint, Free Tier) is added as a free provider through the
  same adapter. It was used for the single G2 real call because the user has a Gemini key.
- Observed: this endpoint rejects the `seed` parameter (HTTP 400), so the adapter can omit it
  (`LLM_SEND_SEED=false`). Free Tier content may be used by Google to improve its products
  (official pricing page), which is acceptable here because MT-Bench is public data.
- OpenRouter remains the primary provider for later stages unless the user decides otherwise.
