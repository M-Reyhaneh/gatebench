# G6: prompt versions on `dev_eval`

> REAL runs, dev only (64 items, 32 questions). Agreement with the human majority;
> no vote and invalid output count as a miss. Small sample: differences are noisy.

| System | Valid outputs | Agreement (primary) | Read half | Unread half | Sensitivity 1 | No vote | Same answer in both orders | Slot A chosen |
|---|---|---|---|---|---|---|---|---|
| mtbench-pairwise-v2 | 124/128 | 41/64 (0.641) | 19/32 (0.594) | 22/32 (0.688) | 44/64 | 9 | 55/61 (0.902) | 66/121 (0.545) |
| mtbench-pairwise-v3 | 126/128 | 39/64 (0.609) | 19/32 (0.594) | 20/32 (0.625) | 43/64 | 12 | 52/62 (0.839) | 67/120 (0.558) |
| published GPT-4 | - | 36/64 (0.562) | 17/32 (0.531) | 19/32 (0.594) | 42/64 | 13 | - | - |

Baselines on the same items: longer answer 39/64, model strength 44/64.

Second minus first version: -0.031, 95% question-cluster CI [-0.094, +0.031]; 1 items gained, 3 lost.

- mtbench-pairwise-v2: labels {'FIRST': 30, 'None': 9, 'SECOND': 24, 'TIE': 1}; kappa on covered 0.570

- mtbench-pairwise-v3: labels {'FIRST': 30, 'None': 12, 'SECOND': 20, 'TIE': 2}; kappa on covered 0.574

- published GPT-4: labels {'SECOND': 21, 'FIRST': 25, 'None': 13, 'TIE': 5}; kappa on covered 0.508

Human labels: {'FIRST': 25, 'SECOND': 26, 'TIE': 13}.
