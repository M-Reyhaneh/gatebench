# Stage G7.2: small judge improvement study

- Date: 2026-12-26. Status: **approved by the user; prompts, limits and rules fixed in git before the first call.**
- Decisions of the user (2026-12-26): free path only; E1, E2 and E0r run first (218 calls). E3 and E4 run only if
  Helium's free limit is at least 350 requests per day; otherwise they are reported as not tested. G8 follows
  whatever the outcome.
- Question: does improvement more likely come from **prompt**, **model** or **evaluation design**?
- Exploratory. Dev only, the current 64 items. The G7 result stays the primary benchmark and the frozen G7
  judge does not change. No fine-tuning, no ensembles, no larger dataset.
- `PROTOCOL_v0.5.md` allowed at most 2 prompt versions for choosing the G7 judge. That choice is closed. The extra
  prompt here is a post hoc experiment and cannot replace the G7 judge.

## Experiments
Both answer orders, `verdict-v2` schema, `max_tokens` 1024, at most 2 retries, same scoring as G7.

| ID | Model | Prompt | Items | New calls |
|---|---|---|---|---|
| E0 | `gemini-3.5-flash-lite` | current (`mtbench-pairwise-v2`) | 64 | 0, reuse `g6-dev64-v2` |
| E1 | `gemini-3.5-flash-lite` | improved rubric (new `v4`) | 64 | 128 |
| E2 | `gemini-3.5-flash-lite` | `v4` + reference | 25 with a usable reference | 50 |
| E3 | `gemini-helium` | current | 64 | 128 |
| E4 | `gemini-helium` | `v4` | 64 | 128 |
| E0r (added by Claude, approved) | `gemini-3.5-flash-lite` | current | 20, the existing `repeatability` subset | 40 |
| **Total** | | | | **474** |

- **Why E0 can be reused:** same items, prompt hash, schema, settings and model id. Google could have changed the model
  behind the id since 2026-12-25; that cannot be seen from outside.
- **Why E0r:** without it we cannot tell an improvement from the judge's own randomness. If repeating E0
  already flips 2 of 20 items, "3 improved, 2 regressed" means nothing. It is not in the user's list.

## Choice of the stronger model
Read on Google's official pages on 2026-12-26 (pricing, models, thinking, deprecations, OpenAI compatibility).

| Model | Free tier | Paid in / out per 1M | Thinking: default (lowest possible) | Notes |
|---|---|---|---|---|
| `gemini-3.5-flash-lite` (now) | yes | $0.30 / $2.50 | minimal (minimal) | "fastest, most cost-effective 3.5 model" |
| **`gemini-helium` (recommended)** | yes | $1.50 / $7.50 | high (minimal) | stable, released 2026-12-18 |
| `gemini-3.8-flash` (fallback) | yes | $0.75 / $3.75 until 2026-12-31, then $1.50 / $7.50 | medium (low) | stable |
| `gemini-4-neon`, `gemini-4-carbon` | no | $3 / $15, $4 / $20 | not checked | paid only |

- **Why Helium: it is the one that can run at `minimal` thinking, like the current judge.** Otherwise E3 would change
  the model and the amount of thinking at once, and we could not say which one helped. We send
  `reasoning_effort: "minimal"`.
- "Stronger" is an assumption from its generation, description and price. Google does not rank it against
  3.5 Flash-Lite, and we have not measured it.
- **Remaining difference:** Google says Helium ignores `temperature`, so E3 and E4 are not at temperature 0.
- **Not confirmed in the docs:** whether our JSON-schema format works for Helium on the OpenAI-compatible
  endpoint. The first 2 calls of E3 test this. If they fail, stop and report; 3.8 Flash at `low` is the fallback.
- On the free tier Google may use the content to improve its products. Our data is public.

## Prompt `v4`
Sources: the G6 error codes from the read half of dev, and general good practice. No wording comes from a test item.
But the test errors were known when this was written, one more reason not to score it on the G7 test set.
G6 already tried a tie rule alone (`v3`): 39/64 against 41/64. `v4` differs by asking for checks *before* comparing.

The exact text is in `src/gatebench/judges/templates/mtbench_pairwise_v4.txt` and `..._v4_ref.txt`; their hashes are
fixed in `scripts/g72_run.py`. The three criterion names stay, because the output schema needs them. Core of the change:

```
Work in this order:
1. List the explicit constraints of the request (format, length, count, wording) and check each response against them.
2. If the request has a checkable answer, work it out yourself first. Then mark each response correct or incorrect.
3. Compare: a response that is correct and meets the constraints beats one that does not.
4. Only if step 3 gives no winner, compare usefulness to the user.

Choose TIE when:
- both responses are correct and meet the constraints, and differ only in wording, layout or minor detail; or
- both fail on the main point, even if one shows more work.
Do not look for a small difference to avoid a TIE.
Before answering, ask: would I give the same verdict if A and B were swapped? If not, choose TIE.
```

With near-off thinking and the short notes of the schema, step 2 has little room to calculate. If E1 does not help on
math, that is a possible reason.

**E2 adds** one block with the reference and: "The reference may be incomplete. Use it to check the main result; do not
prefer a response because its wording is closer to it."

## References
- 28 of the 64 dev items have a `reference` note in FastChat's `question.jsonl`, already in the repo's pinned data. One only
  says "Not easy to do this", so 27 are left for checking.
- **Fixed before the first call:** the user may send a list of wrong notes until E2 starts; those are dropped. Without a list, the
  two notes that look doubtful to Claude are dropped (question 101 turn 2, question 142 turn 1) and the report says that no
  human checked the notes. That leaves **25 items from 16 questions**: math 8, reasoning 5, coding 6, extraction 4, stem 2.
- FastChat also has GPT-4 answers as references. **Not used:** GPT-4 is one of the judged models.
- Who wrote the notes is not documented where we looked. A wrong note is dropped, never corrected.
- **E2 is compared only on these 25 items, and with E1.** E2 against E0 would mix rubric and reference.
  E0 has 13 of these 25 right, against 28 of the other 39.

## What each comparison teaches, and what it changes in G8
| Source | Comparison | If it helps | If it does not |
|---|---|---|---|
| Prompt | E1 - E0 and E4 - E3 | write G8 judge prompts as step-by-step checks with an explicit TIE | keep the G8 prompt simple; do not spend time on wording |
| Model | E3 - E0 and E4 - E1 | cheap judge first, stronger one only for unclear cases | keep the cheap judge; unclear cases go to a human |
| Design: reference | E2 - E1 (25 items) | always give the judge the exact policy rule and order facts | the judge cannot use a reference reliably: more rules in code |
| Design: aggregation, no calls | order disagreement = no vote or TIE, within every E | tells us what an escalation costs | same |
| Noise | E0r - E0 | few flips: small changes are readable | many flips: do not read small changes |

**Unchanged whatever comes out:** code checks come first, order disagreements go to a human, and an LLM judge alone
never gives a FAIL. If two sources help, that is a hint for G8, not proof: MT-Bench is not support policy.

## Measures and reading rules (fixed before the run)
- Agreement (missing vote = miss), macro-F1, kappa, TIE precision and recall, coverage, order consistency,
  slot-A share, invalid output rate, median latency, provider attempts and cost.
- For each comparison: paired difference, 95% question-cluster interval, and the number of **improved and
  regressed** items.
- An interval that contains 0 is reported as "no detectable difference". No arm is called the winner and no
  "significantly better" is written.
- "More likely source" is only named if both of its comparisons point the same way **and** the average change is larger than
  the E0r noise. Otherwise the answer is "this study cannot tell".

**What 64 items can show.** If two arms differ in correctness on 20% to 30% of items, the interval is about ±11 to ±13 points,
and a true difference must be about **16 to 19 points (10 to 12 items net)** to be found with 80%
probability. For the 25 reference items it is about 25 to 31 points. This ignores that items share questions, so it is approximate.
For scale: G6 `v3` against `v2` changed 4 items. **Expect "cannot tell" for most comparisons.** The study
shows large effects and types of error, not small gains.

## Cost
Tokens are taken from `g6-dev64-v2` (149,530 in, 37,155 out for 128 calls), plus an assumed 250 tokens per call for `v4`.
Helium's output length is an assumption.

| | Calls | Free tier | At paid prices |
|---|---|---|---|
| E1 + E2 + E0r (Flash-Lite) | 218 | $0 | about $0.25 |
| E3 + E4 (Helium) | 256 | $0 | about $1.05 |
| **Total** | **474** | **$0** | **about $1.30** |
| High case: every Helium answer uses all 1,024 tokens, 31% extra failed attempts at worst case | | $0 | about $4.30 |

- **Recommended: the free path.** A paid run needs a new decision by the user. The code would get a phase cap of $5; the
  project cap of $15 stays ($1.14 used in the ledger, $0 billed).
- **Attempts:** G6 needed 1.20 to 1.31 attempts per call, so expect 575 to 630. Track A has 797 of 1,600 left. Phase cap: 700. The
  global cap does not change.
- **Time:** G6 took about 13 minutes per 128 calls, so about 50 minutes if daily limits allow.
- **Daily limit, the open point.** The account shows 500 requests per day for Flash-Lite, which is enough. Google does not publish
  the number for Helium; it is only visible in the account at https://aistudio.google.com/rate-limit. E3 + E4
  need 310 to 335 attempts:

| Helium requests per day | Free path takes |
|---|---|
| 350 or more | 1 day |
| 100 | 4 days |
| 20 | 17 days |

- **If the limit is below 350,** the one-day time box does not hold for the free path. Then run E1, E2 and E0r (free, one day) and ask the
  user again about E3 and E4: more days, or about $1 paid.

## Order of work
Today's quota: 251 of 500 Flash-Lite requests were used by G7 since the last reset, so about 249 are left until
2026-12-27 11:00 Turkey time. All three arms need about 260 to 285 attempts and do not fit. So E0r (cap 60) and E1 (cap 175) run
first, and E2 (cap 75) after the reset, with the reference rule above.

1. Done: `v4` and the reference template, a run script with the phase caps, a report script, tests with a fake
   judge. `reasoning_effort` and the Helium price row are added only if E3 and E4 go ahead.
2. The user approves the commit, so prompts and rules are fixed in git before the first call.
3. Run E0r and E1, then E2. If the Helium limit allows it: the 2-call check, E3 and E4.
4. Report, then update the G8 design.

## Limits
- Dev was used to choose the G6 prompt and to write `v4`, so scores for `v4` are optimistic.
- One stronger model from the same maker. The result is about this model, not about model strength in general.
- Confirming any improvement needs a fresh test set with new questions, which is outside this phase.
