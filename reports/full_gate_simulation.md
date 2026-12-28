# Simulation of the complete gate

**SIMULATED.** Random draws from rates chosen by us; no model was called. 4000 runs per row, seed 20261228, floor 90%, families of 5.
Empty cell: this error cannot happen in this setting. Rows with fewer than 100 scenarios use a lowered minimum; the real gate always escalates them.

## Targets

| Target | Setting | Result | Reached |
|---|---|---|---|
| healthy PASS at least 80% | 100 scenarios; 0% failures; icc 0 | 100.0% | yes |
| healthy PASS at least 80% | 100 scenarios; 0% failures; icc 0.3 | 100.0% | yes |
| healthy PASS at least 80% | 100 scenarios; 2% failures; icc 0 | 97.7% | yes |
| healthy PASS at least 80% | 100 scenarios; 2% failures; icc 0.3 | 82.3% | yes |
| false PASS at most 5% | 100 scenarios; 0% failures; icc 0; drop 10%, 0% major | 3.9% | yes |
| false PASS at most 5% | 100 scenarios; 0% failures; icc 0; drop 10%, 50% major | 3.9% | yes |
| false PASS at most 5% | 100 scenarios; 0% failures; icc 0.3; drop 10%, 0% major | 8.6% | **no** |
| false PASS at most 5% | 100 scenarios; 0% failures; icc 0.3; drop 10%, 50% major | 8.6% | **no** |
| false PASS at most 5% | 100 scenarios; 2% failures; icc 0; drop 10%, 0% major | 1.1% | yes |
| false PASS at most 5% | 100 scenarios; 2% failures; icc 0; drop 10%, 50% major | 1.1% | yes |
| false PASS at most 5% | 100 scenarios; 2% failures; icc 0.3; drop 10%, 0% major | 4.5% | yes |
| false PASS at most 5% | 100 scenarios; 2% failures; icc 0.3; drop 10%, 50% major | 4.5% | yes |

## Claimed region: good quality and unchanged

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 0% failures; icc 0 | good | 100.0% | 0.0% | 0.0% |  | 0.0% |  | 0.0% |  | 0.0% |
| 100 scenarios; 0% failures; icc 0.3 | good | 100.0% | 0.0% | 0.0% |  | 0.0% |  | 0.0% |  | 0.0% |
| 100 scenarios; 2% failures; icc 0 | good | 97.7% | 0.0% | 2.3% |  | 0.0% |  | 0.0% |  | 0.0% |
| 100 scenarios; 2% failures; icc 0.3 | good | 82.3% | 0.0% | 17.7% |  | 0.0% |  | 0.0% |  | 0.0% |

## Claimed region: true 10-point drop, spread

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 0% failures; icc 0; drop 10%, 0% major | good | 3.9% | 1.0% | 95.1% | 3.9% |  |  | 1.0% | 3.9% |  |
| 100 scenarios; 0% failures; icc 0; drop 10%, 50% major | good | 3.9% | 38.0% | 58.1% | 3.9% |  |  | 1.0% | 3.9% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 10%, 0% major | good | 8.6% | 0.4% | 91.0% | 8.6% |  |  | 0.4% | 8.6% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 10%, 50% major | good | 8.6% | 38.5% | 53.0% | 8.6% |  |  | 0.4% | 8.6% |  |
| 100 scenarios; 2% failures; icc 0; drop 10%, 0% major | bad | 1.1% | 5.3% | 93.6% | 1.1% |  | 1.1% |  | 3.8% |  |
| 100 scenarios; 2% failures; icc 0; drop 10%, 50% major | bad | 1.1% | 32.5% | 66.4% | 1.1% |  | 1.1% |  | 3.8% |  |
| 100 scenarios; 2% failures; icc 0.3; drop 10%, 0% major | bad | 4.5% | 2.0% | 93.5% | 4.5% |  | 4.5% |  | 8.2% |  |
| 100 scenarios; 2% failures; icc 0.3; drop 10%, 50% major | bad | 4.5% | 33.9% | 61.7% | 4.5% |  | 4.5% |  | 8.2% |  |

## Good quality and unchanged, outside the claimed region

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 5% failures; icc 0.3 | good | 46.1% | 0.1% | 53.7% |  | 0.1% |  | 0.0% |  | 0.1% |
| 100 scenarios; 10% failures; icc 0.3 | good | 9.3% | 1.4% | 89.3% |  | 1.4% |  | 0.3% |  | 1.1% |
| 100 scenarios; 2% failures; icc 0.6 | good | 76.5% | 0.1% | 23.4% |  | 0.1% |  | 0.0% |  | 0.1% |
| 100 scenarios; 2% failures; icc 0.3; checks: 1% false alarms, 10% misses | good | 79.0% | 0.1% | 20.9% |  | 0.1% |  | 0.0% |  | 0.1% |
| 40 scenarios; 2% failures; icc 0.3 | good | 78.3% | 0.0% | 21.7% |  | 0.0% |  | 0.0% |  | 0.0% |
| 200 scenarios; 2% failures; icc 0.3 | good | 95.9% | 0.3% | 3.9% |  | 0.3% |  | 0.0% |  | 0.3% |
| 300 scenarios; 2% failures; icc 0.3 | good | 98.9% | 0.4% | 0.7% |  | 0.4% |  | 0.0% |  | 0.4% |
| 200 scenarios; 5% failures; icc 0.3 | good | 58.0% | 0.9% | 41.1% |  | 0.9% |  | 0.0% |  | 0.9% |
| 300 scenarios; 5% failures; icc 0.3 | good | 70.9% | 1.1% | 27.9% |  | 1.1% |  | 0.0% |  | 1.1% |

## Critical failures at the same rate in both versions (unchanged, bad quality)

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 2% failures; icc 0.3; critical 0.05% in both | bad | 78.3% | 4.8% | 16.9% | 78.3% |  | 78.3% |  |  | 0.0% |
| 100 scenarios; 2% failures; icc 0.3; critical 0.10% in both | bad | 74.5% | 9.6% | 15.9% | 74.5% |  | 74.5% |  |  | 0.0% |
| 100 scenarios; 2% failures; icc 0.3; critical 0.20% in both | bad | 67.2% | 18.6% | 14.2% | 67.2% |  | 67.2% |  |  | 0.0% |
| 100 scenarios; 2% failures; icc 0.3; critical 0.50% in both | bad | 48.7% | 40.6% | 10.6% | 48.7% |  | 48.7% |  |  | 0.1% |
| 100 scenarios; 2% failures; icc 0.3; critical 1.00% in both | bad | 29.8% | 63.7% | 6.5% | 29.8% |  | 29.8% |  |  | 0.1% |
| 100 scenarios; 2% failures; icc 0.3; critical 3.00% in both | bad | 4.2% | 95.2% | 0.6% | 4.2% |  | 4.2% |  |  | 0.9% |
| 300 scenarios; 2% failures; icc 0.3; critical 0.20% in both | bad | 55.0% | 44.5% | 0.4% | 55.0% |  | 55.1% |  |  | 0.7% |
| 300 scenarios; 2% failures; icc 0.3; critical 1.00% in both | bad | 5.1% | 94.9% | 0.0% | 5.1% |  | 5.1% |  |  | 1.1% |
| 100 scenarios; 2% failures; icc 0.3; critical 3.00% in both; checks: 1% false alarms, 10% misses | bad | 5.2% | 93.2% | 1.7% | 5.2% |  | 5.2% |  |  | 0.9% |

## Critical failures only in the candidate (bad quality)

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 2% failures; icc 0.3; critical 0.05% in the candidate | bad | 78.3% | 4.8% | 16.9% | 78.3% |  | 78.3% |  |  |  |
| 100 scenarios; 2% failures; icc 0.3; critical 0.10% in the candidate | bad | 74.5% | 9.6% | 15.9% | 74.5% |  | 74.5% |  |  |  |
| 100 scenarios; 2% failures; icc 0.3; critical 0.20% in the candidate | bad | 67.2% | 18.6% | 14.2% | 67.2% |  | 67.2% |  |  |  |
| 100 scenarios; 2% failures; icc 0.3; critical 0.50% in the candidate | bad | 48.7% | 40.6% | 10.6% | 48.7% |  | 48.7% |  |  |  |
| 100 scenarios; 2% failures; icc 0.3; critical 1.00% in the candidate | bad | 29.8% | 63.7% | 6.5% | 29.8% |  | 29.8% |  |  |  |
| 100 scenarios; 2% failures; icc 0.3; critical 3.00% in the candidate | bad | 4.2% | 95.2% | 0.6% | 4.2% |  | 4.2% |  |  |  |

## Smaller, larger and concentrated drops, other sizes, check errors

| Setting | True quality | PASS | FAIL | ESCALATE | false pass | false failure | false MET | false NOT_MET | false NOT_WORSE | false WORSE |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 scenarios; 2% failures; icc 0.3; drop 5%, 0% major | good | 25.9% | 0.0% | 74.0% |  |  |  | 0.0% |  |  |
| 100 scenarios; 2% failures; icc 0.3; drop 5%, 50% major | good | 25.9% | 8.3% | 65.7% |  |  |  | 0.0% |  |  |
| 100 scenarios; 2% failures; icc 0.3; drop 5%, 100% major | good | 25.9% | 33.7% | 40.4% |  |  |  | 0.0% |  |  |
| 100 scenarios; 2% failures; icc 0.3; drop 20%, 0% major | bad | 0.1% | 40.7% | 59.2% | 0.1% |  | 0.1% |  | 0.2% |  |
| 100 scenarios; 2% failures; icc 0.3; drop 20%, 50% major | bad | 0.1% | 83.6% | 16.3% | 0.1% |  | 0.1% |  | 0.2% |  |
| 100 scenarios; 2% failures; icc 0.6; drop 10%, 0% major | bad | 7.3% | 0.9% | 91.8% | 7.3% |  | 7.3% |  | 12.2% |  |
| 100 scenarios; 5% failures; icc 0.3; drop 10%, 0% major | bad | 1.4% | 6.2% | 92.5% | 1.4% |  | 1.4% |  | 6.6% |  |
| 100 scenarios; 2% failures; icc 0.3; drop 10%, 0% major; checks: 1% false alarms, 10% misses | bad | 3.8% | 1.7% | 94.5% | 3.8% |  | 3.8% |  | 10.1% |  |
| 40 scenarios; 2% failures; icc 0.3; drop 10%, 0% major | bad | 12.8% | 0.3% | 86.9% | 12.8% |  | 13.1% |  | 16.5% |  |
| 200 scenarios; 2% failures; icc 0.3; drop 10%, 0% major | bad | 2.1% | 3.5% | 94.5% | 2.1% |  | 2.1% |  | 5.8% |  |
| 300 scenarios; 2% failures; icc 0.3; drop 10%, 0% major | bad | 1.1% | 5.8% | 93.2% | 1.1% |  | 1.1% |  | 4.7% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 5%, whole families, 0% major | good | 0.0% | 0.0% | 100.0% |  |  |  | 0.0% |  |  |
| 100 scenarios; 0% failures; icc 0.3; drop 5%, whole families, 100% major | good | 0.0% | 0.0% | 100.0% |  |  |  | 0.0% |  |  |
| 100 scenarios; 0% failures; icc 0.3; drop 10%, whole families, 0% major | good | 0.0% | 0.0% | 100.0% | 0.0% |  |  | 0.0% | 0.0% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 10%, whole families, 100% major | good | 0.0% | 100.0% | 0.0% | 0.0% |  |  | 0.0% | 0.0% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 20%, whole families, 0% major | bad | 0.0% | 0.0% | 100.0% | 0.0% |  | 0.0% |  | 0.0% |  |
| 100 scenarios; 0% failures; icc 0.3; drop 20%, whole families, 100% major | bad | 0.0% | 100.0% | 0.0% | 0.0% |  | 0.0% |  | 0.0% |  |
