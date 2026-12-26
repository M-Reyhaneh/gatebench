# Track A test results (stage G7)

> **REAL RUN, test, run once.** 192 items from 48 questions. Brackets are 95% intervals from resampling questions.
> Rules: `docs/PROTOCOL_v0.6.md`. Agreement counts a missing vote as a miss.

## Agreement with the human majority
| System | Agreement | If order disagreement = TIE | Items with a vote | Kappa (with a vote) | Macro-F1 (with a vote) |
|---|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | 126/192, 0.656 [0.573, 0.734] | 140/192, 0.729 [0.656, 0.797] | 162 | 0.612 [0.486, 0.731] | 0.607 [0.534, 0.681] |
| GPT-4 (published, 2023) | 123/192, 0.641 [0.557, 0.719] | 134/192, 0.698 [0.625, 0.771] | 155 | 0.657 [0.547, 0.755] | 0.717 [0.612, 0.800] |
| Gemini, one order only | 134/192, 0.698 [0.620, 0.771] | 134/192, 0.698 [0.620, 0.771] | 190 | 0.511 [0.400, 0.622] | 0.577 [0.510, 0.643] |
| B0_dev_majority | 78/192, 0.406 [0.333, 0.474] | 78/192, 0.406 [0.333, 0.474] | 192 | 0.000 [0.000, 0.000] | 0.193 [0.167, 0.214] |
| B1_length | 114/192, 0.594 [0.510, 0.672] | 114/192, 0.594 [0.510, 0.672] | 192 | 0.356 [0.232, 0.472] | 0.519 [0.438, 0.591] |
| B2_model_strength | 134/192, 0.698 [0.609, 0.776] | 134/192, 0.698 [0.609, 0.776] | 192 | 0.493 [0.381, 0.608] | 0.515 [0.466, 0.557] |

## Gemini minus each other system, same items
| Compared with | Primary | Order disagreement = TIE | Without ties | Macro-F1 (primary) | Conclusion (primary) | Same under all 3 rules |
|---|---|---|---|---|---|---|
| GPT-4 (published, 2023) | +0.016 [-0.057, +0.089] | +0.031 [-0.047, +0.109] | +0.059 [-0.014, +0.138] | -0.110 [-0.204, -0.011] | no detectable difference | yes |
| Gemini, one order only | -0.042 [-0.068, -0.016] | +0.031 [-0.010, +0.078] | -0.040 [-0.070, -0.013] | +0.029 [-0.024, +0.077] | lower | NO |
| B0_dev_majority | +0.250 [+0.161, +0.333] | +0.323 [+0.240, +0.406] | +0.305 [+0.203, +0.403] | +0.414 [+0.337, +0.489] | higher | yes |
| B1_length | +0.062 [-0.010, +0.141] | +0.135 [+0.052, +0.224] | +0.031 [-0.061, +0.122] | +0.087 [-0.020, +0.196] | no detectable difference | NO |
| B2_model_strength | -0.042 [-0.094, +0.005] | +0.031 [-0.042, +0.104] | -0.058 [-0.127, +0.000] | +0.092 [+0.025, +0.158] | no detectable difference | yes |
| GPT-4, no math/reasoning/coding | +0.008 [-0.067, +0.092] | +0.000 [-0.083, +0.100] | +0.009 [-0.074, +0.106] | -0.002 [-0.044, +0.040] | no detectable difference | yes |

## Position bias (Gemini)
- Same answer in both orders: 162/190, 0.853 [0.791, 0.906]
- Answer in slot A chosen (0.5 = no bias): 201/368, 0.546 [0.519, 0.576]

## Judge against one human vote (items with 2+ votes and a judge vote)
Items without a human majority are not in the set, which raises human-human agreement.

| Judge | Items | Judge-human | Human-human | Difference | Kappa: judge, human, difference |
|---|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | 69 | 0.829 [0.735, 0.912] | 0.912 [0.858, 0.958] | -0.083 [-0.169, -0.009] | 0.705, 0.855, -0.151 [-0.290, -0.021] |
| GPT-4 (published, 2023) | 63 | 0.846 [0.749, 0.921] | 0.916 [0.858, 0.966] | -0.071 [-0.164, +0.005] | 0.740, 0.865, -0.125 [-0.276, +0.003] |

## Win rate of a model family, judge minus humans
| Judge | Family | Items | Judge | Humans | Gap |
|---|---|---|---|---|---|
| Gemini 3.5 Flash-Lite | gpt-* | 98 | 0.821 | 0.760 | +0.061 [-0.019, +0.144] |
| GPT-4 (published, 2023) | gpt-* | 95 | 0.837 | 0.774 | +0.063 [-0.006, +0.134] |
| Gemini 3.5 Flash-Lite | claude-v1 | 62 | 0.839 | 0.766 | +0.073 [-0.019, +0.161] |
| GPT-4 (published, 2023) | claude-v1 | 55 | 0.827 | 0.782 | +0.045 [-0.046, +0.148] |

## Longer answer preferred (both sides chose a winner)
- Gemini 3.5 Flash-Lite: judge 107/138, humans 108/138
- GPT-4 (published, 2023): judge 98/125, humans 96/125

## Labels, turns and per-class scores
- Humans: {'TIE': 37, 'SECOND': 77, 'FIRST': 78}
- Gemini 3.5 Flash-Lite: {'FIRST': 87, 'None': 30, 'SECOND': 72, 'TIE': 3}; right per turn (with a vote) {'1': '62/83', '2': '64/79'}; F1 {'FIRST': 0.8153, 'SECOND': 0.8451, 'TIE': 0.16}
- GPT-4 (published, 2023): {'None': 37, 'FIRST': 77, 'SECOND': 66, 'TIE': 12}; right per turn (with a vote) {'1': '59/78', '2': '64/77'}; F1 {'FIRST': 0.8414, 'SECOND': 0.8346, 'TIE': 0.4737}
- Gemini, one order only: {'FIRST': 106, 'SECOND': 76, 'TIE': 8, 'None': 2}; right per turn (with a vote) {'1': '63/96', '2': '71/94'}; F1 {'FIRST': 0.7609, 'SECOND': 0.7895, 'TIE': 0.1818}
- B0_dev_majority: {'FIRST': 192}; right per turn (with a vote) {'1': '40/96', '2': '38/96'}; F1 {'FIRST': 0.5778, 'SECOND': 0.0, 'TIE': 0.0}
- B1_length: {'TIE': 31, 'FIRST': 75, 'SECOND': 86}; right per turn (with a vote) {'1': '53/96', '2': '61/96'}; F1 {'FIRST': 0.6405, 'SECOND': 0.7117, 'TIE': 0.2059}
- B2_model_strength: {'FIRST': 101, 'SECOND': 91}; right per turn (with a vote) {'1': '65/96', '2': '69/96'}; F1 {'FIRST': 0.7821, 'SECOND': 0.7619, 'TIE': 0.0}

## Run and cost
- Run `g7-test-primary`: 401 provider attempts, outcomes {'OK': 382, 'INVALID_OUTPUT': 2}, 0 calls without an answer.
- Gemini gave different answers in the two orders on 28 items.
- Billed $0 (free tier). Tokens of answered calls: 414940 in, 108899 out. Median latency 1430 ms.
- Repeatability was not measured.
