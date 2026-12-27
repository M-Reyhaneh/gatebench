# G7.2: prompt and reference experiments on dev

> **REAL RUNS, dev only, EXPLORATORY. The primary benchmark stays the G7 test result.** A missing vote counts as a miss. Brackets: 95% intervals from resampling questions.
> E3 and E4 (stronger model) are not part of this report.
> No human checked the reference notes of E2.

## Arms
Arms have different items: compare them only in the next table.

| Arm | Items | Agreement | If order disagreement = TIE | Macro-F1 | Kappa | TIE recall | Coverage | Same answer in both orders | Slot A | Invalid | Median latency |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E0 | 64 | 41/64, 0.641 [0.516, 0.766] | 44/64, 0.688 [0.562, 0.797] | 0.551 | 0.570 | 0/13, 0.000 [0.000, 0.000] | 55/64 | 55/61, 0.902 [0.823, 0.967] | 66/121, 0.545 [0.512, 0.585] | 4/128 | 1733 ms |
| E0r | 20 | 12/20, 0.600 [0.400, 0.789] | 13/20, 0.650 [0.474, 0.842] | 0.516 | 0.494 | 0/4, 0.000 [0.000, 0.000] | 17/20 | 17/19, 0.895 [0.750, 1.000] | 20/37, 0.541 [0.500, 0.600] | 2/40 | 1870 ms |
| E1 | 64 | 43/64, 0.672 [0.562, 0.766] | 46/64, 0.719 [0.609, 0.812] | 0.679 | 0.657 | 2/13, 0.154 [0.000, 0.333] | 54/64 | 54/61, 0.885 [0.806, 0.952] | 64/117, 0.547 [0.505, 0.591] | 4/128 | 2332 ms |
| E2 | 25 | 14/25, 0.560 [0.391, 0.739] | 21/25, 0.840 [0.708, 0.960] | 0.822 | 0.785 | 1/9, 0.111 [0.000, 0.364] | 16/25 | 16/23, 0.696 [0.545, 0.850] | 24/41, 0.585 [0.488, 0.676] | 2/50 | 3002 ms |

## Paired comparisons on the same items

| Comparison | Isolates | Items | Right (new, old) | Improved | Regressed | Final labels changed | Agreement | Macro-F1 | Conclusion |
|---|---|---|---|---|---|---|---|---|---|
| E1 - E0 | prompt | 64 | 43, 41 | 4 | 2 | 10 | +0.031 [-0.047, +0.109] | +0.128 [-0.002, +0.241] | no detectable difference |
| E2 - E1 | reference note | 25 | 14, 14 | 2 | 2 | 8 | +0.000 [-0.148, +0.167] | +0.152 [-0.100, +0.361] | no detectable difference |
| E0r - E0 | noise: the same setup twice | 20 | 12, 10 | 2 | 0 | 3 | +0.100 [+0.000, +0.238] | +0.043 [+0.000, +0.127] | no detectable difference |

## What happens to the errors (new, old)
The wrong-vote counts were added after the results were seen.

| Comparison | Items with a vote | Wrong votes | Agreement if order disagreement = TIE |
|---|---|---|---|
| E1 - E0 | 54, 55 | 11, 14 | +0.031 [-0.062, +0.125] |
| E2 - E1 | 16, 20 | 2, 6 | +0.200 [+0.077, +0.346] |
| E0r - E0 | 17, 16 | 5, 6 | +0.150 [+0.000, +0.316] |

## Calls

- E0: run `g6-dev64-v2`, 160 attempts in the whole run; 149530 tokens in, 37155 out for the items above.
- E0r: run `g72-e0r`, 46 attempts in the whole run; 56254 tokens in, 12209 out for the items above.
- E1: run `g72-e1`, 154 attempts in the whole run; 171546 tokens in, 37459 out for the items above.
- E2: run `g72-e2`, 56 attempts in the whole run; 64184 tokens in, 14691 out for the items above.
- Billed $0 (free tier).
