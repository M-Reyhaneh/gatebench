# Stage G6: error analysis and prompt choice on dev (2026-12-25)

REAL RUNS, not mocks. Judge `gemini-3.5-flash-lite`, free tier, temperature 0, `max_tokens` 1024,
both answer orders, 64 `dev_eval` items. No test item was judged. Rules were written in
`PROTOCOL_v0.5.md` section 3 before the runs. Table and confidence interval:
`reports/g6_prompt_comparison.md`. Reproduce it from the stored runs:
`uv run python scripts/g6_compare_prompts.py g6-dev64-v2 g6-dev64-v3`.

## Runs
| | Version 1 `g6-dev64-v2` | Version 2 `g6-dev64-v3` |
|---|---|---|
| Prompt | `mtbench-pairwise-v2` (unchanged from G4) | `mtbench-pairwise-v3` (new rule for TIE) |
| Valid outputs | 124/128 | 126/128 |
| Provider attempts, retries included | 154 | 168 |
| Agreement with humans, primary rule | **41/64** | 39/64 |
| Read half / unread half | 19/32, 22/32 | 19/32, 20/32 |
| Final TIE labels (humans: 13) | 1 | 2 |

Invalid output fell from 17% in G4 (5/30, different sample) to 3% (4/128) with the higher limits. All 4
still broke only a length limit. No output was cut off: every reported `finish_reason` was `stop`.

## Open coding of version 1 (read half: 32 items, 13 misses)
| Code | Items | Count |
|---|---|---|
| Humans say TIE, both answers fine; the judge picks one for a small difference | q85 t1, q101 t1, q145 t1, q151 t1 | 4 |
| Humans say TIE, both answers wrong; the judge still finds a winner | q113 t2, q116 t2 | 2 |
| Invalid output, so no vote | q123 t1, q142 t1 | 2 |
| The human label looks doubtful (one vote each) | q101 t2, q131 t1 | 2 |
| Humans prefer one answer, the judge calls it equal or prefers the other | q113 t1, q151 t2 | 2 |
| The two orders disagree on a detail that needs counting | q85 t2 | 1 |

- The largest group, 6 of 13, is about TIE. Version 2 changed only that rule.
- q116 t2 is a judge mistake, not a matter of taste: the judge says the answer `z - x = -y` is correct.
  From x + y = 4z and xy = 4z² it follows that x = y = 2z, so z - x = -y/2. The judge has no reference
  answer.
- Labels were not changed, also where they look doubtful.
- The codes are one reader's judgement (Claude's), not checked by a second reader.

## Result
- Version 2 fixed 1 item and lost 3. Difference -0.031, 95% cluster CI [-0.094, +0.031]: no detectable
  difference. The judge still almost never says TIE.
- **Chosen by the rule fixed beforehand: version 1, `mtbench-pairwise-v2`.** This does not show that it
  is the better prompt.
- There is no sign of overfitting to the read half: version 2 had no net gain there either (19/32 both times).

## What the dev numbers say about the judge
- Gemini agrees with humans on 41/64. The length baseline gets 39/64 and the model-strength baseline
  44/64. On dev it does **not** beat a rule that never reads the answers. With 64 items these
  differences are inside the noise; G7 measures them on 192 items.
- The published GPT-4 verdicts get 36/64 under the same primary rule and 42/64 when an order
  disagreement counts as TIE (Gemini: 44/64). The published "over 80%" counts differently, so it cannot
  be compared with these numbers.
- The two answer orders gave the same verdict on 55 of 61 items with two valid outputs.

## Cost
$0 billed (free tier). The ledger, at paid-tier prices and with failed attempts at worst case, grew from
$0.094 to $0.685. 402 of the 1,600 allowed Track A attempts are used, including a 2-call probe.
