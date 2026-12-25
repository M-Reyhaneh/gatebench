# Track A: Judge Validation Protocol (MT-Bench human judgments)

- Version: 0.3 (approved, not yet frozen), 2026-12-03. v0.3 adds metric 13 (paired comparison).
- **Amended by `docs/PROTOCOL_v0.4.md` (2026-12-25), which wins where the two differ** (judges,
  call cap, ties, invalid output, single-vote comparison, self-preference, Track B rule).
- **Then amended by `docs/PROTOCOL_v0.5.md` (2026-12-25)**, which wins over both: published GPT-4
  judgments as second judge, 384 test calls, frozen prompt.
- **`docs/PROTOCOL_v0.6.md` (2026-12-25)** adds the details v0.5 left open.
- Owner of decisions: the user. Claude drafts and implements.
- Each decision is marked **Approved** (with date) or **Proposed** (pending approval).
- This protocol must be fully approved and frozen (section 10) before any test-split judge call.
  Changes after freezing require a new version and a recorded reason.

Track B (operational release evaluation) has its own contract: `docs/OPERATIONAL_CONTRACT.md` (P3-0.7).
MT-Bench agreement does **not** establish judge reliability for customer-support release decisions.

## 1. Data sources and provenance

| Source | Pin | License | Use |
|---|---|---|---|
| `lmsys/mt_bench_human_judgments`, split `human` | revision `f7d2896d…`, file sha256 `4877bc46…` (`data/manifests/mtbench_human.json`) | CC-BY-4.0 | Ground truth |
| FastChat `mt_bench/question.jsonl` | commit `b494d0c6…`, sha256 `119565ad…` (`data/manifests/mtbench_categories.json`) | Apache-2.0 | Question→category mapping only |

- Excluded from ground truth: the `gpt4_pair` split (a second judge since v0.5), all GPT-4 judgments, and FastChat's GPT-4 reference answers. Model-generated judgments never enter ground truth.
- Verified on 2026-12-03: 3,355 rows; 80 questions (ids 81–160); 8 categories × 10 contiguous ids. All 80 question texts match the dataset's user turns exactly. Answer text is identical for every (question, model). Full profile: `reports/mtbench_profile.md`.

## 2. Units and labels

- **D1 (Approved 2026-12-03): canonical item.**
  - An item is (question_id, model pair sorted alphabetically, turn).
  - Canonical labels are `FIRST`, `SECOND`, `TIE` relative to the sorted pair.
  - Raw rows in reverse order have their A/B labels flipped (`to_canonical_label`).
- **Judge labels.**
  - The judge returns `A`, `B` or `TIE` in *presentation* order. These are mapped back to canonical labels using the order in which the answers were shown.
  - Non-verdict outcomes (`INVALID_OUTPUT`, `EXECUTION_ERROR`, `ABSTAIN`) are never mapped to `TIE` (`src/gatebench/contracts.py`).
- **Turn handling.**
  - Turn-1 items: the judge sees the first user message and the first assistant answer only. The dataset stores both turns in every row, so the turn-2 text must be truncated away.
  - Turn-2 items: the judge sees both turns of both conversations and is asked to judge the second-turn answers.

## 3. Ground truth

- **D2 (Approved 2026-12-03): primary label = per-item unique majority** over {FIRST, SECOND, TIE}.
  - Items whose top count is shared have no unique majority. They are excluded from the primary analysis and counted: 202 of 1,814 items.
  - That leaves **1,612 eligible items** (805 turn-1, 807 turn-2).
- **D3 (Approved 2026-12-03): single-vote items are kept** (853 items). Metrics are also reported separately for single-vote and multi-vote items.
- **D4 (Approved 2026-12-03): duplicate votes** (same judge, same item; 1 case) are counted once.
- **Secondary estimand (Approved 2026-12-03, D2): vote-level agreement.**
  - The judge's item label is compared with every human vote on that item.
  - Each item has total weight 1, so heavily annotated items do not dominate.
  - This estimand includes the no-majority items.
- **Human ceiling (descriptive).** Raw pairwise human-human agreement on multi-vote items is 0.655 (1,552 of 2,368 pairs, 3-class). It is reported alongside the judge results. It is not chance-corrected and is computed on a different population.

## 4. Split

- **D5 (Approved 2026-12-03): group split by `question_id`, stratified by category.**
  - Dev gets 4 questions per category (32). Test gets 6 per category (48).
  - Both turns of a question, and all model pairs, stay in the same split.
- **Seed (Approved 2026-12-03): `20261203`.**
  - Questions are shuffled within each category using `numpy.random.default_rng(seed)`.
  - The split manifest (question ids + sha256 of the manifest) is written once in P3-0.4 and never regenerated.
- **Known non-independence.** The same 6 models appear in both splits, so model identity is shared across splits. Model-strength priors learned on dev therefore transfer to test. This is unavoidable with this dataset and is reported.
- **Sealing.**
  - No judge call, baseline fit or threshold choice may touch test items before the freeze in section 10.
  - Descriptive dataset-level statistics computed before the split, such as the profile, contain no model outputs.

## 5. Evaluation subsets and call budget

These numbers were **Approved 2026-12-03**. Seeds are fixed, and items are sampled from eligible items only.

| Subset | Definition | Items | Judge calls |
|---|---|---|---|
| Smoke | 5 dev items, mixed turns | 5 | 10 (both orders) |
| Dev eval | 2 items per dev question (1 turn-1 + 1 turn-2) | 64 | 128 |
| Repeatability | 20 items from dev eval × 3 repeats, cache bypassed, canonical order only | 20 | 60 |
| Test | 4 items per test question (2 turn-1 + 2 turn-2) | 192 | 384 |

- **Option.** If the speed measured during the dev stage allows, the test subset may be enlarged to 6 per question (3+3, 288 items, 576 calls).
  - This choice must be made **at freeze time, before any test call**, and never after seeing test results.
- **Hard cap: 1,600 Track-A calls in total** (v0.4; it was 700, below the 768 calls of a two-judge test run).
  - Exceeding the cap stops the run and requires approval.
  - Calls retried after an infrastructure error count toward the cap.

## 6. Systems compared

All baselines are fitted on dev only. Baselines are deterministic and never call a model.

| ID | System | Notes |
|---|---|---|
| B0 | Dev-majority class | Always predicts the most frequent dev label |
| B1 | Length heuristic | Prefers the longer answer for the judged turn. Predicts TIE if the length ratio is ≤ r; r is chosen on dev by macro-F1 |
| B2 | Model-strength prior | Prefers the model with the higher dev win rate. Uses model names, which the judge never sees. It shows how much signal is available without reading the answers |
| J1 | LLM judge, single call | Canonical order (first model in the A slot) |
| J2 | LLM judge, swap-and-aggregate | Both orders. Identical verdicts are kept; disagreement becomes `ABSTAIN` |
| J2-tie | Sensitivity variant of J2 | Disagreement becomes `TIE` (the MT-Bench paper's convention). Reported, but not the primary rule |

- J1 vs J2 is compared on the same items, and the cost is reported (2× calls, latency).
- The judge sees no reference answers. This is a known limitation for math and reasoning questions.

## 7. Metrics (Approved 2026-12-03)

The label set is {FIRST, SECOND, TIE}. Each metric states its denominator.

1. **Coverage** = valid verdicts / attempted items. Invalid, error and abstain counts are reported separately.
2. **Agreement on covered items** = exact matches / valid verdicts.
3. **Effective agreement** = exact matches / attempted items, so a non-verdict counts as a miss. This is the operationally honest figure.
4. **Cohen's kappa** (unweighted, 3-class) on covered items.
   - It is undefined when expected agreement equals 1. It is then reported as `undefined`, never imputed.
   - Labels are never altered to rescue kappa.
5. **Macro-F1** over the 3 classes, plus per-class precision, recall, F1 and support.
   - A class with no predictions has undefined precision. Its F1 counts as 0 in the macro average, and the class is flagged.
6. **Confusion matrix** (human × judge), with raw counts.
7. **Agreement without ties** = exact matches / items where neither the human nor the judge label is TIE. This matches the MT-Bench paper's view and is secondary.
8. **Uncertainty: question-cluster bootstrap.**
   - 2,000 resamples of questions with replacement, seed `20261203`, percentile 95% CI.
   - Replicates where a metric is undefined are counted and excluded.
   - If more than 5% of replicates are undefined, the CI is labelled unreliable.
9. **Position bias.** Each item is judged in both orders.
   - *Swap consistency* = items whose two valid verdicts map to the same canonical label / items with two valid verdicts.
   - *Flip rate* = 1 − swap consistency.
   - *First-slot preference* = P(verdict = A | valid, non-TIE) over all calls. The design is balanced, so 0.5 means no positional preference.
   - Each is reported with a bootstrap CI.
10. **Repeatability** = items whose 3 repeats give identical valid verdicts / 20. Invalid outputs among the repeats are also counted. Temperature 0 is not assumed to give determinism.
11. **Verbosity (observational only).**
    - Over non-TIE decisions: P(the longer answer is preferred), computed for the judge and for the humans on the same items.
    - This is an association, not causal evidence. A controlled length manipulation is optional and out of the core scope.
12. **Cost.** Latency per call (live and cached are reported separately), prompt and completion tokens when the runtime reports them (otherwise `unavailable`), retries, failures, and external spend in USD (from the cost ledger).

13. **Paired comparison (Approved 2026-12-03, v0.3).** For judge vs each baseline, and for J2 vs J1:
    - Compute the difference in effective agreement and in macro-F1 on the *same* items.
    - Report a 95% CI from a question-cluster bootstrap that resamples questions once per replicate and evaluates both systems on that resample.
    - A CI that includes 0 is reported as "no detectable difference". It is never reported as "equal" or as "better".
    - Motivation: unpaired dev_eval CIs are about ±0.12 wide (`reports/baselines_dev.md`).

A self-reported confidence field, if one exists, is never treated as a probability and never enters any metric or policy.

## 8. Reporting rules

- Report point estimates with CIs, denominators and sample sizes.
- Report class imbalance, failed calls and negative results. These include cases where the judge fails to beat B2, and cases where swap-and-aggregate does not help.
- Report dev and test results separately. Test results come from exactly one run of the frozen configuration. Any rerun, with its reason, is documented.
- Report the distinction between live inference, cached real inference, deterministic baselines and fake fixtures.

## 9. Known limitations

- **Contamination.** MT-Bench has been public since 2023 and likely appears in the judge model's training data.
- **Distribution shift.** MT-Bench is open-ended general chat from 2023-era models, not e-commerce support.
- **Annotation.** Annotators are graduate students and authors, mostly one or two votes per item. The 0.655 raw human-human agreement bounds how well any judge can agree.
- **Judges.** Results describe only the judges named in v0.4 (the local 4B judge was frozen in G1).
- **Shared models across splits** (section 4).

## 10. Freeze checklist (before any test call)

- [x] Split manifest written and hashed (P3-0.4, 2026-12-03): `data/manifests/mtbench_split.json`, sha256 `b4c8d237…caea2d`. Write-once; `gatebench data split-mtbench` only verifies it afterwards.
- [ ] Metric code versioned and hand-tested (P3-0.5)
- [ ] Baselines fitted on dev only (P3-0.6)
- [ ] Judge prompt, rubric, schema, model file hash, runtime build, generation settings recorded
- [ ] Swap-aggregation rule, subset size (192 or 288) and call cap confirmed
- [ ] User approval recorded with date

## Approval status

| Item | Status |
|---|---|
| D1–D5 (sections 2–4) | Approved by the user on 2026-12-03 |
| Seed, subsets, call cap (sections 4–5) | Approved by the user on 2026-12-03 ("continue" after review) |
| Systems B0–B2, J1, J2 (section 6) | Approved by the user on 2026-12-03 |
| Metric definitions (section 7) | Approved by the user on 2026-12-03 |

The test-subset size (192, or the 288 extension) is still chosen at freeze time (section 10).
