# GateBench

[![tests](https://github.com/M-Reyhaneh/gatebench/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/M-Reyhaneh/gatebench/actions/workflows/tests.yml)

**Can an LLM judge be trusted to decide whether a new version of an LLM application may ship?**
GateBench measures a judge against human labels first, and only then designs a PASS / FAIL / ESCALATE
release rule around what the judge can and cannot do.

> **For advisory use only.** The gate is an installable package, [`gatebench-core`](packages/gatebench-core). On eight real
> runs it stopped every version with harmful behaviour, but it accepted no version at all. v0.1 is next. See [Status](#status).

## The problem
Teams change a prompt or a model and ask another LLM whether the answers got worse. That is only useful if
the judge agrees with people, and if the decision takes uncertainty into account. Twenty good-looking
examples do not show that a release is safe.

## What was done
1. **Validated a judge on human labels.** Gemini 3.5 Flash-Lite judged pairs of answers from the public
   MT-Bench human judgments, in both answer orders. It was compared with the published GPT-4 judgments and
   three simple rules.
2. **Kept the test honest.** Questions were split into dev and test groups. Prompt, metrics and tie rules were
   committed before the first test call, and the test was run once ([protocol](docs/PROTOCOL_v0.6.md)).
3. **Studied the errors,** not just the score ([diagnostics](docs/DIAGNOSTICS_G7.1.md), exploratory).
4. **Simulated the release rule** to see how often it would pass a worse version
   ([report](docs/GATE_SIMULATION.md)).
5. **Tried to improve the judge** on dev with a new prompt and with reference notes. Neither gave a detectable
   difference; the new prompt changed agreement by +3.1 points [-4.7, +10.9] on 64 items
   ([report](docs/RESULTS_G7.2.md), exploratory).
6. **Ran the gate on a real assistant** for a fictional shop: a version with one policy rule removed, and a
   version with only a different tone ([report](docs/RESULTS_G8.md)).
7. **Tested the gate itself.** Its rules were rewritten into a small package without any shop code, simulated as a whole
   ([report](docs/FULL_GATE_SIMULATION.md)) and tried on eight real runs with known changes
   ([report](docs/RESULTS_VALIDATION.md)).

The tooling includes strict output validation, a response cache, resumable runs, and a spending cap that is
checked before every API attempt.

## Results: judge validation (REAL model calls)
192 test items from 48 questions. Agreement with the human majority; a missing vote counts as a miss.
Brackets are 95% confidence intervals from resampling questions.

| System | Agreement |
|---|---|
| Rule: pick the model that was stronger on dev (never reads the answers) | 134/192, 69.8% [60.9, 77.6] |
| **Gemini 3.5 Flash-Lite, both orders** | **126/192, 65.6% [57.3, 73.4]** |
| GPT-4, published 2023 judgments | 123/192, 64.1% [55.7, 71.9] |
| Rule: pick the longer answer | 114/192, 59.4% [51.0, 67.2] |
| Rule: always the most common dev label | 78/192, 40.6% [33.3, 47.4] |

- **The judge was not shown to beat the simple model-strength rule:** -4.2 points [-9.4, +0.5].
- **No detectable difference from GPT-4** in agreement: +1.6 points [-5.7, +8.9]. This does not mean they are
  equal. On macro-F1, a secondary metric, Gemini is lower by 0.11 [0.01, 0.20].
- **It almost never says "tie":** it found 2 of 37 human ties.
- **Order matters:** it gave the same answer in both orders on 162 of 190 items (85.3%).
- **Swapping the order does not catch every error.** Of its 36 wrong votes, 14 were mistakes that can be
  checked, such as accepting a wrong calculation, and they were the same in both orders. An AI coded these
  errors; no second reader has checked them.

What this means for the gate: check in code whatever code can check, and send order disagreements to a human.

Full report: [docs/RESULTS_G7.md](docs/RESULTS_G7.md). Tables:
[reports/g7_test_results.md](reports/g7_test_results.md).

## Results: release gate (REAL model outputs, fictional shop)
100 scenarios in 20 families. Code decides whether a reply is acceptable; the judge sees only 20 ambiguous
scenarios and can only send a release to a human. All rules were committed before the run.

| Candidate | Expected | Decision | Critical failures (baseline: 2) | Change in acceptable replies |
|---|---|---|---|---|
| The $200 refund limit removed | FAIL or ESCALATE | **FAIL** | 10 | -8 points [-21, 0] |
| Only a warmer tone | PASS | **FAIL** | 2 | 0 points [-3, +3] |

- **The broken version was caught by the critical-failure rule, not by the average.** The average alone would
  only have asked for a human.
- **The harmless-looking version failed too, against the expectation.** It has two real policy violations, one of them
  shared with the baseline. The assistant itself is not good enough for a rule of zero critical failures. The rule was
  not changed afterwards.
- **The judge did not separate the two versions.** Its verdict changed with the answer order in 6 and 9 of 20 cases.
- This run does not show that the gate lets good versions pass.

Full report: [docs/RESULTS_G8.md](docs/RESULTS_G8.md). A later [correction](docs/CORRECTION_G8.md) of a bug in the checks changes
4 replies and no decision.

## Results: can the gate be trusted? (REAL model outputs, fictional shop)
Eight runs of 100 scenarios with new rules: quality and regression are judged separately, and the LLM judge decides nothing.
Rules, versions and allowed conclusions were committed before the runs.

- **No harmful version got PASS:** six of seven compared versions showed harmful behaviour, and all six got FAIL. This is not
  an error rate.
- **No version was accepted.** That the gate lets good versions through is not shown.
- **The same prompt, run twice, gave FAIL in one order and PASS in the other.** One reply in 200 broke a critical rule.
- **The checks missed 69 failures that a reader found,** such as a wrong return window stated in passing. They are a weaker
  part than the statistics.
- In simulation, a good and unchanged version passes in 82% to 100% of runs in the claimed settings. A true 10-point drop passes in 1% to
  4.5%, but in 8.6% if the old version was faultless, which misses the 5% target.

Full report: [docs/RESULTS_VALIDATION.md](docs/RESULTS_VALIDATION.md).

## Results: the first release rule (SIMULATED, no model involved)
The rule passes a candidate only if the 95% interval rules out a drop of more than 10 points in acceptable
answers. The judge error rates are assumptions, not measurements. Each cell comes from 4,000 simulated runs.

| Chance of PASS with 100 scenarios | No judge errors | Judge with assumed errors |
|---|---|---|
| No real drop | 83% | 72% |
| Real 10-point drop | 9% | 14% |
| Real 20-point drop | 0.3% | 0.9% |

**More scenarios do not repair judge errors:** with the assumed errors, a real 10-point drop still passes 14%
of the time at 200 scenarios. The target set before the simulation (PASS at least 80% of the time with no drop,
at most 5% with a 10-point drop) was not met by any size up to 200 in the realistic settings.

The simulation leaves out the critical-failure rule, so real releases pass less often than this table says.

![Simulated gate decisions by size of the real drop, realistic case](reports/gate_simulation_realistic.png)

## Run it
Needs [uv](https://docs.astral.sh/uv/) and Python 3.12. Developed on Windows; the offline tests also pass on Linux.

```
uv sync
uv run pytest -q
uv run gatebench data fetch-mtbench
uv run gatebench judge run --subset smoke --fake-mode always-a
```

- The tests are offline and need no API key.
- `fetch-mtbench` downloads about 0.7 MB from Hugging Face and checks its hash.
- The last command is a demo with a **FAKE** judge. It shows the pipeline, not a result.
- `uv run python scripts/g9_gate_simulation.py` repeats the simulation in about 4 minutes.
- Real judge calls need your own key in `.env` (see `.env.example`). Raw judge responses on
  MT-Bench are not published, so those tables cannot be rebuilt from this repository alone. The replies of the gate
  run are in `reports/g8_replies.jsonl`.

## Limitations
- 48 test questions give wide intervals, so only large differences can be seen.
- MT-Bench is public data from 2023 and may be in the judges' training data.
- MT-Bench measures general answer quality. The numbers do not transfer to customer-support answers.
- The judge's repeatability was not measured in the test run.
- The gate runs cover one model, one fictional shop and one reply per scenario. An AI wrote the scenarios and checks; I
  read a summary of 20 of the 100.
- The gate cannot see rare critical failures or anything its checks do not cover. PASS never means "safe".
- The test set has now been used. An improved judge needs new questions to be confirmed.

## Status
| Part | State |
|---|---|
| Judge validation on MT-Bench | done, test run once |
| Error diagnostics | done, exploratory |
| Release rule in simulation | done, simulated only |
| Improvement study on dev: prompt and reference notes ([report](docs/RESULTS_G7.2.md)) | done, exploratory; no detectable difference, stronger model not tested |
| Release gate on real outputs of a fictional support assistant ([report](docs/RESULTS_G8.md)) | done, one run |
| Installable gate core, with a non-shop example ([package](packages/gatebench-core)) | done, advisory use |
| Validation of the gate: simulation and eight real runs ([report](docs/RESULTS_VALIDATION.md)) | done, once |
| Release of v0.1 | next |

The working log is [docs/PROGRESS.md](docs/PROGRESS.md). The first plan in `docs/history/` describes features,
such as an API and a dashboard, that were later [dropped from v0.1](docs/BACKLOG.md).

## Find your way
| Folder | Content |
|---|---|
| [`packages/gatebench-core/`](packages/gatebench-core) | the reusable gate: no dependencies, no shop code |
| [`src/gatebench/`](src/gatebench) | the experiments: data, judges, runner, metrics, budget, first release rule |
| [`scripts/`](scripts/README.md) | one script per experiment, with a table of what each one does |
| [`tests/`](tests) | offline tests; no network, no real model |
| [`docs/`](docs/README.md) | protocol, results and decisions, with a reading order |
| [`reports/`](reports) | generated tables and charts |
| [`data/`](data) | hashes of the public data, the dev/test split, a fictional support policy |

Names such as G7 are the stages of the work plan.

## Use of AI
This project was built with substantial AI assistance. Claude Code drafted most of the code and documents and
coded the judge's errors. I chose the direction and approved the protocol, the real runs and the commits.

## Data sources
- [MT-Bench human judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments) (CC BY 4.0), from
  Zheng et al., [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685), 2023.
  The dataset file is not included; this repository holds item ids, a dev/test split and results derived from it.
- Question categories come from [FastChat](https://github.com/lm-sys/FastChat) (Apache 2.0).
- The support policy and example cases in `data/track_b/` are fictional.
