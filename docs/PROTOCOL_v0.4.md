# Protocol v0.4: analysis decisions fixed before any test call

- Date: 2026-12-25. All decisions on this page were approved by the user on 2026-12-25.
- **Amended by `PROTOCOL_v0.5.md` (2026-12-25), which wins where the two differ.**
- Where this page and `PROTOCOL.md` (v0.3) differ, this page wins. Data, labels, split, subsets,
  baselines and metric definitions stay as in v0.3.
- No judge has been called on a test item. After the first test call nothing here may change; a
  later change needs a new version and a reason, and is reported as post hoc.

## 1. Judges
| Role | Model ID | Provider | Status |
|---|---|---|---|
| Cheap | `gemini-3.5-flash-lite` | Gemini API, free tier | used in G2 and G4 |
| Larger | `openai/gpt-oss-120b` | Groq, free plan | not called yet |
| Fallback for "larger" | `openai/gpt-6.1-sol` | OpenRouter, paid | needs a new user decision |

- "Larger" is a role name. It is not a claim that this is the strongest judge.
- **Departure from the G1 decision (ADR-004):** no paid models and no Claude or GPT frontier judge;
  Gemini is not open-weight; gpt-oss is made by OpenAI, the maker of two judged models.
- **Swap check, on `dev_eval` in G6 with the final prompt, before any test call:** ask the
  user about the fallback if either holds for the larger judge:
  (a) more than 10% of the 128 calls (13 or more) end without a valid verdict; or
  (b) effective agreement under Sensitivity 1 (section 3) is at or below the length baseline B1 on
  the same 64 items (39/64 = 0.609). With 64 items (b) is noisy, so it triggers a question, not an
  automatic swap.
- Prompt hash, schema version, `max_tokens` and reasoning setting are added here at the end of G6.

## 2. Test run
- `test_primary`: 192 items x 2 orders x 2 judges = 768 calls, run once. Resuming the same run id
  after a daily limit is the same run.
- Track A cap: 1,600 live attempts in total (was 700; 70 used in G4). Dollar cap: $15, unchanged.

## 3. Ties and swap disagreement
- **Primary:** the two orders disagree: no vote (`ABSTAIN`), a miss in effective agreement.
- **Sensitivity 1:** disagreement counts as `TIE`.
- **Sensitivity 2:** primary rule, leaving out items where the human or the judge label is `TIE`.
- A conclusion that changes between the three is reported as not robust.

## 4. Invalid output
- Early in G6, raise the text-length limits and `max_tokens` (11 of 12 invalid G4 outputs broke only
  a length limit). No re-ask.
- What is still invalid is an error: a miss in effective agreement, never a `TIE`, always counted.

## 5. Judge vs a single human vote
- Items with 2 or more votes and a valid judge verdict. Each item has total weight 1.
- Human-human: every pair of votes on an item. Judge-human: the judge label against every vote.
  Agreement is an exact match over {FIRST, SECOND, TIE}: TIE with TIE agrees, TIE with anything
  else does not, and there is no half credit.
- Report raw agreement and Cohen's kappa for both on the same items, and the difference with a
  question-cluster bootstrap CI. The 0.655 in v0.3 is pooled over pairs, so it is context only.

## 6. Self-preference
- Families: `gpt-*` (gpt-3.5-turbo, gpt-4) and `claude-v1`. Items with exactly one answer from the
  family; win = 1, tie = 0.5, loss = 0.
- Report judge win rate minus human win rate on the same items, with a cluster CI, for both judges.
- gpt-oss on `gpt-*` is the same-family case; Gemini is the comparison. This is an association: style
  or quality can also cause a gap. Neither judge shares a family with `claude-v1`.

## 7. Track B release rule
Contract section 6 rules 1 to 6 run first, in order, with these values:

| Threshold | Value | Effect |
|---|---|---|
| `min_coverage` | 0.95 | valid verdicts in both orders on fewer cases: ESCALATE |
| `max_major_regression` | 0 | any extra major failure vs baseline: FAIL |
| `max_inconsistency_rate` | 0.20 | more order-dependent verdicts (of cases with two valid): ESCALATE |
| `max_pref_regression` | 0.30 | baseline preferred on more of the cases with a vote: ESCALATE |

If none fires, apply non-inferiority with **epsilon = 0.10**. Per case, d = acceptable(candidate) -
acceptable(baseline), in {-1, 0, 1}. The 95% CI of mean d comes from a bootstrap over case families.
- **PASS** if CI lower bound >= -epsilon. **FAIL** if CI upper bound < -epsilon. Otherwise
  **ESCALATE**.
- Epsilon and the thresholds are judgement calls, not estimates. G8 and G9 test sensitivity to them.

## 8. Limitations
- 48 independent test questions, so CIs are wide.
- 202 items without a unique human majority are excluded; they are probably the harder ones.
- MT-Bench is from 2023 and may be in the judges' training data.
- Claims cover how reliable these two free judges are against human votes, not LLM judges in general.
- If all cases have the same d, the bootstrap CI has zero width and looks too certain (see G9).
- Free tiers have daily limits, so a run can span several days.
