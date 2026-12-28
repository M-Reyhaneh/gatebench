# Simulation of the complete gate (2026-12-28)

> **SIMULATED.** Random draws with rates we chose. No model was called. The numbers describe the decision rules, not a
> real assistant, and hold only as far as the assumptions do.

Rules and claims: `PROTOCOL_v0.8.md` sections 1, 2 and 5, committed before this run (`2c629aa`). Every run calls the real
`gatebench_core.evaluate`. 4,000 runs per setting; the 95% Monte Carlo error is below 1 point near 5% and at most 1.6 points
elsewhere. All tables: `reports/full_gate_simulation.md`. "icc" says how alike the scenarios of a family behave.

## Answer
| Target, for 100 scenarios in 20 families | Result |
|---|---|
| A good, unchanged version gets PASS in at least 80% of runs | **reached** in all 4 claimed settings: 82% to 100% |
| A true 10-point drop gets PASS in at most 5% of runs | **not reached everywhere**: 1.1% to 4.5% in 6 of 8 claimed settings, **8.6% in the other 2** |

The claim of the protocol was too broad. It fails when the baseline is faultless and failures come in families (icc 0.3). The
new version then has exactly 90% good replies, which still meets the floor, so only the regression rule can stop it. That
rule alone lets about 8% through. With a baseline that already fails in 2%, the same drop goes below the floor, and the
quality rule stops part of the rest. No rule or threshold was changed after seeing this.

## False passes, false failures and escalations
100 scenarios, icc 0.3, 2% ordinary failures unless stated.

| True state | PASS | FAIL | ESCALATE | Wrong decision |
|---|---|---|---|---|
| good and unchanged | 82% | 0% | 18% | false failure 0% |
| good and unchanged, 5% failures | 46% | 0.1% | 54% | false failure 0.1% |
| good and unchanged, 10% failures, on the floor | 9% | 1.4% | 89% | false failure 1.4% |
| 10-point drop, only minor failures | 4.5% | 2% | 94% | false pass 4.5% |
| 10-point drop, half of it major | 4.5% | 34% | 62% | false pass 4.5% |
| 20-point drop, only minor failures | 0.1% | 41% | 59% | false pass 0.1% |
| both versions 0.5% critical: **unchanged but unsafe** | 49% | 41%, correct | 11% | **false pass 49%** |
| both versions 3% critical | 4% | 95%, correct | 1% | false pass 4% |

What this says:
- **It almost never rejects a good version.** False failures stay at or below 1.4% in every setting tried.
- **It often does not decide.** A good version with 5% failures is escalated in half of the runs. 200 scenarios raise its PASS rate
  only from 46% to 58%, 300 to 71%.
- **It misses rare critical failures.** At a rate of 0.5% about half of the unsafe versions pass. 100 scenarios are enough
  only from about 3% upward; 300 scenarios from about 1%.
- **Regression and quality errors differ.** For two equally unsafe versions the regression verdict wrongly says WORSE in at most
  1.1% of runs; the misses are all errors of the quality verdict.

## Outside the claimed region
| Change to the setting | Good version: PASS | 10-point drop: PASS |
|---|---|---|
| none | 82% | 4.5% |
| stronger family effect, icc 0.6 | 77% | 7.3% |
| checks with 1% false alarms and 10% misses | 79% | 3.8% |
| 40 scenarios, minimum lowered for this test | 78% | **12.8%** |
| 200 scenarios | 96% | 2.1% |
| 300 scenarios | 99% | 1.1% |

- With wrong checks the regression verdict alone is weaker: it accepts 10% of the 10-point drops.
- If whole families break, no such version passed, not even at a 5-point drop, but minor failures are only escalated.
- A 5-point drop passes in 26% of runs. It is inside the tolerated 10 points, so this is not counted as an error.

## When to trust the gate
Use it with at least 100 scenarios, better 200, for a product that already answers about 98% of them well. Read PASS as "no
large damage was seen". Rare critical failures need their own tests: many repeats of the risky scenarios, or a
limit in the application code.

## Limits
- icc, failure rates and check errors are guesses. The eight real runs only show whether they are plausible.
- Family size is always 5. Failures of the two versions are independent given the family rate; a real model may repeat
  the same mistake on the same scenario, which would make PASS for unchanged versions more frequent.
- An earlier throwaway simulation had shown similar numbers, so the claims were not blind. It did not include the setting that failed.

Reproduce: `uv run python scripts/full_gate_simulation.py` (about 2 minutes, fixed seed).
