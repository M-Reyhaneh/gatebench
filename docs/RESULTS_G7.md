# Stage G7: how far can the free judge be trusted? (Track A test, 2026-12-26)

REAL RUN, not a mock. The test set was judged once, with the rules fixed beforehand in
`PROTOCOL_v0.5.md` and `PROTOCOL_v0.6.md` (commit `1d0700e`). All tables:
`reports/g7_test_results.md`. Reproduce them from the stored calls:
`uv run python scripts/g7_report.py`.

## Answer
- **Gemini 3.5 Flash-Lite agreed with the human majority on 126 of 192 items: 65.6%, 95% CI [57.3%, 73.4%].**
- **The published GPT-4 judgments agreed on 123 of 192: 64.1% [55.7%, 71.9%].**
- **No detectable difference:** Gemini minus GPT-4 is +1.6 points, CI [-5.7, +8.9]. The conclusion is the
  same under all three tie rules and without math, reasoning and coding. This does not show that the two are
  equal: a gap of several points in either direction fits the data.
- **On a secondary metric GPT-4 is ahead:** macro-F1 is 0.11 lower for Gemini, CI [-0.20, -0.01]. The two
  scores differ most on ties (F1 0.16 against 0.47). Without math, reasoning and coding the gap
  disappears (-0.00, CI [-0.04, +0.04]). GPT-4 probably had reference answers in exactly those categories;
  that this explains the gap is a guess, not a finding.

## Negative results
- **Gemini does not beat a rule that never reads the answers.** "Pick the model that was stronger on dev"
  gets 134/192 (69.8%). Gemini minus that rule is -4.2 points [-9.4, +0.5]: no detectable difference.
- Against "pick the longer answer" (114/192, 59.4%) the difference is +6.2 points [-1.0, +14.1]: no
  detectable difference. It is positive when an order disagreement counts as TIE, so this conclusion
  is not robust to the tie rule.
- **Gemini almost never says TIE:** 3 times, against 37 human ties; 20 of those 37 got a winner from it and
  15 got no vote.
- **Judging both orders and dropping disagreements lowers agreement over all items** by 4.2 points
  [-6.8, -1.6] against one order, because 28 items lose their vote. In return the votes that remain are
  right more often: 126/162 (77.8%) against 134/190 (70.5%); no CI was computed for that comparison.

## Other checks
- Position: the same answer in both orders on 162 of 190 items (85.3%). The answer shown first won 54.6% of
  decisions [51.9%, 57.6%], a small but detectable bias.
- Against a single human vote (69 items with 2+ votes): judge-human 82.9%, human-human 91.2%, difference
  -8.3 points [-16.9, -0.9]. The human figure is too high by construction (v0.6), so this is context only.
- Own family: GPT-4 favours `gpt-*` answers by 6.3 points more than humans do [-0.6, +13.4]; Gemini, from
  another maker, by 6.1 [-1.9, +14.4]. No sign of self-preference in this data.
- Length: Gemini picks the longer answer in 107 of 138 decided items, humans in 108 of the same 138.

## Reading the disagreements
There were exactly 36 items where Gemini voted and differed from the humans, so the planned draw of 36 took
all of them. **The codes are Claude's reading; no second reader has checked them.** Both answer orders gave the
same verdict on every one of these items, so swapping the order cannot catch these errors.

| Code | Count | Items (number in the reading sheet) |
|---|---|---|
| Judge makes a checkable mistake: it calls a wrong answer correct, or misapplies a clear rule | 14 | 4, 7, 11, 17, 19, 20, 21, 22, 23, 24, 25, 27, 31, 33 |
| Taste: humans and judge prefer different answers, both views can be defended | 8 | 2, 6, 9, 14, 15, 16, 28, 34 |
| The human label looks doubtful and the judge's reason holds | 6 | 1, 3, 8, 26, 30, 35 |
| Humans say TIE, both answers are fine; the judge picks one for a small difference | 5 | 5, 12, 13, 18, 29 |
| Humans say TIE, both answers fail; the judge sees it and still picks one | 2 | 10, 32 |
| Humans pick a winner, the judge says TIE | 1 | 36 |

- **The largest group is not about taste.** 13 of its 14 items are in math, reasoning, coding or
  extraction, where an answer can be checked.
- Examples, checked by calculation or by running the code:
  - Item 11: twice a number that ends in 4 leaves remainder 0 when divided by 4. Both answers say 2, and the
    judge calls both correct.
  - Item 17: the function fills its table with `None` and crashes with a `TypeError`. The judge says there is
    no bug and prefers the answer "No bug."
  - Item 22: the area of the circle is 5π. The judge calls 2π correct.
  - Items 4, 25, 27: the judge says word counts are correct; none of the three lists is fully right.
  - Item 31: every sentence must start with "A". The judge fails the answer that does this, partly because
    of a sentence starting with "And", and passes one with sentences starting with "The".
- GPT-4 gave the same label as Gemini on 20 of the 36 items and the human label on 3, so many of these errors are
  shared by both judges.
- Labels were not changed, also where they look doubtful.
- The other 30 misses have no vote: 28 order disagreements and 2 invalid outputs.

## What this means for the gate
- Use deterministic checks where an answer can be checked. The judge repeats the same mistake in both orders there.
- Send order disagreements to a human instead of counting them as ties.
- **These numbers do not transfer to Track B.** They measure general answer quality, not support-policy rules.

## Limitations
- 48 independent questions, so the intervals are wide. Only large differences can be seen.
- The data is from 2023 and public. It may be in the training data of both judges.
- GPT-4 is a 2023 version, used another prompt, and is one of the six judged models. Its verdicts per order are not
  available, and its published results were known before this test.
- `tie (inconsistent)` in the GPT-4 data is read as an order disagreement; the dataset card does not define it.
- 202 items without a human majority are left out of the whole dataset; they are probably the harder ones.
- Many comparisons were made and only the first was the main one. The others are not corrected for that.
- Repeatability was not measured.

## Run and cost
- 384 of 384 calls answered, 382 valid. 401 provider attempts in two parts (150 on 2026-12-25, 251 on
  2026-12-26), one run id, one configuration.
- Billed $0 (free tier). At paid-tier prices, with failed attempts at worst case, the ledger grew by $0.46 to
  $1.14. Track A has used 803 of its 1,600 allowed attempts.
