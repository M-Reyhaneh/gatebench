# Track B demo data (SYNTHETIC)

Fictional shop, customers and orders. Written by Claude. The user read one
scenario per final family (20 of 100, as a Persian summary) and found no errors; the others are unread drafts.
Rules and use: `docs/PROTOCOL_v0.7.md`. Schema: `src/gatebench/support_contracts.py`.

| File | Content |
|---|---|
| `cases.jsonl` | 100 scenarios of the final run, 20 families of 5 |
| `dev_cases.jsonl` | 20 other scenarios, only for correcting the prompt and the checks |
| `judge_smoke.jsonl` | 5 hand-written reply pairs with a known better reply (or a tie) |
