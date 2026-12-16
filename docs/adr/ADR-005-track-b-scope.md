# ADR-005: Track B scope for v0.1

- Status: accepted (2026-12-16, user decision in plan stage G1)

## Context
Track B has schemas only (`support_contracts.py`, `docs/OPERATIONAL_CONTRACT.md`). The checks,
`decide()` and the generation prompts do not exist yet.

## Decision
- Track B is approved for v0.1: minimal deterministic checks plus `decide()`.
- Size limit: about 400 lines of code in total, delivered in small diffs.
- Implementation happens in stage G8, not earlier.

## Cut order if the schedule slips
Apply in this order, one step at a time:
1. Drop the repeatability run.
2. Reduce test items per question from 4 to 2.
3. Reduce Track B cases from 25 to 20.

## Consequences
- Anything beyond minimal checks (perturbation suite, ensembles, plugins) stays frozen in
  `docs/BACKLOG.md`.
