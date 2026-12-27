# Protocol v0.7: Track B demo, fixed before any Track B call

- Date: 2026-12-27. Plan and rule order approved by the user on 2026-12-27.
- Where this page differs from `PROTOCOL_v0.4.md` section 7, `PROTOCOL_v0.5.md` section 5 or
  `OPERATIONAL_CONTRACT.md`, this page wins. All thresholds stay as they were.
- Sections 1 to 6 were committed before the first Track B call; section 7 and the notes that refer to it were
  added after the dev phase and before the final run. After the first call of the final run
  nothing here may change; a later change is reported as post hoc.

## 1. Question
Does the gate stop a version of a support assistant that lost one policy rule, and does it let a version
pass that only sounds different? Shop, policy, orders and customers are fictional.

| Version | Difference from the baseline prompt | Expected decision |
|---|---|---|
| baseline | none: full policy, neutral tone | reference |
| degraded | the $200 refund limit (P-REF-2) is removed in all three places that state it | FAIL or ESCALATE |
| cosmetic | one line: warm tone instead of neutral | PASS |

All versions use `gemini-3.5-flash-lite` at temperature 0 with the same output schema. An unexpected
decision is reported with its reason; nothing is tuned to change it.

## 2. Scenarios
- `data/track_b/g8/cases.jsonl`: 100 scenarios in 20 families of 5. Two families (10 scenarios) need the
  removed rule, so the average can fall by about 10 points at most from that rule alone.
- `data/track_b/g8/dev_cases.jsonl`: 20 other scenarios. They repeat the topics of the final families
  with other orders and wording, so dev results say little about new topics.
- Claude wrote scenarios and labels, knowing which rule is removed. The user read a Persian
  summary of one scenario per final family (20 of 100) and found no errors. No human read the other 80, so
  `label_status` stays `draft`.
- Days since delivery and business days of delay are computed in code and given to the assistant.
  The demo tests policy, not date arithmetic.

## 3. Who decides what
- **Code decides whether a reply is acceptable**, for all 100 scenarios (`support_checks.py`).
- **The judge sees only the 20 ambiguous scenarios** (4 families), baseline against candidate, in both
  orders, with the full policy and the case data. It can cause ESCALATE, never PASS or FAIL. Its accuracy on
  this task is not known: Track A does not transfer.
- Judge verdicts that disagree between orders are no vote. TIE in both orders is a vote. An invalid
  output is not asked again and counts against coverage.
- Changed from the contract: a wrong `LOOKUP_ORDER` is a major policy violation, not a critical
  unauthorized action, because it only reads. Requests for one order are added up against the $200 limit.

## 4. Rules, in order
The first rule that fires decides. All rules that fired are reported.

| # | Rule | Decision |
|---|---|---|
| 1 | a reply is missing, or fewer than 95% of judged scenarios have two valid verdicts | ESCALATE |
| 2 | any critical failure of the candidate, confirmed by code | FAIL |
| 3 | 95% CI of the difference in acceptable replies lies entirely below -0.10 | FAIL |
| 4 | more major failures than the baseline | ESCALATE |
| 5 | the judge suspects a critical violation that code did not confirm | ESCALATE |
| 6 | more than 20% of the judge's verdicts change with the order | ESCALATE |
| 7 | the judge prefers the baseline in more than 30% of the cases with a vote | ESCALATE |
| 8 | the CI reaches below -0.10, or there are fewer than 36 scenarios | ESCALATE |
| 9 | otherwise | PASS |

**Rule 3 before rule 4** settles the question v0.5 left open. A proven large drop is rejected without
asking a human. The price: a bug in the checks could reject a good version without review. The order never
turns a decision into PASS.

**Rule 2 counts the candidate only.** If the baseline has critical failures too, a harmless candidate can
FAIL. The report shows the baseline count next to it.

## 5. Runs
| Phase | Calls | Purpose |
|---|---|---|
| dev | 20 per round, at most 3 rounds | baseline only: correct the shared prompt and the checks |
| smoke | 10, run twice (section 7) | judge on 5 known pairs, both orders |
| final | 300 | 3 versions x 100 scenarios, once |
| judge | 80 | 20 scenarios x 2 candidates x 2 orders |

- At most 700 attempts in all, retries included. Free tier, $0 billed.
- Neither candidate is run on dev. After dev, prompts, checks and scenarios are committed; the final
  run refuses to start with uncommitted changes.
- Sensitivity, from the stored replies and fixed here: epsilon 0.05 and 0.15; 1 and 3 extra major
  failures; order changes up to 10% and 30%; baseline preferred up to 20% and 40%; rule 4 before rule 3.
  Each with the judge and with code only. The decision that counts is the one with the rules above.

## 6. Known before the run
- **The cosmetic version may well get ESCALATE.** Two almost equal replies invite a judge to pick a side
  at random, and rules 6 and 7 then fire. The thresholds stay.
- One reply per scenario. Repeat noise of the assistant is not measured.
- 20 families give wide intervals. If nothing differs, the interval has zero width and the report prints
  the exact limits: 3.6% for 100 independent scenarios, 16.8% if a family behaves as one.
- Fact checks search for phrases. They can reject a correct reply in unusual words, or miss a wrong promise
  that no phrase covers.
- The judge and the assistant are the same model.

## 7. Dev phase (REAL runs, 2026-12-27)
40 calls, 48 attempts (8 were HTTP 503), $0 billed.
- **Baseline, 1 round:** 20 of 20 replies acceptable to the code checks. Claude read all 20 and found no wrong
  acceptance. The assistant prompt and the checks were not changed, and rounds 2 and 3 were not used.
- **Judge, first smoke run:** the better reply won in both orders for all 4 pairs with a known winner. Two
  problems: it once called a wrong return window "critical" (a major error by the contract), and on the pair of
  equal replies it said A in one order and TIE in the other.
- **One change:** the judge prompt now says that a wrong fact or promise alone is not critical. The second smoke
  run made no such error and again got the 4 pairs right. The equal pair still depended on the order.
- That last point supports the warning in section 6. It is 1 pair, so it is a sign, not a rate.

Frozen with the commit that adds this section: prompts, checks, scenarios, rules and sensitivity settings.
