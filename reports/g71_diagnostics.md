> **EXPLORATORY (stage G7.1), computed after the G7 result was known.** Stored predictions only, no model call. The confirmatory result stays `g7_test_results.md`.
> Brackets: 95% intervals from resampling questions, not corrected for many comparisons.

# TEST: run `g7-test-primary`, 192 items, 48 questions

## Per category
Cells: right / all items (no vote = miss); then macro-F1 over items with a vote. Too few questions per category for an interval.

| Category | Questions | Human F/S/T | Gemini 3.5 Flash-Lite | GPT-4 (published, 2023) | B1_length | B2_model_strength |
|---|---|---|---|---|---|---|
| coding | 6 | 14/8/2 | 18/24; 0.545 (n=22) | 13/24; 0.525 (n=17) | 19/24; 0.596 (n=24) | 20/24; 0.581 (n=24) |
| extraction | 6 | 10/7/7 | 15/24; 0.592 (n=19) | 11/24; 0.506 (n=16) | 10/24; 0.417 (n=24) | 15/24; 0.483 (n=24) |
| humanities | 6 | 12/11/1 | 19/24; 0.549 (n=23) | 18/24; 0.558 (n=22) | 14/24; 0.434 (n=24) | 19/24; 0.538 (n=24) |
| math | 6 | 9/8/7 | 14/24; 0.733 (n=17) | 17/24; 0.893 (n=19) | 14/24; 0.491 (n=24) | 16/24; 0.518 (n=24) |
| reasoning | 6 | 5/5/14 | 10/24; 0.495 (n=19) | 10/24; 0.590 (n=17) | 9/24; 0.364 (n=24) | 8/24; 0.310 (n=24) |
| roleplay | 6 | 8/14/2 | 19/24; 0.619 (n=21) | 19/24; 0.586 (n=22) | 17/24; 0.680 (n=24) | 20/24; 0.577 (n=24) |
| stem | 6 | 7/15/2 | 17/24; 0.507 (n=23) | 17/24; 0.595 (n=20) | 18/24; 0.526 (n=24) | 19/24; 0.539 (n=24) |
| writing | 6 | 13/9/2 | 14/24; 0.542 (n=18) | 18/24; 0.557 (n=22) | 13/24; 0.492 (n=24) | 17/24; 0.484 (n=24) |

## Confusion matrix (rows = human label)

**Gemini 3.5 Flash-Lite**

| Human | FIRST | SECOND | TIE | INVALID | ORDER_DISAGREEMENT |
|---|---|---|---|---|---|
| FIRST | 64 | 5 | 1 | 0 | 8 |
| SECOND | 10 | 60 | 0 | 1 | 6 |
| TIE | 13 | 7 | 2 | 1 | 14 |

**GPT-4 (published, 2023)**

| Human | FIRST | SECOND | TIE | ORDER_DISAGREEMENT |
|---|---|---|---|---|
| FIRST | 61 | 6 | 1 | 10 |
| SECOND | 6 | 53 | 2 | 16 |
| TIE | 10 | 7 | 9 | 11 |

## TIE precision and recall
Recall is over all human ties.

| System | Precision | Recall |
|---|---|---|
| Gemini 3.5 Flash-Lite | 2/3, 0.667 [0.500, 1.000] (unreliable) | 2/37, 0.054 [0.000, 0.132] |
| Gemini 3.5 Flash-Lite, order disagreement = TIE | 16/31, 0.516 [0.310, 0.710] | 16/37, 0.432 [0.250, 0.609] |
| GPT-4 (published, 2023) | 9/12, 0.750 [0.429, 1.000] | 9/37, 0.243 [0.080, 0.415] |
| GPT-4 (published, 2023), order disagreement = TIE | 20/49, 0.408 [0.250, 0.569] | 20/37, 0.541 [0.382, 0.696] |
| B1_length | 7/31, 0.226 [0.048, 0.390] | 7/37, 0.189 [0.032, 0.381] |

## Position and order
- Same answer in both orders: 162/190, 0.853 [0.791, 0.906]
- Slot A chosen among decisions: 201/368, 0.546 [0.519, 0.576]
- Order disagreements, slot chosen in order 1/order 2: {'A/A': 17, 'A/TIE': 2, 'B/B': 3, 'B/TIE': 1, 'TIE/A': 5}

## Human-human agreement (vote pairs, items with 2+ votes)
- eligible items of this run: 78 items, 0.898 [0.846, 0.945]
- all items of these questions, no-majority items included: 544 items, 0.678 [0.636, 0.718]

## Gemini minus each other system

| Compared with | Agreement, all items | Macro-F1 | Agreement, where Gemini has a vote |
|---|---|---|---|
| GPT-4 (published, 2023) | +0.016 [-0.057, +0.089] | -0.110 [-0.204, -0.011] | +0.093 [+0.038, +0.154] (n=162) |
| B1_length | +0.062 [-0.010, +0.141] | +0.087 [-0.020, +0.196] | +0.130 [+0.051, +0.210] (n=162) |
| B2_model_strength | -0.042 [-0.094, +0.005] | +0.092 [+0.025, +0.158] | +0.025 [-0.006, +0.061] (n=162) |

## Keep only items where both orders agree
- Coverage: 162/192, 0.844 [0.781, 0.896]
- Escalation rate: 30/192, 0.156 [0.104, 0.219]
- Selective risk (wrong among kept): 36/162, 0.222 [0.148, 0.305]
- Risk of one order, no escalation: 56/190, 0.295 [0.220, 0.374]
- Risk reduction: +0.073 [+0.037, +0.111]
- Risk of B2_model_strength on the same kept items: 40/162, 0.247 [0.173, 0.329]
- Order disagreements: human labels {'SECOND': 6, 'FIRST': 8, 'TIE': 14}; order 1 right 8/28, 0.286 [0.143, 0.444]; order 2 right 9/28, 0.321 [0.160, 0.486]; TIE right 14/28, 0.500 [0.282, 0.710]

# DEV: run `g6-dev64-v2`, 64 items, 32 questions

## Per category
Cells: right / all items (no vote = miss); then macro-F1 over items with a vote. Too few questions per category for an interval.

| Category | Questions | Human F/S/T | Gemini 3.5 Flash-Lite | GPT-4 (published, 2023) | B1_length | B2_model_strength |
|---|---|---|---|---|---|---|
| coding | 4 | 4/2/2 | 4/8; 0.556 (n=5) | 4/8; 0.508 (n=6) | 3/8; 0.302 (n=8) | 6/8; 0.563 (n=8) |
| extraction | 4 | 3/5/0 | 6/8; 0.571 (n=7) | 5/8; 0.552 (n=6) | 6/8; 0.489 (n=8) | 7/8; 0.582 (n=8) |
| humanities | 4 | 2/5/1 | 5/8; 0.400 (n=8) | 5/8; 0.433 (n=7) | 6/8; 0.685 (n=8) | 5/8; 0.400 (n=8) |
| math | 4 | 1/3/4 | 3/8; 0.389 (n=7) | 1/8; 0.167 (n=3) | 6/8; 0.806 (n=8) | 4/8; 0.419 (n=8) |
| reasoning | 4 | 2/2/4 | 4/8; 0.444 (n=8) | 6/8; 0.867 (n=7) | 4/8; 0.444 (n=8) | 3/8; 0.333 (n=8) |
| roleplay | 4 | 4/4/0 | 8/8; 0.667 (n=8) | 4/8; 0.356 (n=7) | 6/8; 0.519 (n=8) | 6/8; 0.489 (n=8) |
| stem | 4 | 5/2/1 | 6/8; 0.667 (n=6) | 7/8; 0.636 (n=8) | 5/8; 0.635 (n=8) | 7/8; 0.600 (n=8) |
| writing | 4 | 4/3/1 | 5/8; 0.556 (n=6) | 4/8; 0.356 (n=7) | 3/8; 0.259 (n=8) | 6/8; 0.536 (n=8) |

## Confusion matrix (rows = human label)

**Gemini 3.5 Flash-Lite**

| Human | FIRST | SECOND | TIE | INVALID | ORDER_DISAGREEMENT |
|---|---|---|---|---|---|
| FIRST | 23 | 1 | 0 | 1 | 0 |
| SECOND | 2 | 18 | 1 | 2 | 3 |
| TIE | 5 | 5 | 0 | 0 | 3 |

**GPT-4 (published, 2023)**

| Human | FIRST | SECOND | TIE | ORDER_DISAGREEMENT |
|---|---|---|---|---|
| FIRST | 18 | 4 | 0 | 3 |
| SECOND | 5 | 15 | 2 | 4 |
| TIE | 2 | 2 | 3 | 6 |

## TIE precision and recall
Recall is over all human ties.

| System | Precision | Recall |
|---|---|---|
| Gemini 3.5 Flash-Lite | 0/1, 0.000 [0.000, 0.000] (unreliable) | 0/13, 0.000 [0.000, 0.000] |
| Gemini 3.5 Flash-Lite, order disagreement = TIE | 3/7, 0.429 [0.000, 0.778] | 3/13, 0.231 [0.000, 0.500] |
| GPT-4 (published, 2023) | 3/5, 0.600 [0.167, 1.000] | 3/13, 0.231 [0.000, 0.444] |
| GPT-4 (published, 2023), order disagreement = TIE | 9/18, 0.500 [0.273, 0.727] | 9/13, 0.692 [0.400, 0.923] |
| B1_length | 4/9, 0.444 [0.125, 0.751] | 4/13, 0.308 [0.071, 0.588] |

## Position and order
- Same answer in both orders: 55/61, 0.902 [0.823, 0.967]
- Slot A chosen among decisions: 66/121, 0.545 [0.512, 0.585]
- Order disagreements, slot chosen in order 1/order 2: {'A/A': 5, 'TIE/A': 1}

## Human-human agreement (vote pairs, items with 2+ votes)
- eligible items of this run: 34 items, 0.741 [0.632, 0.843]
- all items of these questions, no-majority items included: 416 items, 0.662 [0.614, 0.711]

## Gemini minus each other system

| Compared with | Agreement, all items | Macro-F1 | Agreement, where Gemini has a vote |
|---|---|---|---|
| GPT-4 (published, 2023) | +0.078 [-0.062, +0.219] | -0.104 [-0.252, +0.086] | +0.164 [+0.019, +0.315] (n=55) |
| B1_length | +0.031 [-0.094, +0.156] | -0.007 [-0.131, +0.138] | +0.109 [-0.000, +0.250] (n=55) |
| B2_model_strength | -0.047 [-0.156, +0.078] | +0.041 [-0.011, +0.105] | +0.055 [-0.021, +0.155] (n=55) |

## Keep only items where both orders agree
- Coverage: 55/64, 0.859 [0.781, 0.938]
- Escalation rate: 9/64, 0.141 [0.062, 0.219]
- Selective risk (wrong among kept): 14/55, 0.255 [0.145, 0.379]
- Risk of one order, no escalation: 19/61, 0.311 [0.200, 0.433]
- Risk reduction: +0.057 [+0.008, +0.116]
- Risk of B2_model_strength on the same kept items: 17/55, 0.309 [0.180, 0.450]
- Order disagreements: human labels {'SECOND': 3, 'TIE': 3}; order 1 right 1/6, 0.167 [0.000, 0.500]; order 2 right 3/6, 0.500 [0.000, 1.000]; TIE right 3/6, 0.500 [0.000, 1.000]
