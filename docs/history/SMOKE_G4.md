# Stage G4 smoke report: 30 real judge calls (2026-12-21)

REAL RUNS, not mocks. Provider: Gemini OpenAI-compatible endpoint
(`generativelanguage.googleapis.com/v1beta/openai`), model `gemini-3.5-flash-lite`, Free Tier,
`seed` not sent (ADR-004). Settings: temperature 0, top_p 1, max_tokens 400. Items: the first
15 `dev_eval` items by item id (`--limit 15`), both orders. Test subsets stay sealed. Every
attempt went through `BudgetedJudge` and the cost ledger. Raw records: `runs/<run id>/` and
`runs/runs.sqlite` (git-ignored). All raw responses of both runs were read.

The verdict schema is now sent as `response_format: {"type": "json_schema", ...}` (strict).
Gemini's OpenAI-compatibility page shows structured output only through the OpenAI SDK
`parse` helper, which sends this shape; the page does not document the raw field. The
structured-output page says `minLength`/`maxLength` are not enforced.

## Runs

| | Run 1 `g4-smoke-dev15` | Run 2 `g4-smoke-dev15-v2` |
|---|---|---|
| Prompt | `mtbench-pairwise-v1` | `mtbench-pairwise-v2` (length limits stated in numbers) |
| Pacing | none | `--min-interval-s 4.5` (account limit 15 RPM) |
| Provider attempts (cap 36) | 36 (cap reached) | 34 |
| Units with a record / planned | 27 / 30 | 30 / 30 |
| Responses received | 25 | 30 |
| OK | 18 | 25 |
| INVALID_OUTPUT | 7 | 5 |
| **Invalid-output rate (of responses)** | **7/25 = 28%** | **5/30 = 17%** |
| EXECUTION_ERROR | 2 (HTTP 429 quota) | 0 |
| Failed attempts that a retry fixed | 7 (cause not recorded) | 4 (all HTTP 503 "high demand") |
| Ledger cost (paid-tier upper bound) | $0.052808 | $0.040767 |

Ledger total after G4: $0.093575 over 70 attempts (15 charged at worst case because no usage
was reported). The Free Tier bills $0. Tokens in run 2 (30 responses): 30,442 prompt,
8,383 completion; largest completion 384 tokens.

## Invalid outputs, by cause

- Run 1: all 7 were `schema` errors from text longer than the schema limits (note up to 201
  chars vs 160, quote up to 187 vs 160, justification up to 340 vs 300). No markdown fence and
  no misspelled key in any response (the G2 failure did not recur once the schema was sent).
- Run 2: 4 length errors (2 justification, 2 quote) and 1 `json_decode`: the text stops after
  the last field without the closing brace, at 384 completion tokens. Truncation is the likely
  cause but it is **not verified**, because `finish_reason` is not stored in the call record.

## Latency

- Run 1, single-attempt responses (n = 18): median 2.4 s, min 1.3 s, max 6.7 s; with retries
  the slowest unit took 10.9 s.
- Run 2 numbers are **not a clean latency measure**: the pacing wait happens inside the timed
  provider call, so `latency_ms` includes up to 4.5 s of waiting (single-attempt median 4.6 s).

## Other observations

- Unverified evidence quotes (not found verbatim in the cited answer): 3 OK calls in run 1,
  2 in run 2. Counted, not rejected, as designed.
- Gemini returns errors as a JSON list `[{"error": ...}]`; the old parser fell back to the raw
  text, and the 300-char excerpt cut off the quota metric. Fixed (see below).
- Agreement numbers are in each run's `summary.md`. 15 items carry no statistical meaning, and
  no prompt choice was made from them.

## Fixes made in G4 (only for problems seen)

1. `response_format` json_schema sent (plan task; fixed the G2 fence and key problems).
2. Prompt v2 states the length limits in numbers (length errors 7 → 4; small sample).
3. Every failed attempt is kept in `JudgeCall.attempt_errors` (run 1 hid 7 retry causes).
4. Gemini's list-wrapped error body is unwrapped; error excerpt raised to 600 chars.
5. `--min-interval-s` spaces request starts for the provider RPM limit (run 1 hit 429).

## Open (not fixed in G4)

- Pacing wait is counted in `latency_ms`; measure it outside the timed call.
- `finish_reason` and other `provider_meta` are not stored in the call record, so truncation
  cannot be confirmed.
- 17% invalid output is still high. What to do about it (prompt, limits, max_tokens, retry on
  invalid output) is a protocol decision for G5, not a G4 fix.
