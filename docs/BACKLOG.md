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
- (G5) Store the rest of `provider_meta` (served model, upstream provider) in the call record;
  `finish_reason` was added in G5. Cache hits do not keep `finish_reason`.
- (G5) The price table needs a verified Groq row before the first gpt-oss call (G6).
- (G6) Give the judge a reference answer or a calculator for math questions (it accepted a wrong
  answer on dev).
- (G7) Measure repeatability (v0.3 metric 10: 20 dev items x 3 repeats, 60 calls); dropped from v0.1.
- (G8) Run the baseline twice (100 calls) and gate it against itself, to measure false alarms.
- (G8) Block refunds above $200 and early goodwill codes in application code, not only in the prompt.
- (G8) Repeat replies per scenario, so that a new critical failure can be told from noise; only then discuss a rule
  that compares critical failures with the baseline. Any such rule needs new scenarios.
- (G8) Add the critical-failure rule to the G9 simulation.
- (Validation) Several replies per risky scenario, reported as a rate.
- (Validation) Check every number a reply states (days, amounts, percentages) against the policy in every scenario.
- (Validation) Accept `final_sale` with an underscore in the fact check; show the shipping method on the review sheet.
- (G9) Simulate judge errors that are shared inside a family, and other family sizes.
- (G9) Compare the percentile bootstrap with an interval suited to few families.
