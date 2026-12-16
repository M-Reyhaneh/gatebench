# Track A deterministic baselines: dev only

Dev only; test questions are sealed. Primary estimate = leave-one-question-out (LOQO) predictions: each dev question is predicted with parameters fitted on the other dev questions. In-sample numbers are optimistic and shown for reference only. Deterministic baselines: no model calls, no cache, coverage 100% by construction.

- Data: `lmsys/mt_bench_human_judgments` sha256 `4877bc46a409…`; split manifest sha256 `b4c8d237934e…`; protocol v0.2
- Dev pool: 641 eligible items, 32 questions; labels {'FIRST': 267, 'SECOND': 237, 'TIE': 137}
- dev_eval subset (the judge's dev set): 64 items; labels {'FIRST': 25, 'SECOND': 26, 'TIE': 13}
- 95% CIs: question-cluster bootstrap, 2000 resamples, seed 20261203

| Baseline | Scope | Agreement [95% CI] | Kappa [95% CI] | Macro-F1 [95% CI] | Agreement w/o ties | Vote-level | Zeroed F1 classes |
|---|---|---|---|---|---|---|---|
| B0_dev_majority | dev_pool_loqo | 0.416 (267/641) [0.371, 0.461] | 0.000 [0.000, 0.000] | 0.196 [0.180, 0.210] | 0.530 (267/504) | 0.405 (259.533/641) | SECOND, TIE |
| B0_dev_majority | dev_eval_loqo | 0.391 (25/64) [0.281, 0.516] | 0.000 [0.000, 0.000] | 0.187 [0.146, 0.227] | 0.490 (25/51) | 0.359 (23/64) | SECOND, TIE |
| B0_dev_majority | dev_pool_in_sample | 0.416 (267/641) [0.371, 0.461] | 0.000 [0.000, 0.000] | 0.196 [0.180, 0.210] | 0.530 (267/504) | 0.405 (259.533/641) | SECOND, TIE |
| B1_length | dev_pool_loqo | 0.549 (352/641) [0.486, 0.606] | 0.297 [0.209, 0.382] | 0.515 [0.460, 0.565] | 0.698 (308/441) | 0.536 (343.7/641) | - |
| B1_length | dev_eval_loqo | 0.609 (39/64) [0.469, 0.734] | 0.377 [0.174, 0.561] | 0.557 [0.416, 0.676] | 0.761 (35/46) | 0.580 (37.1333/64) | - |
| B1_length | dev_pool_in_sample | 0.554 (355/641) [0.490, 0.612] | 0.306 [0.215, 0.394] | 0.523 [0.465, 0.576] | 0.700 (308/440) | 0.541 (346.7/641) | - |
| B2_model_strength | dev_pool_loqo | 0.641 (411/641) [0.588, 0.688] | 0.408 [0.334, 0.474] | 0.479 [0.445, 0.506] | 0.816 (411/504) | 0.633 (405.633/641) | TIE |
| B2_model_strength | dev_eval_loqo | 0.688 (44/64) [0.562, 0.797] | 0.480 [0.300, 0.648] | 0.510 [0.428, 0.576] | 0.863 (44/51) | 0.641 (41.05/64) | TIE |
| B2_model_strength | dev_pool_in_sample | 0.654 (419/641) [0.599, 0.703] | 0.428 [0.351, 0.497] | 0.488 [0.453, 0.516] | 0.831 (419/504) | 0.643 (412.3/641) | TIE |

## Fitted parameters (full dev pool; frozen for later test application)

- **B0_dev_majority**: `{'label': 'FIRST', 'counts': {'FIRST': 267, 'SECOND': 237, 'TIE': 137}}`
- **B1_length**: `{'ratio': 1.2, 'train_macro_f1': 0.522587}`
- **B2_model_strength**: `{'strength': {'alpaca-13b': 0.270833, 'claude-v1': 0.660377, 'gpt-3.5-turbo': 0.655319, 'gpt-4': 0.754505, 'llama-13b': 0.146288, 'vicuna-13b-v1.2': 0.489583}, 'games': {'alpaca-13b': 192, 'claude-v1': 212, 'gpt-3.5-turbo': 235, 'gpt-4': 222, 'llama-13b': 229, 'vicuna-13b-v1.2': 192}}`

## Confusion matrices (dev pool, LOQO; rows = human, cols = prediction)

- B0_dev_majority ['FIRST', 'SECOND', 'TIE']: [[267, 0, 0], [237, 0, 0], [137, 0, 0]]
- B1_length ['FIRST', 'SECOND', 'TIE']: [[135, 99, 33], [34, 173, 30], [33, 60, 44]]
- B2_model_strength ['FIRST', 'SECOND', 'TIE']: [[212, 55, 0], [38, 199, 0], [74, 63, 0]]

## Reading notes

- Raw human-human pairwise agreement on multi-vote items (whole dataset) is 0.655.
  It is a descriptive ceiling and is not directly comparable (different population).
- B2 uses model identity, which is shared between dev and test (same 6 models). It
  measures how much signal is available without reading the answers.
- These are deterministic baselines, not LLM results.
