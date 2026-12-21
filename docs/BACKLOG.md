# Backlog (parking lot)

Ideas and frozen features. Nothing here is built in v0.1. New ideas are added here instead of
expanding the current stage.

## Frozen for v0.1 (decided 2026-12-16)
- FastAPI service
- Dashboard
- Authentication
- Plugin system
- General-purpose abstractions
- Local Qwen3-4B judge (ADR-001 model choice; see ADR-004)
- Alt-test
- Prediction-powered inference (PPI)
- Two-way clustering
- Perturbation suite
- Judge ensembles
- Judge drift monitoring

## Ideas
- (G3) Tighter input bound with the provider's token-counting endpoint, if the byte bound ever
  blocks real work.
- (G3) Verify against official docs or a live test whether `max_tokens` bounds Gemini thinking
  tokens; consider sending a thinking budget explicitly.
- (G3) Add price rows for OpenRouter models (verified, dated) before switching back to it.
- (G3) Count budget-refused retries in the runner's `attempts_used`.
- (G4) Exclude the pacing wait from `latency_ms` (today it is inside the timed provider call).
- (G4) Store `finish_reason` (and the rest of `provider_meta`) in the call record, to tell
  truncation from other JSON errors.
- (G4) Decide in G5 how to handle invalid output (17% in the G4 smoke run): limits, max_tokens,
  or a bounded re-ask; any choice must be frozen before test.
