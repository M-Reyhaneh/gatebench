# ADR-002: Persistence with stdlib sqlite3

- Status: accepted (2026-12-03)

## Context
GateBench must persist runs, verdicts, decisions, reviews and append-only audit events locally. The application is a single-user local portfolio app with no server database.

## Decision
- Use SQLite through Python's standard-library `sqlite3` behind a small repository module (`store.py`).
- Use explicit transactions, `UNIQUE` constraints for idempotency keys, and version columns for optimistic concurrency checks.
- Audit events are insert-only at the application level.
- Add SQLAlchemy only if a concrete requirement appears, such as migrations becoming unmanageable.

## Consequences
- No extra dependency. SQL stays visible and reviewable.
- Schema migrations are hand-written and versioned.
- Audit storage is append-only by convention and application permissions, not tamper-proof. It must not be described as tamper-proof.
