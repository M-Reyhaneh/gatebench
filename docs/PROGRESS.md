# GateBench — Progress

Single source of truth for resuming work across sessions. Update after every reviewed task.
Status values: `planned`, `in-progress`, `review` (done, awaiting user review), `done-verified`, `blocked`.

## Current position
- Track A (judge validation) is finished: the test ran once in stage G7, diagnostics followed in G7.1.
- G7.2 (improvement study on dev) is finished: no detectable difference, see `docs/RESULTS_G7.2.md`.
- G8, the release gate on real outputs, has run once: `docs/RESULTS_G8.md`. Next: G10, packaging and v0.1.
- The P3 tables below are the first plan (2026-12-03). The stages G2 to G9 replaced it.

## P3-0 tasks
| ID | Task | Owner | Status | Evidence |
|---|---|---|---|---|
| 0.1 | Scaffold, docs, uv environment, contract enums | Claude | done-verified | 15 tests passed; ruff clean; user said "continue" (2026-12-03) |
| 0.2 | MT-Bench ingestion at pinned revision, sha256, profile report | Claude | done-verified | 41 tests passed; sha256 matches HF LFS oid; user said "continue" |
| 0.3 | `docs/PROTOCOL.md`: aggregation, ties, split, metrics, bootstrap, call budget | User decides / Claude drafts | done-verified | Protocol v0.2, all sections approved by the user ("continue"); category manifest (FastChat b494d0c6) |
| 0.4 | Group split by `question_id` + leakage tests + frozen split manifest | Claude | done-verified | 58 tests passed; `mtbench_split.json` sha256 b4c8d237…; user said "continue" |
| 0.5 | Metrics (agreement, kappa, macro-F1, confusion, cluster bootstrap) + hand-computed tests | Pair | done-verified | 105 tests passed; scikit-learn oracle agrees; user said "continue" |
| 0.6 | Deterministic baselines evaluated on dev only | Claude | done-verified | 121 tests passed; `reports/baselines_dev.md`; user said "continue" (paired comparison added as PROTOCOL v0.3) |
| 0.7 | `docs/OPERATIONAL_CONTRACT.md` + fictional support policy v0 | User decides / Claude drafts | done-verified | 142 tests passed; `data/track_b/policy_v0.md`; `support_contracts.py`; 3 synthetic example cases (draft) |

## P3-1 tasks
| ID | Task | Owner | Status | Evidence |
|---|---|---|---|---|
| 1.1 | Verdict schema (`verdict-v1`) + safe parser + evidence-quote check | Claude | done-verified | 172 tests passed; user said "continue" |
| 1.2 | Judge interface, FakeJudge, versioned prompts | Claude | done-verified | 198 tests passed; prompt `mtbench-pairwise-v1`; rendered prompts max 15,849 chars (none over the 32k cap) |
| 1.3 | SQLite response cache with bypass | Claude | done-verified | 221 tests passed; 13 key-invalidation cases; checksum corruption → miss + replace |
| 1.4 | Resumable runner with call cap; FAKE-labelled offline run | Claude | review | 238 tests passed; `gatebench judge run --subset smoke --fake-mode always-a` → FAKE banner, swap consistency 0/5; test subset refused (exit 3) |
| 1.5 | OpenAI-compatible adapter (loopback-only, bounded retries) | Claude | planned | |
| 1.6 | Live dev smoke (10 calls) | User + Claude | blocked: needs download approval and a server started by the user | |

## Plan stage G2 — real adapter (2026-12-19, status `review`; the Tutor marks stages done)
- `judges/openai_compat.py`: OpenAI-compatible Chat Completions adapter implementing the
  `Judge` protocol. HTTP timeouts (connect 10 s, read 60 s); errors classified as retryable
  (timeout, connection, 408, 429 with Retry-After, 5xx, error inside a 200 body) or not
  (other 4xx). The verdict schema is not sent yet (G4).
- `call_judge` backoff now uses full jitter; the last provider error message (never the key) is
  kept in the outcome detail.
- `env.py`: minimal `.env` loader (no new dependency); `.env.example`. `.env` is git-ignored.
- Tests: MockTransport only, no network. 274 passed.
- **REAL call** (`scripts/g2_live_call.py`, one dev item from `smoke`, order 1, max_retries=0):
  - Provider: Google Gemini API, OpenAI-compatible endpoint, Free Tier (user's choice on
    2026-12-19 instead of OpenRouter; see ADR-004 note). Model `gemini-3.5-flash-lite`
    (listed "Free of charge" on the official pricing page, checked 2026-12-19).
  - Attempt 1 (OpenRouter): HTTP 401, the key in `.env` was a Gemini key.
  - Attempt 2 (Gemini): HTTP 400, `Unknown name "seed"`. Fix: `LLM_SEND_SEED=false`.
  - Attempt 3 (Gemini): a real verdict was returned. 557 input / 278 output tokens, 2.08 s,
    finish_reason `stop`, cost $0 (free tier).
  - Outcome `INVALID_OUTPUT` (`json_decode`): the JSON was wrapped in a Markdown code fence, and
    one criterion was misspelled (`helpfulnes`). Left unfixed on purpose: structured output and
    observed parse failures are stage G4.
  - Full record: `reports/live/g2_live_call_20261219T072337Z.json` (local, git-ignored).

## Plan stage G3 — cost tracking and budget cap (2026-12-19, status `review`; the Tutor marks stages done)
- User decisions (2026-12-19): A input tokens bounded by UTF-8 bytes + fixed overhead (no
  tokenizer); B Gemini recorded at the Paid Tier price as an upper bound although the Free Tier
  bills $0; C no reported usage → charge the full worst case; D the G2 live script goes through
  the budget too.
- `pricing.py`: verified price table keyed by (provider host, model). Only row:
  `gemini-3.5-flash-lite` Paid Tier $0.30 input / $2.50 output (incl. thinking) per 1M tokens,
  read on https://aistudio.google.com/docs/pricing on 2026-12-19 (the page has no update date).
  Unlisted model → `UnknownPriceError`, live call refused. Money is integer nano-USD.
- `budget.py`: persistent `runs/cost_ledger.sqlite` (git-ignored). `BudgetedJudge` reserves the
  worst case (input bound × input price + max_tokens × output price) under `BEGIN IMMEDIATE`
  before every attempt, retries included; over the $15 cap → `BudgetExceeded`, nothing sent.
  After the attempt the row is settled from usage (`total_tokens − prompt_tokens` when larger,
  to cover thinking tokens); unsettled reservations keep counting (crash-safe, conservative).
  Attempt ids are unique, so reserving or settling twice changes nothing.
- Runner: `BudgetExceeded` stops the run with status `budget_capped` (resumable). The call-count
  caps are unchanged and independent of the dollar cap.
- CLI: `gatebench budget report` (read only; does not create the ledger).
- Tests: MockTransport and FakeJudge only. 292 passed. Done test:
  `test_over_cap_call_is_refused_before_any_http_request` (0 HTTP requests). Mutation check:
  moving the reservation after the HTTP call makes that test fail (`assert 1 == 0`).
- No real call was made in G3. The ledger is empty; the 3 G2 calls predate it and are not in it.
- Assumed, not verified: that `max_tokens` on Gemini's OpenAI layer also bounds thinking tokens.
  If not, a call can cost more than its reservation; such rows are flagged
  `exceeded_reservation` and shown in the report.
- Known gap: when a unit's retry is refused by the budget, its earlier failed attempts are in the
  cost ledger but not in the runner's `attempts_used`.

## Plan stage G4 — smoke test with 30 real calls (2026-12-21, status `review`; the Tutor marks stages done)
- User decisions (2026-12-21): first 15 `dev_eval` items × 2 orders; 1-call probe, then resume;
  2 retries, cap 36. After run 1: prompt v2 with numeric length limits, record every failed
  attempt, re-run 30 calls with a new run id. Account limit seen by the user: 15 RPM.
- Code: `response_format` json_schema in `openai_compat.py`; `gatebench judge run --live
  --limit N --min-interval-s S` (REAL RUN banner, budgeted, separate live cache);
  `JudgeCall.attempt_errors`; Gemini list-wrapped errors unwrapped; prompt
  `mtbench-pairwise-v2`. Tests mock only; 299 passed.
- Real results: `docs/history/SMOKE_G4.md`. Invalid output 7/25 (28%, prompt v1) then 5/30 (17%,
  prompt v2); 0 fences; ledger $0.093575 total (Free Tier bills $0).
- Not verified: the cause of the one truncated JSON (finish_reason not stored).

## Plan stage G5: Protocol v0.4 (2026-12-25, status `review`; the Tutor marks stages done)
- `docs/PROTOCOL_v0.4.md`: judges, epsilon = 0.10, tie definitions, invalid output, single-vote
  human comparison, self-preference, Track B thresholds, limitations. ADR-004 amended (free path).
- Swap-check numbers approved by the user: 13 or more of 128 calls without a valid verdict, or
  agreement at or below the B1 length baseline (39/64). Either one triggers a question to the user.
- Small G4 fix: `JudgeCall.finish_reason` and `pacing_wait_ms`; pacing waits no longer count in
  `latency_ms`. `TRACK_A_GLOBAL_CAP` 700 -> 1600. Tests mock only; 303 passed.
- No model call was made in G5 and no test item was judged. The single-vote comparison,
  self-preference and `decide()` code do not exist yet (G7, G8).

## Plan stage G9: gate simulation (2026-12-25, status `review`; the Tutor marks stages done)
- Runs before G6 in the shortened plan (order G9, G6, G7, G8, G10). SIMULATED only: no API call, no
  cost, no dataset or test item touched.
- User decisions (2026-12-25): matplotlib as a dev-only dependency; rule 3 measured in a separate
  table, not changed; assumed rates; the "enough scenarios" criterion fixed before the run.
- Code: `noninferiority.py` (rule reused by `decide()` in G8), `gate_simulation.py`,
  `scripts/g9_gate_simulation.py`. Tests check that the fast simulated CI equals the real rule.
- Results: `docs/GATE_SIMULATION.md`, tables and charts in `reports/gate_simulation*`.
- Finding: outside the simple case no number of scenarios up to 200 meets the criterion. Judge
  errors hide part of the drop; without them 200 scenarios come close (96% and 5.3%). Recommended for G8: 100 scenarios in 20 families; epsilon
  stays 0.10.
- Open for protocol v0.5 (G6, user decision): number of scenarios; rule 3 FAIL or ESCALATE; minimum
  of 36 scenarios and the exact limit printed next to a zero-width CI.

## Plan stage G6: protocol v0.5 and the judge prompt (2026-12-25, status `review`; the Tutor marks stages done)
- User decisions (2026-12-25): published GPT-4 judgments as second judge; one 650 KB download; prompt
  chosen by dev agreement, version 1 on a tie, errors read for half of the questions only; stop before G7 at
  13 invalid outputs or agreement not above 39/64; minimum 36 scenarios; exact limit next to a zero-width CI.
- `docs/PROTOCOL_v0.5.md`; second-judge file pinned in `data/manifests/mtbench_gpt4_pair.json`;
  `data/gpt4_pair.py` (test verdicts sealed); `gatebench data fetch-gpt4-pair`; `--prompt-version`.
- Text limits 320 / 320 / 600 (`verdict-v2`), `max_tokens` 1024.
- REAL runs, dev only: `mtbench-pairwise-v2` 41/64, `mtbench-pairwise-v3` 39/64, no detectable difference.
  Version `mtbench-pairwise-v2` is frozen. Invalid outputs 4/128. Report: `docs/ERROR_ANALYSIS_G6.md`.
- Gemini does not beat the model-strength baseline (44/64) on dev; G7 measures it on 192 test items.
- No test item was judged and no GPT-4 verdict on test was shown or scored. Protocol v0.5 must be
  committed before G7.

## Plan stage G7: Track A test run (2026-12-26, status `review`; the Tutor marks stages done)
- User decisions (2026-12-25): the four rules of `docs/PROTOCOL_v0.6.md`; test run started after a second yes.
- Code: `judge_validation.py`, `scripts/g7_test_run.py`, `scripts/g7_report.py`, all committed before the first
  test call. A rehearsal on the stored G6 dev run gave the G6 numbers again.
- REAL run `g7-test-primary`, once, in two parts: 384/384 answered, 401 attempts, $0 billed.
- Results: `docs/RESULTS_G7.md`, tables in `reports/g7_test_results.*`. Gemini 126/192, GPT-4 123/192, no
  detectable difference; model-strength baseline 134/192, not beaten.
- 36 disagreements read and coded by Claude; not yet checked by a second reader.

## Phase G7.1 and G7.2: diagnostics and improvement study (added by the user, 2026-12-26; not in plan v2)
- G7.1 done, exploratory, stored predictions only: `docs/DIAGNOSTICS_G7.1.md`, `reports/g71_diagnostics.*`.
  The G7 report files are unchanged.
- G7.2 run on dev, exploratory, free path: 218 calls, 256 attempts, $0 billed. Report: `docs/RESULTS_G7.2.md`,
  tables in `reports/g72_experiments.*`. No detectable difference from the new prompt or the reference notes; the study
  cannot name the source of improvement. E3 and E4 (stronger model) were not tested.

## Plan stage G8: Track B demo (2026-12-28, status `review`; the Tutor marks stages done)
- User approved the plan and the rule order (a proven drop fails before extra major failures escalate).
- Dev phase done (REAL, 40 calls, $0): baseline 20/20 acceptable; judge right on 4 of 4 clear pairs, order-dependent on
  the equal pair; one line added to the judge prompt.
- Final run done once (REAL, 380 calls, $0, interrupted by a shutdown and resumed): degraded FAIL as expected, cosmetic
  FAIL against the expectation (2 critical failures, baseline 2). Report: `docs/RESULTS_G8.md`.
- Written: `support_checks.py`, `release_gate.py`, `support_prompts.py`, `scripts/g8_run.py`,
  `scripts/g8_report.py`, 120 synthetic scenarios in `data/track_b/g8/`, `docs/PROTOCOL_v0.7.md`. Tests use FAKE replies.

## Validation phase before G10 (from 2026-12-28; added by the user, not in plan v2)
- User decisions (2026-12-28): separate quality and regression verdicts, judge advisory only, quality floor 90% for the
  study, eight runs on the free tier, 30 blind labels and 3 fixtures by the user.
- Step 1: refund-amount bug fixed with regression tests; `docs/CORRECTION_G8.md`, `scripts/g8_correction.py`. The G8
  files are unchanged and `g8_report.py` still gives the same tables. `docs/PROTOCOL_v0.8.md` is a draft.
- Step 2, material before the engine: 14 result tables with expected decisions in
  `packages/gatebench-core/tests/fixtures/decisions.json`, 13 edited replies and 6 dev scenarios in
  `data/track_b/validation/`, the eight versions in `validation_prompts.py`.
- Step 2, engine: `packages/gatebench-core` (standard library only). It gives the expected answer for the user's 3 and
  Claude's 14 result tables. One rule was added while writing the tables: a critical failure fails also in an incomplete or
  small test.
- Step 3, simulation of the complete gate: `docs/FULL_GATE_SIMULATION.md`. Healthy PASS target reached; the 5% false-pass
  target fails in 2 of 8 claimed settings (8.6%). Nothing was changed afterwards.
- Step 4, non-shop example: `packages/gatebench-core/examples/invoice_fields.py`, also run in an empty project.
- Step 5: `scripts/validation_run.py` and `scripts/validation_report.py` written and tested with FAKE replies before any
  real call. Order: run, blind sheet, reading, labels, report.
- Dev phase (REAL, 26 calls, $0): the corrected baseline had no failure in the checks; protocol v0.8 frozen after it.
- Eight runs done once (REAL, 800 replies, 965 of 1,150 attempts in all, $0). Report: `docs/RESULTS_VALIDATION.md`. All seven compared
  versions FAIL, also the unchanged one; the checks missed 69 failures that the reader found. No rule was changed.

## Later gates (planned; see brief section 10)
P3-1 judge adapter + runner/cache · P3-2 judge validation · P3-3 policy/state/persistence/review · P3-4 API/security/observability · P3-5 dashboard/CI/packaging.

## Decisions log
| Date | Decision | Record |
|---|---|---|
| 2026-12-03 | Revised GateBench plan approved (planning report) | session plan |
| 2026-12-03 | Local runtime: llama.cpp `llama-server` (CPU), not Ollama | ADR-001 (model choice pending user confirmation) |
| 2026-12-03 | Persistence: stdlib `sqlite3`, no ORM unless needed | ADR-002 |
| 2026-12-16 | Remote OpenAI-compatible provider (OpenRouter; Groq/GitHub Models fallback), $15 cap | ADR-004 |
| 2026-12-16 | Track B approved: minimal checks + `decide()`, ~400 lines, cut order | ADR-005 |
| 2026-12-16 | Git initialised locally; frozen items listed | `docs/BACKLOG.md` |
| 2026-12-25 | Protocol v0.5: published GPT-4 judgments as second judge, frozen prompt, 100 scenarios | `docs/PROTOCOL_v0.5.md` |
| 2026-12-25 | Protocol v0.6: main comparison, 800-attempt limit, seeded error reading, no repeatability run | `docs/PROTOCOL_v0.6.md` |
| 2026-12-03 | Python 3.12 via uv, project-local `.venv` | ADR-003 |
| 2026-12-03 | Track B contract v0.2 + ACME policy v0 approved; judge-only critical findings → ESCALATE (never FAIL alone) | OPERATIONAL_CONTRACT.md |
| 2026-12-03 | Gate P3-0 closed: evidence = protocol v0.3, frozen split, metrics, dev baselines, Track B contract, 142 tests | this file |
| 2026-12-03 | scikit-learn is a dev-only dependency, used as a metric test oracle; runtime metrics stay numpy-only | plan section 3 |
| 2026-12-03 | Protocol D1–D5: canonical items, unique-majority ground truth, keep single-vote items, dedupe duplicate vote, 32/48 question split stratified by category | PROTOCOL.md v0.1 |

## Inputs for P3-0.3 (from the profile, 2026-12-03)
- 3,355 votes, 80 questions (ids 81-160), 1,814 canonical items (910 turn-1, 904 turn-2), 65 judges (7 author, 58 expert).
- 853 items have a single vote. 202 items have no unique majority. Raw human-human pairwise agreement on multi-vote items is 0.655 (3-class, not chance-corrected).
- Item-majority labels: FIRST 671 / SECOND 591 / TIE 350. Ties make up ~23% of votes.
- One duplicate vote (author_0, q128, claude-v1 vs gpt-3.5-turbo, turn 1): TIE in both presentation orders, so consistent. The keep/dedupe rule is still to be decided.
- The conversations in turn-1 rows contain both turns, so the judge input must be truncated to turn 1.

## Dev baseline findings (P3-0.6, 2026-12-03; dev only, LOQO)
- B2 model-strength prior: agreement 0.641 [0.588, 0.688], kappa 0.408. This is close to the raw human-human rate (0.655) without reading any answer, so the judge must beat it to show answer-level value.
- B1 length heuristic: agreement 0.549, kappa 0.297, r = 1.2. This is a strong verbosity signal in the human labels.
- B0 predicts FIRST. Canonical (alphabetical) order correlates with model strength, so FIRST is the dev majority (267/641).
- On the 64-item dev_eval subset, the CIs are about ±0.12 wide. An unpaired comparison of judge vs B2 will be underpowered. Proposal for P3-2 (needs approval): add a paired question-cluster bootstrap CI for the judge − baseline difference on the same items.

## Blockers and open items
- **Disk:** resolved. The user freed space and D: had 81 GB free on 2026-12-03. Downloading the model (~2.5 GB) and the runtime (24 MB) still needs explicit approval.
- **Not verified:** inference speed on this CPU (estimate ~1–1.5 min/call); Docker (Docker Desktop is likely unsupported on Win10 20H2).
- **Remote CI:** first run on 2026-12-27; lint and offline tests passed on Linux and Windows.

## Environment snapshot (2026-12-03)
Win10 Pro 20H2 (19042) · i7-8650U 4C/8T · 7.8 GB RAM · Intel UHD 620 · Python 3.12.16 (uv-managed) · uv 0.13.7 · git 2.54.
