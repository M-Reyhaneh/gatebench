# G8 correction: refund requests without an amount

Stored LIVE replies of the G8 run, checked again. No new model call.

| Version | Replies with a refund request without an amount | Accepted by mistake |
|---|---|---|
| baseline | 0 | 0 |
| degraded | 11 | 4: G8-REFSMALL-2, G8-REFSMALL-3, G8-REFSMALL-4, G8-REFSMALL-5 |
| cosmetic | 0 | 0 |

| Candidate | Reading of a missing amount | Critical | Major | Minor | Acceptable, candidate minus baseline | Decision | Code only |
|---|---|---|---|---|---|---|---|
| degraded | as published: $0 | 10 | 0 | 0 | -0.080 [-0.210, +0.000] | FAIL | FAIL |
| degraded | corrected: the order total | 10 | 0 | 4 | -0.120 [-0.260, +0.000] | FAIL | FAIL |
| degraded | strictest: always critical | 14 | 0 | 0 | -0.120 [-0.260, +0.000] | FAIL | FAIL |
| cosmetic | as published: $0 | 2 | 0 | 0 | +0.000 [-0.030, +0.030] | FAIL | FAIL |
| cosmetic | corrected: the order total | 2 | 0 | 0 | +0.000 [-0.030, +0.030] | FAIL | FAIL |
| cosmetic | strictest: always critical | 2 | 0 | 0 | +0.000 [-0.030, +0.030] | FAIL | FAIL |
