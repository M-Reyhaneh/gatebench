# Protocol v0.6: details left open in v0.5, fixed before any test call

- Date: 2026-12-25. Rules 1 to 4 approved by the user on 2026-12-25.
- This page only adds to `PROTOCOL_v0.5.md`. Judges, frozen prompt, test set, tie rules and Track B
  rules do not change.
- When this page was written, no judge had been called on a test item and no GPT-4 verdict on test had been
  read. After the first test call nothing here may change; a later change is reported as post hoc.

## Rules
1. **Main comparison: Gemini minus GPT-4.** Difference in effective agreement (primary rule) on the same
   192 items, with a 95% question-cluster bootstrap CI. If the CI contains 0, the report says "no
   detectable difference", never "equal". All other comparisons are secondary; they are not corrected for
   multiple testing.
2. **Unanswered calls.** The same run is resumed until every call has an answer or the run has used 800
   provider attempts. What is still unanswered then counts as a miss. The run is scored only after that; no
   score or verdict is shown while it is open.
3. **Reading errors.** 36 items are drawn at random (seed `20261203`) from the items where Gemini gave a
   final vote that differs from the human majority. If there are fewer than 36, random items without a vote
   fill the rest. The error codes are Claude's reading unless the user reviews them.
4. **Repeatability (v0.3 metric 10) is not measured.** It would cost 60 more calls and does not answer the
   main question. The report says so.

## How three v0.4 definitions are computed
- **Sensitivity 2 in a paired comparison:** an item leaves both systems if the human label or either
  system's label is `TIE`. A missing vote stays in and is a miss.
- **Self-preference and single-vote comparison:** only items where that judge has a final vote.
- **Judge vs a single human vote is biased towards the humans.** The test set holds only items with a unique
  human majority. An item with two votes is in it only if both agree, so human-human agreement is too high
  there. The result is context, not a ceiling the judge should reach.

## Where the rules live in code
`src/gatebench/judge_validation.py` (analysis), `scripts/g7_test_run.py` (refuses to run with uncommitted
changes or another configuration), `scripts/g7_report.py` (refuses to score an open run).
