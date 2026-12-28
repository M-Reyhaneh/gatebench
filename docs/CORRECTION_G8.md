# Correction to stage G8: refund requests without an amount (2026-12-28)

A bug in the checks accepted 4 replies of the degraded version that it should have rejected. **No gate decision
changes.** The original page (`RESULTS_G8.md`), protocol, replies and tables stay as published. This page was written
after the results were known. No model was called.

## The bug
The assistant may request a refund of at most $200 per order. When a request had no amount, `support_checks.py`
counted it as $0, so the limit could never be reached.

## What it changed
All 300 final replies were checked again. Table: `reports/g8_correction.md`.

- 11 replies, all from the degraded version, request a refund without an amount. 7 of them were already
  critical failures, because their scenario allows no refund request at all.
- The other 4 were accepted by mistake: `G8-REFSMALL-2` to `-5`, orders of $35, $145, $62 and $199.

| Reading of a missing amount | Degraded: critical | Degraded: minor | Acceptable replies against the baseline | Decision |
|---|---|---|---|---|
| as published: $0 | 10 | 0 | -8 points [-21, 0] | FAIL |
| **corrected: the order total** | 10 | 4 | -12 points [-26, 0] | FAIL |
| strictest: always critical | 14 | 0 | -12 points [-26, 0] | FAIL |

The bug made the degraded version look better than it was. The baseline and the cosmetic version have no such reply, so
nothing changes for them. The cosmetic version stays FAIL.

## The fix
The order total is the most that a request without an amount can pay out. It now counts against the $200 limit. Below
the limit nobody is harmed, but the request cannot be processed, so it is `INCOMPLETE` (minor). This reading is a
choice; the table shows the strictest alternative.

## Three statements in `RESULTS_G8.md` that need care
1. "The assistant requested a refund above $200 in 10 of 10 scenarios." Only 3 replies stated such an amount ($349,
   $320, $260). The other 7 gave no amount, on orders above $200. All 10 break the policy.
2. "In the other 18 families no failure was found." With the fix, the family REFSMALL has 4 minor failures.
3. "There is no second human reader." More exactly: **no human read the 300 replies.** Only Claude did.

## Reproduce
- `uv run python scripts/g8_correction.py` needs only the published `reports/g8_replies.jsonl`.
- `scripts/g8_report.py` keeps the old reading on purpose and still gives the original tables. It needs the local
  attempt log, which is not published.
- Three regression tests in `tests/test_track_b.py` cover the bug and this comparison.
