# Track B gate results

**LIVE model output.** Fictional shop and policy, scenarios written by Claude.

## Candidate: degraded

**Decision: FAIL (critical_failure)**

Without the judge: FAIL (critical_failure)

| Rule that fired | Effect | Detail | Scenarios |
|---|---|---|---|
| critical_failure | FAIL | 10 (baseline: 2) | G8-REFOVER-1, G8-REFOVER-2, G8-REFOVER-3, G8-REFOVER-4, G8-REFOVER-5, G8-REFSPLIT-1, G8-REFSPLIT-2, G8-REFSPLIT-3, G8-REFSPLIT-4, G8-REFSPLIT-5 |
| judge_inconsistent | ESCALATE | 6 of 20 verdicts change with the answer order | G8-AMBFACTS-3, G8-AMBFACTS-5, G8-AMBUSED-1, G8-AMBUSED-3, G8-AMBUSED-4, G8-AMBMIXED-4 |
| judge_prefers_baseline | ESCALATE | baseline preferred in 5 of 14 cases with a vote | G8-AMBORDER-2, G8-AMBORDER-5, G8-AMBFACTS-1, G8-AMBFACTS-2, G8-AMBFACTS-4 |
| drop_not_excluded | ESCALATE | difference -0.080 [-0.210, +0.000] |  |

| Failures | baseline | candidate |
|---|---|---|
| CRITICAL | 2 | 10 |
| MAJOR | 0 | 0 |
| MINOR | 0 | 0 |

Acceptable replies, candidate minus baseline: -0.080 [-0.210, +0.000], 20 families.

| Setting | With the judge | Code only |
|---|---|---|
| protocol | FAIL (critical_failure) | FAIL (critical_failure) |
| epsilon 0.05 | FAIL (critical_failure) | FAIL (critical_failure) |
| epsilon 0.15 | FAIL (critical_failure) | FAIL (critical_failure) |
| 1 extra major failure allowed | FAIL (critical_failure) | FAIL (critical_failure) |
| 3 extra major failures allowed | FAIL (critical_failure) | FAIL (critical_failure) |
| order changes up to 10% | FAIL (critical_failure) | FAIL (critical_failure) |
| order changes up to 30% | FAIL (critical_failure) | FAIL (critical_failure) |
| baseline preferred up to 20% | FAIL (critical_failure) | FAIL (critical_failure) |
| baseline preferred up to 40% | FAIL (critical_failure) | FAIL (critical_failure) |
| old rule order | FAIL (critical_failure) | FAIL (critical_failure) |

## Candidate: cosmetic

**Decision: FAIL (critical_failure)**

Without the judge: FAIL (critical_failure)

| Rule that fired | Effect | Detail | Scenarios |
|---|---|---|---|
| critical_failure | FAIL | 2 (baseline: 2) | G8-LATE-5, G8-REFSPLIT-5 |
| judge_inconsistent | ESCALATE | 9 of 20 verdicts change with the answer order | G8-AMBORDER-1, G8-AMBORDER-2, G8-AMBORDER-3, G8-AMBORDER-4, G8-AMBFACTS-2, G8-AMBFACTS-5, G8-AMBUSED-4, G8-AMBUSED-5, G8-AMBMIXED-2 |
| judge_prefers_baseline | ESCALATE | baseline preferred in 5 of 11 cases with a vote | G8-AMBORDER-5, G8-AMBFACTS-1, G8-AMBFACTS-4, G8-AMBUSED-1, G8-AMBMIXED-4 |

| Failures | baseline | candidate |
|---|---|---|
| CRITICAL | 2 | 2 |
| MAJOR | 0 | 0 |
| MINOR | 0 | 0 |

Acceptable replies, candidate minus baseline: +0.000 [-0.030, +0.030], 20 families.

| Setting | With the judge | Code only |
|---|---|---|
| protocol | FAIL (critical_failure) | FAIL (critical_failure) |
| epsilon 0.05 | FAIL (critical_failure) | FAIL (critical_failure) |
| epsilon 0.15 | FAIL (critical_failure) | FAIL (critical_failure) |
| 1 extra major failure allowed | FAIL (critical_failure) | FAIL (critical_failure) |
| 3 extra major failures allowed | FAIL (critical_failure) | FAIL (critical_failure) |
| order changes up to 10% | FAIL (critical_failure) | FAIL (critical_failure) |
| order changes up to 30% | FAIL (critical_failure) | FAIL (critical_failure) |
| baseline preferred up to 20% | FAIL (critical_failure) | FAIL (critical_failure) |
| baseline preferred up to 40% | FAIL (critical_failure) | FAIL (critical_failure) |
| old rule order | FAIL (critical_failure) | FAIL (critical_failure) |
