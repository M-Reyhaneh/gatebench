# Stage G7.2: does a better prompt or a reference help the judge? (2026-12-27)

**REAL RUNS, dev only, EXPLORATORY.** The G7 test result stays the primary benchmark (`RESULTS_G7.md`) and the G7 judge
does not change. Design and reading rules were in git before the first call (`DESIGN_G7.2.md`, commit `8e46afb`). Tables:
`reports/g72_experiments.md`. Reproduce from the stored calls: `uv run python scripts/g72_report.py`.

## Answer
**This study cannot tell whether improvement comes from prompt, model or evaluation design.**
- The new prompt and the reference notes both gave **no detectable difference** in agreement.
- The stronger model (E3, E4) was **not tested**: Helium's free daily limit was not known, and the plan was free only.
- Repeating the old setup unchanged moved the score more than the new prompt did.

| Comparison | Items | Right: new, old | Improved | Regressed | Difference in agreement |
|---|---|---|---|---|---|
| New prompt (E1 - E0) | 64 | 43, 41 | 4 | 2 | +3.1 points [-4.7, +10.9] |
| Reference note (E2 - E1) | 25 | 14, 14 | 2 | 2 | 0.0 points [-14.8, +16.7] |
| Same setup twice (E0r - E0) | 20 | 12, 10 | 2 | 0 | +10.0 points [0.0, +23.8] |

Brackets are 95% intervals from resampling questions. A missing vote counts as a miss.

## What each experiment showed
**Noise (E0r).** With the same prompt, model id and temperature 0, 3 of 40 single verdicts changed. Both "improved" items had an
invalid output the first time and a valid one the second. So one or two items of difference mean nothing here. One of
the four items the new prompt "improved" (`q128`, gpt-3.5-turbo vs gpt-4, turn 2) also improved by repetition alone.

**Prompt (E1).** The judge found 2 of 13 human ties, against 0 before. Macro-F1 rose by 0.13 [-0.00, +0.24], mostly
because of those 2 items. Order consistency (54/61 against 55/61) and invalid outputs (4/128 both times) did not improve.

**Reference note (E2).** Agreement did not change, but the kind of error did:

| Same 25 items | E1, no note | E2, with note |
|---|---|---|
| Items with a vote | 20 | 16 |
| Wrong votes | 6 | 2 |
| No vote | 5 | 9 |
| Right if an order disagreement counts as TIE | 16 | 21 |

With the note, 7 of the 9 human ties ended as an order disagreement (2 without it) and none got a winner (4 without it). The difference in the last row is
+20 points [+7.7, +34.6]. **This is a hint, not a result:** the main measure shows no difference, this row is one of
many measures, the wrong-vote count was added after seeing the data, and there are only 25 items from 16 questions. The
judge still did not say TIE: it kept picking a side, and the side changed with the order.

## What this means for G8
1. **Code checks first, unchanged.** Nothing here makes the judge reliable enough to decide alone.
2. **Give the judge the exact policy rule and order facts.** The reference hint supports it, and it costs nothing in G8 because the
   policy is ours.
3. **Always judge both orders and send disagreements to a human.** With the note this is where most former errors went. Expect
   more escalations, not fewer.
4. **Do not spend more time on prompt wording.** Use a short step-by-step prompt with an explicit TIE and freeze it.
5. **Do not read small changes in judge scores.** Repeat a few cases to see the noise.
6. A stronger second judge stays an open idea, not a plan.

These are design hints. MT-Bench is not support policy, so G8 needs its own checks and labels.

## Limits
- 64 items can only show differences of about 16 to 19 points, 25 items about 25 to 31.
- The noise sample has 20 items, and only one repeat.
- **No human checked the reference notes.** Claude left out three: one with no content and two that looked doubtful.
- Dev was used before to choose a prompt, and the author of the new prompt knew the test errors.
- E0 ran on 2026-12-25, the others on 2026-12-26 and 27. Whether Google changed the model in between is not visible.
- Confirming anything here needs new questions.

## Run and cost
218 calls, all answered, 8 invalid outputs. 256 provider attempts, $0 billed (free tier). The ledger at paid prices is now $1.56
of the $15 cap. Track A has used 1,059 of 1,600 attempts. Median latency per call: 1.7 s for E0, 2.3 s for E1, 3.0 s for E2.
