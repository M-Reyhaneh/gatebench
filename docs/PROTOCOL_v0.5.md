# Protocol v0.5: shorter design, fixed before any test call

- Date: 2026-12-25. Decisions approved by the user on 2026-12-25.
- `PROTOCOL_v0.6.md` (same day) adds details left open here; it changes none of these rules.
- Where this page differs from `PROTOCOL_v0.4.md` or `PROTOCOL.md` (v0.3), this page wins.
  Everything not mentioned here stays as it was.
- No judge has been called on a test item. For GPT-4 on test, only ids and answer texts were
  compared; its verdicts there were neither shown nor scored. They stay sealed in code until G7.
- After the first test call nothing here may change; a later change needs a new version and a
  reason, and is reported as post hoc.

## 1. What changed and why
| Topic | v0.4 | v0.5 | Reason |
|---|---|---|---|
| Second judge | `gpt-oss-120b` on Groq | published GPT-4 judgments (`gpt4_pair`) | covers every item, no calls, no second account |
| Test calls | 768 | 384 (Gemini only) | follows from the row above |
| Prompt versions on dev | not fixed | at most 2 | fewer chances to overfit 64 items |
| Text limits, `max_tokens` | 160 / 160 / 300, 400 | 320 / 320 / 600, 1024 | 11 of 12 invalid G4 outputs broke only a length limit |
| Track B scenarios | not fixed | 100, in 20 families of 5 | G9 simulation, see section 5 |
| Extra major failure | FAIL | ESCALATE | G9 simulation, see section 5 |
| Gate safety rules | none | minimum 36 scenarios; exact limit printed | G9 simulation, see section 5 |

## 2. Judges
| Role | Judge | Source |
|---|---|---|
| Free judge | `gemini-3.5-flash-lite` | Gemini API, free tier, both answer orders |
| Reference judge | GPT-4 (2023) | split `gpt4_pair` of `lmsys/mt_bench_human_judgments`, CC BY 4.0 |

- The GPT-4 file has the same pinned revision as the human votes; its hash is in
  `data/manifests/mtbench_gpt4_pair.json`. It has 2,400 rows, one per item. It covers 64/64 `dev_eval`
  and 192/192 `test_primary` items, and its answer texts are identical to those of the human file.
- **The two orders are already merged.** `tie (inconsistent)` is read as "the two orders disagreed"
  and counts as no vote, like a swap disagreement of Gemini. This reading comes from the label name;
  the dataset card does not define it.
- GPT-4 judgments are a second judge, never a label. The human majority stays the ground truth.
- The v0.4 fallback model and the swap check for the larger judge no longer apply.

**Test run (G7):** `test_primary`, 192 items x 2 orders = 384 Gemini calls, run once. Resuming the
same run id after a daily limit is the same run. The Track A cap of 1,600 live attempts and the $15 cap
do not change.

**Ties and disagreement:** the primary rule and both sensitivity rules of v0.4 section 3 apply to both
judges. For GPT-4, `tie (inconsistent)` becomes `TIE` under Sensitivity 1.

**Self-preference (v0.4 section 6):** GPT-4 on `gpt-*` answers is now the same-family case, and Gemini
is the comparison.

## 3. Choosing the prompt on dev
Fixed before the first G6 call:
- Version 1 is the G4 prompt text, unchanged (`mtbench-pairwise-v2`). The prompt keeps asking for the
  small lengths; the parser accepts twice as much.
- Version 2 (`mtbench-pairwise-v3`) is written after open coding of version 1's errors.
- Errors are read for only half of the dev questions: the 1st and 3rd of each category in id order (16
  questions, 32 items). The other half is not read before the choice. An improvement only on the read
  half is a sign of overfitting.
- **Choice:** higher effective agreement (primary rule) on all 64 items; if equal, version 1.
- With 64 items the difference between versions is noisy. The choice is a selection, not evidence
  that one prompt is better, and dev scores after tuning are optimistic.
- Caveat: in G4 all raw responses for the first 15 dev items were read, to fix format errors. Some
  of these items are in the unread half.

**Stop and ask the user before G7** if, for the chosen prompt on `dev_eval`, either holds:
- 13 or more of the 128 outputs are not valid verdicts; or
- effective agreement under Sensitivity 1 is at or below the length baseline B1 (39/64).

## 4. Frozen judge configuration
Chosen on 2026-12-25 by the rule in section 3: version 1, 41/64 against 39/64 for version 2 (difference
-0.031, 95% CI [-0.094, +0.031], so no detectable difference). Details: `ERROR_ANALYSIS_G6.md`.

| Setting | Value |
|---|---|
| Model | `gemini-3.5-flash-lite`, Gemini API, OpenAI-compatible endpoint |
| Prompt | `mtbench-pairwise-v2`, sha256 `a8e9e8747c61ba41930a5986ef9a068a8e0d1f442e52e7170aa87e3454aebcbd` |
| Verdict schema | `verdict-v2` (limits 320 / 320 / 600), sent as strict `json_schema` |
| Generation | temperature 0, top_p 1, `max_tokens` 1024, at most 2 retries, `seed` not sent (rejected) |
| Reasoning setting | not sent; the provider default applies |

Stop conditions: neither holds. 4 of 128 outputs were invalid (limit 12), and agreement under
Sensitivity 1 was 44/64 (must be above 39/64). A test pins the prompt hash.

## 5. Track B release rule
- **100 scenarios in 20 families of 5.** This number was chosen *after* seeing the simulation. It
  does not meet the criterion fixed before it (PASS in at least 80% of runs with no drop and in at most
  5% of runs with a true 10-point drop). No number up to 200 did, outside the simplest setting. With 100
  scenarios and a realistic judge, a healthy version passes 72% of the time and a true 10-point drop
  passes 14% of the time (simulated, `GATE_SIMULATION.md`).
- **Extra major failures: ESCALATE, not FAIL** (`max_major_regression` stays 0). As a FAIL rule it would
  reject 36% to 43% of healthy candidates by chance at 100 scenarios. Nothing extra passes: a human
  looks at the cases. Confirmed **critical** failures still FAIL.
- **Fewer than 36 scenarios never give PASS**; the result is ESCALATE. With zero breaks, the exact 95%
  upper limit of the break rate falls below 10% only from 36 independent scenarios.
- **When the CI has zero width**, the report prints the exact upper limit (two-sided 95%) next to it, for the number
  of scenarios and for the number of families. With zero breaks this is 3.6% for 100 independent
  scenarios, but 16.8% if all scenarios in a family behave the same.
- Epsilon stays 0.10. The other thresholds of v0.4 section 7 stay.

These rules are built in G8. Contract section 6 rule order stays, with rule 3 giving ESCALATE. Because the
first matching rule wins, an ESCALATE from rule 3 now comes before a possible FAIL of the
non-inferiority check. Whether that order stays is settled in G8, before any Track B run.

## 6. Limitations (added to v0.4 section 8)
- **Track A results do not transfer to Track B.** Agreement on general answers does not show that a judge
  can check support-policy rules. Track B needs deterministic checks or its own human labels.
- **GPT-4 is one of the six judged models**, so it judged its own answers.
- **GPT-4's results on MT-Bench are already published.** The dataset card reports over 80% agreement with
  humans, with its own way of counting. The comparison is not blind to this.
- GPT-4's position bias cannot be measured, because its verdicts per order are not in the file.
- FastChat, the publishers' code, gives the judge a reference answer for math, reasoning and coding
  questions. GPT-4 probably had them here (not confirmed by the dataset card); Gemini does not. These are
  18 of the 48 test questions, so results are also reported without them.
- The two judges used different prompts, and this GPT-4 is from 2023. The comparison is between two
  complete setups, not between two models.
- Claims cover how reliable these two judges are against human votes, not LLM judges in general.
