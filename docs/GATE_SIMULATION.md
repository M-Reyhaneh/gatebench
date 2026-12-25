# Gate simulation (stage G9)

> **SIMULATED.** Every number here comes from random draws with rates we chose. No model, judge,
> API or dataset was used. The results describe the decision rule, not a real judge or chatbot.

- Date: 2026-12-25. Rule: `docs/PROTOCOL_v0.4.md` section 7, epsilon = 0.10, 95% bootstrap CI over
  scenario families. Code: `src/gatebench/noninferiority.py`, `src/gatebench/gate_simulation.py`.
- Reproduce: `uv run python scripts/g9_gate_simulation.py` (about 4 minutes, fixed seed).
- All tables: `reports/gate_simulation.md`. 4,000 runs per cell, 95% Monte Carlo error at most 1.5
  points (0.7 points near 5%).

## Settings
- **Simple:** independent scenarios, judge without errors, the candidate only breaks things.
- **More realistic:** families of 5 with correlated breakage (icc 0.3); 90% of baseline answers are
  acceptable; the candidate repairs 30% of the bad ones; the judge flags 5% of good answers and
  misses 20% of bad ones. These rates are assumptions. Six variants change one or two of them.
- "Drop" is the true fall in the share of acceptable answers, in percentage points.

## What the gate decides
![Simple case](../reports/gate_simulation_simple.png)
![More realistic case](../reports/gate_simulation_realistic.png)

The gate is mainly an ESCALATE machine near epsilon. In the simple case with 25 scenarios, a true
5-point drop ends in PASS 27% of the time, ESCALATE 73% and FAIL 0%. That drop is inside the allowed
10 points, so PASS is not an error there; the gate simply cannot tell 5 from 10 with 25 scenarios.
At 60 scenarios a 20-point drop gives FAIL 43% and ESCALATE 57% in the simple case, but FAIL 10%,
ESCALATE 88% and PASS 2% in the realistic one. Large drops rarely pass; they are usually sent to a
human rather than rejected automatically.

## Number of scenarios for G8
![Sample size](../reports/gate_simulation_sample_size.png)

The criterion was fixed before the run: PASS in at least 80% of runs with no drop, and in at most 5%
of runs with a true 10-point drop.

- **Simple case:** met at 75 (4.7%) and 175 (3.9%), but the values between and after are 5.1% to
  5.7%. This is a borderline result with a saw-tooth pattern, not a reliable threshold.
- **Every other setting:** no number up to 200 (the bundle limit) meets both parts.
- **More scenarios do not repair judge errors.** The judge hides 25% of any drop, because
  1 - 0.05 - 0.20 = 0.75, so a true 10-point drop looks like 7.5. The false PASS rate stays between
  12% and 15% from 25 to 200 scenarios. Without judge errors it falls from 15% to 5%.
- Even without judge errors it stays above the nominal 2.5%. A percentile bootstrap with few
  families is somewhat too narrow.

**Recommendation: 100 scenarios, in 20 families of 5, with deterministic checks wherever possible.**
This does not meet the criterion; it is the best trade-off, chosen after seeing the results.

| PASS rate, epsilon 0.10 | n = 60 | n = 100 | n = 200 |
|---|---|---|---|
| no drop, no judge errors | 76% | 83% | 96% |
| no drop, realistic judge | 60% | 72% | 92% |
| 10-point drop, no judge errors | 13% | 9% | 5% |
| 10-point drop, realistic judge | 14% | 14% | 14% |
| 20-point drop, no judge errors | 0.6% | 0.3% | 0.0% |
| 20-point drop, realistic judge | 2.2% | 0.9% | 0.4% |

If 100 is too much writing and labelling, 60 still stops large drops, but a healthy version is then
escalated in 24% to 40% of runs.

## Is epsilon = 0.10 reasonable?
Yes, keep it; no change is proposed.
- 0.05: a healthy version passes only 33% (realistic) or 56% (no judge errors) of the time at 100
  scenarios. Almost everything would go to a human.
- 0.15: a true 10-point drop passes 38% (realistic) or 26% (no judge errors) of the time at 100.

Epsilon stays a judgement about how much loss is acceptable. The simulation only shows its price.

## Known weakness: no breakage seen
If every d is 0, every resample is identical, the CI is [0, 0] and the rule says PASS, even with 5
scenarios. Zero breaks do not prove a zero break rate. The exact 95% upper limit is 52% for 5
scenarios, 13.7% for 25, 6.0% for 60 and 3.6% for 100. It drops below 10% only from 36 independent
scenarios. If all scenarios in a family behave the same, 100 scenarios in 20 families support only
16.8%. In the simple case with 25 scenarios, all false PASS results at a 10-point drop (6.6%) come
from this. Proposal for v0.5: never use fewer than 36 scenarios, and print the exact limit next to
any zero-width CI.

## Rule 3 is stricter than epsilon
Rule 3 (`max_major_regression` = 0) runs first and fails a candidate with even one extra major
failure. If half of the scenarios are of the major kind, a **healthy** candidate, which breaks about
as many answers as it repairs, fails by chance in 31% (no judge errors) to 40% (realistic) of runs at
60 scenarios, and 36% to 43% at 100. More scenarios make it worse. A candidate that behaves exactly
like the baseline is never failed when the checks make no errors.

This needs a user decision for protocol v0.5 (stage G6). Options:
1. Keep FAIL: strictest, but healthy candidates are often rejected by chance.
2. **Recommended: ESCALATE instead of FAIL** for extra major failures; critical failures still FAIL.
   Nothing extra passes, and a human looks at the cases.
3. Allow a small number of extra major failures: fewer alarms, but some real damage passes.

## Comparison with the earlier rough calculation
The coordinator's calculation (independent cases, perfect judge) gave PASS 28%, 42% and 62% for a
5-point drop at 25, 60 and 100 scenarios. The simple case here gives 27%, 44% and 62%. The small
difference at 60 fits its use of an exact binomial in place of 2,000 random resamples: a result on
the edge of the rule can fall on either side. Families and judge errors lower the last two to 32% and
36%.

## Limits
- Judge error rates, icc, baseline quality and repair rate are guesses. After G6 and G8 they can be
  compared with real values.
- Judge errors are independent here. A real judge can make the same mistake on a whole family.
- Rules 1, 2 and 4 to 6 (coverage, critical findings, inconsistency, preference) are not simulated.
