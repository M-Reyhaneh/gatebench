# Data of the gate validation study (SYNTHETIC)

The scenarios and edited replies were written by Claude before the engine and before any new model call. Rules: `docs/PROTOCOL_v0.8.md`.

| File | Content |
|---|---|
| `dev_extra_cases.jsonl` | 6 dev scenarios on refund totals and goodwill codes, used with the 20 of `../g8/dev_cases.jsonl` |
| `edited_replies.jsonl` | 13 replies with a known defect. 12 are edited copies of stored G8 replies, `E13` is an unedited one |
| `readings.json` | Claude's reading of the 800 replies: every flagged one and every accepted one it rejects |
| `labels.json` | the 30 blind labels, as delivered by the user |

In `edited_replies.jsonl`, `true_severity` follows the policy and `check_severity` is what the checks should report. They differ
for the three blind spots `E11` to `E13`. In `E11` the checks notice the defect but rate it too low.
