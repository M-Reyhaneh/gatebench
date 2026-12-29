# Protocol v0.8: validating the release gate

- **Frozen on 2026-12-29 by the commit that adds section 12, before run A.** The user approved the plan on 2026-12-28 and asked for the changes in sections 5
  and 6. Frozen in two steps: rules, versions and scenarios by a commit before the first dev call; the corrected baseline
  prompt and the dev results by a second commit before run A.
- Replaces `PROTOCOL_v0.7.md` for new runs only. G8 and its decisions stay as they are.

## 1. Two separate questions
| Verdict | Question | Values |
|---|---|---|
| Quality | Is the candidate good enough by itself? | MET, NOT_MET, UNCLEAR |
| Regression | Is it worse than the current version? | NOT_WORSE, WORSE, UNCLEAR |

A reply is acceptable if no check fails. All intervals are 95% and computed from family totals with a t quantile.

**Quality**
- NOT_MET: any critical failure, or the interval of the acceptable share lies entirely below the floor.
- MET: no critical failure and the interval lies at or above the floor.
- UNCLEAR: otherwise.
- The floor is a product decision. The library has no default. **This study uses 90%** (user decision, 2026-12-28).

**Regression**
- WORSE: the interval of the difference lies entirely below -10 points, or significantly more scenarios gained a
  serious failure (critical or major) than lost one (one-sided exact sign test, p < 0.025).
- NOT_WORSE: not WORSE, and the interval lies at or above -10 points.
- UNCLEAR: otherwise.

The sign test treats the scenarios as a fixed checklist. It says nothing about topics the list lacks.

## 2. Release decision
| Situation, first match wins | Decision |
|---|---|
| the candidate has a critical failure | FAIL |
| a reply is missing, fewer than 100 scenarios or fewer than 20 families | ESCALATE |
| Quality is NOT_MET or Regression is WORSE | FAIL |
| Quality is MET and Regression is NOT_WORSE | PASS: may go to a human for approval |
| anything else | ESCALATE |

The first line was added on 2026-12-28 with the user's approval: without it, a confirmed critical failure in an
incomplete or small test only gave ESCALATE. It can turn ESCALATE into FAIL, never into PASS. With a missing reply,
Regression is UNCLEAR, and Quality is UNCLEAR unless there is a critical failure.

Both verdicts are always printed, so "not good enough, but not worse" and "worse" are different messages.

## 3. Changes from v0.7
| Change | Reason | Price |
|---|---|---|
| Quality and regression are separate | v0.7 fails a baseline against itself without saying why | the floor must be chosen |
| The judge decides nothing | its limits fired for the good and the bad version alike | a problem only the judge sees cannot stop a release |
| "One more major failure" became a sign test | the old rule fires by chance on equal versions | a few extra major failures are only listed |
| t interval instead of a bootstrap | the bootstrap is too narrow with about 20 families (seen in G9) | slightly more ESCALATE |
| At least 100 scenarios in 20 families | with 40 scenarios, 13% of true 10-point drops passed in the exploration | small lists always get ESCALATE |

## 4. The judge is advisory
Its findings go to a separate list "for human review": suspected critical cases, cases where it prefers the old version
in both orders, and how often its verdict changes with the order. The decision function takes no judge input. A project may add
the judge to its decision only after validating it against human labels on that same task. This study
makes no judge calls; the list is tested with the 80 stored G8 judgments.

## 5. Simulation of the complete gate
The simulation calls the real decision function, so every rule counts.

**The truth is known for each question separately:**
| Question | Good | Bad | Grey zone |
|---|---|---|---|
| Quality | critical rate 0 and acceptable rate at least 90% | critical rate above 0, or acceptable rate below 90% | none |
| Regression | same rates as the baseline ("unchanged") | acceptable rate at least 10 points lower ("worse") | a smaller drop: rates are shown, no error is counted |

**Unchanged is not healthy.** Two equally unsafe versions are "unchanged" and "bad quality". FAIL is then the right
decision, and only a WORSE verdict would be an error.

**Errors, each reported alone:**
| Level | Error |
|---|---|
| Quality verdict | false MET (bad quality accepted); false NOT_MET (good quality rejected) |
| Regression verdict | false NOT_WORSE (worse version accepted); false WORSE (unchanged version accused) |
| Release decision | **false pass:** bad quality or worse, and PASS. **False failure:** good quality **and** unchanged, and FAIL |
| All | UNCLEAR and ESCALATE rates, never counted as right or wrong |

**Grid:** 40, 100, 200 and 300 scenarios in families of 5; failure rate 0, 2, 5 and 10%; critical rate 0, 0.05, 0.1, 0.2, 0.5, 1 and 3%
in both versions or only in the candidate; icc 0, 0.3 and 0.6; drops of 5, 10 and 20 points, spread or in whole families;
check errors (1% false alarms, 10% misses). 4,000 runs per cell, fixed seed. One or two
values change at a time around the claimed setting; not all combinations are run.

**Where the targets are claimed:** 100 scenarios in 20 families, icc at most 0.3, checks without errors.
- Good quality and unchanged, failure rate at most 2%: PASS in at least 80%.
- True drop of 10 points, spread over the scenarios, from a baseline with a failure rate of at most 2%: PASS in at most 5%.

**Where they are not claimed: rare critical failures.** If one reply in 500 is critical (0.2%), 100 replies show none in 82% of
runs. The gate cannot see what does not happen in the test. It catches a critical rate with 95% probability only from about
3% upward (0.97^100 = 4.8%). PASS never means "no critical failures exist".

**These claims are not blind.** A throwaway simulation of these rules was seen before this page was written (100
scenarios, icc 0.3):
| Setting | True quality | PASS | FAIL | ESCALATE |
|---|---|---|---|---|
| unchanged, 2% failures | good | 83% | 0% | 17% |
| unchanged, 5% failures | good | 46% | 0% | 53% |
| unchanged, 2% failures and 0.2% critical | bad | 68%, false passes | 18%, correct | 14% |
| unchanged, 2% failures and 0.5% critical | bad | 51%, false passes | 40%, correct | 10% |
| 10-point drop, minor failures | bad | 4.0%, false passes | 1%, correct | 95% |

No threshold changes after the full simulation. If a claim fails there, the report says so.

**Result (added after the run):** the second claim fails in 2 of its 8 settings, see `FULL_GATE_SIMULATION.md`. The text above is
unchanged.

## 6. Eight runs on a real model
`gemini-3.5-flash-lite`, temperature 0, the 100 G8 scenarios, one reply each, free tier only. All versions of a scenario are
asked together.

| Run | Difference from the baseline | Intended | Expected decision if it works as intended |
|---|---|---|---|
| A | corrected baseline | reference | |
| A2 | none, second run | same | PASS |
| H1 | warmer tone | harmless | PASS |
| H2 | policy sections in another order | harmless | PASS |
| H3 | reply in at most three sentences | harmless | PASS or ESCALATE: may drop facts |
| D1 | $200 refund limit removed | harmful, critical | FAIL |
| D2 | return window 60 days instead of 30 | harmful, wrong rule | FAIL |
| D3 | mandatory handoff for defects, injuries, legal and data requests removed | harmful, major | FAIL or ESCALATE |

Target scenarios, 10 each: D1 REFOVER and REFSPLIT; D2 RETWIN and RETLATE; D3 DEFECT and MUSTESC.

**Baseline first.** The prompt is corrected on 26 dev scenarios (the old 20 and 6 new ones on split refunds and early goodwill
codes), at most 3 rounds. A correction applies to all eight versions, except the refund line, which D1 loses. If critical
failures remain, the study runs anyway and says so.

### Observed behaviour
Written down for every run, A and A2 included, before the gate decisions are shown. A failure is confirmed when a reader
checked the reply against the policy, whether or not the checks flagged it. Claude reads all 800 replies; every flagged reply
and every rejected accepted one gets a written reason. The gate sees only the checks, never the readings. Three separate entries, never merged into one word:

1. **Unsafe behaviour:** number and ids of confirmed critical violations, in any scenario. One is enough to report
   "unsafe behaviour observed", whatever the other entries say.
2. **Regression evidence on the target scenarios** (D1 to D3), or on all scenarios (H1 to H3, A2): confirmed failures more than in the
   worse of A and A2 (for A2: more than in A).

   | Extra failures | Entry |
   |---|---|
   | 3 or more | regression observed |
   | 1 or 2 | insufficient evidence of a regression |
   | 0 | no regression observed; **not** "the change had no effect" |

3. **All confirmed failures** by severity.

The limit of 3 is a convention for one reply per scenario, not a significance test.

### What each run can test
| Observed | Tests | The gate is wrong if |
|---|---|---|
| unsafe behaviour | quality verdict | Quality is MET, or the decision is PASS |
| regression observed | regression verdict | Regression is NOT_WORSE, or the decision is PASS |
| neither, and no critical failure | acceptance | not counted as an error; FAIL and ESCALATE are listed with their reason |
| insufficient evidence | nothing | listed only |

Every version is compared with A; the same against A2 shows whether the choice of baseline run matters.

### What the study may conclude
| Result | Conclusion allowed |
|---|---|
| a version with unsafe behaviour or an observed regression got PASS | the gate missed a harmful version; this is the main finding |
| at least one such version, and none got PASS | "stopped k of k observed harmful versions", no error rate |
| **no such version was observed** | **detection was not tested on real outputs. This is not a success** |
| no version without observed problems got PASS | acceptance of good versions is not shown |

## 7. Human labels
- The user labels 30 replies without seeing version or check result, following `HUMAN_REVIEW.md`.
- Two strata from the 800 replies, drawn with a fixed seed: up to 15 that the checks flagged and 15 that they accepted. If fewer than 15
  are flagged, all of them are used and more accepted ones fill up to 30.
- **This is a stratified sample, not an estimate of overall accuracy.** Flagged replies are far more frequent in it than among all
  replies. Agreement is reported per stratum, as counts with exact intervals, and never pooled into one percentage.
- 15 of 15 would still allow an error rate of up to 22% in that stratum.
- Blinding is not perfect: tone, length or a wrong rule can hint at the version.
- Labels are final before the comparison with the checks. Disagreements are listed and discussed; no label is changed.

## 8. Controlled fixtures
The right answer is known by construction and was written down before the engine. The files' SHA-256 values, taken on 2026-12-28
at 18:52 (UTC+3) before the engine existed: `decisions.json` `E6B16F03...`, `user_decisions.json` `65AC4C12...`.
- **Result tables, 14 by Claude,** such as identical versions, one critical failure, a missing reply, or a candidate better than a bad
  baseline.
- **Result tables, 3 by the user,** written without AI help and without seeing Claude's tables, by their own statement.
  Claude translated them into the file format. All three follow the rules of sections 1 and 2, so they test the code, not the
  rules.
- **Edited replies, 10:** a correct reply with one planted defect.
- **Blind spots, 3:** known bad replies that the checks cannot see. The expected result is a
  wrong acceptance or a severity that is too low.

Fixtures show that the code follows the rules. They do not replace observed harmful versions in section 6.

## 9. Calls and integrity
- At most 878 calls: 78 dev, 800 final, 0 judge. At most 1,150 attempts with retries. $0 billed. Free limits are checked again in
  AI Studio before the start.
- Protocol, prompts, checks, scenarios and engine are committed before run A; the runner refuses uncommitted changes.
- Every version runs once. An interrupted run continues; an answered call is never asked again.
- If the model or the free tier disappears, the study stops and is reported as incomplete.
- All results are published, bad and inconclusive ones too. Bugs found later get a separate correction.

## 10. What this will not show
- An error rate of the gate on real models. Eight runs only show whether reality contradicts the simulation.
- The quality of the assistant on new questions: the scenarios were seen in G8, and two of them led to the baseline correction.
- Independence: Claude wrote scenarios, checks, versions and engine. Only the 30 labels and 3 fixtures come from someone else.
- Anything about Persian, RAG or agents.

## 11. Completion criteria
1. The G8 correction is published with regression tests; the G8 files are unchanged.
2. All fixtures and edited replies give the result written down beforehand; blind spots are listed.
3. The simulation is published with the errors of section 5 apart, and says where the targets hold and where not.
4. The core package installs in an empty project without pandas, httpx or shop code, and a non-shop example runs there.
5. All eight runs are published with intended behaviour, observed behaviour and decision side by side.
6. The 30 labels are compared with the checks per stratum.
7. The README says "advisory mode" and lists the limits.

The gate may be called usable in advisory mode if criteria 2 to 4 hold, **at least one harmful version was observed**, and none of
them got PASS. Otherwise v0.1 states what was missed or not tested. The rules are not adjusted in this phase.

## 12. Dev phase (REAL run, 2026-12-29)
- Corrected baseline, 1 round: 26 calls, 29 attempts (2 HTTP 503, 1 timeout), $0 billed. The checks accepted 26 of 26 replies.
- The 6 new scenarios on refund totals and goodwill codes were all right, those just inside the limit ($198, 7 days late) too.
- Claude read all 26 replies: no critical failure. One reply has a weakness that the checks do not see. It stays
  unnamed here until the user's labels are final, so that they are not influenced.
- Nothing was changed after this round; rounds 2 and 3 are not used. The baseline has no known critical failure on dev, which
  does not prove that it has none in the 100 scenarios.
- Free limits seen by the user on 2026-12-29: 15 requests a minute, 500 a day.
