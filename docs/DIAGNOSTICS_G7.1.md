# Stage G7.1: where does the judge fail? (2026-12-26)

**EXPLORATORY.** Everything here was computed after the G7 result was known, from stored predictions, with
no model call. The confirmatory result is still one number: Gemini minus GPT-4, +1.6 points [-5.7, +8.9],
no detectable difference (`RESULTS_G7.md`). Nothing here changes it. Intervals resample questions and are
not corrected for the many comparisons.

Tables: `reports/g71_diagnostics.md`. Reproduce: `uv run python scripts/g71_diagnostics.py`.
Reused from G7, not redone: overall agreement, kappa, position bias, paired differences over all items, human-human
agreement on the run's items, and the 36 coded errors.

## Main findings (test, 192 items, 48 questions)
1. **Ties are the largest weakness.** Of 37 human ties, Gemini says TIE for 2, picks a winner for 20 and gives
   no vote for 15. TIE recall is 5.4% [0, 13.2]; precision is 2/3, too few to interpret.
   20 of its 36 wrong votes are on human ties. Where humans chose a winner and Gemini voted, it is wrong on 16 of 140.
2. **An order disagreement is a better tie signal than the word TIE, but a weak one.** Counting it as TIE lifts
   recall to 16/37 (43%), with precision 16/31 (52%). Of the 28 order disagreements humans call 14 a tie,
   8 FIRST and 6 SECOND.
3. **When the order changes the answer, the judge mostly picks whatever is shown first:** A in both orders on
   17 items, B in both on 3, a mix with TIE on 8. Dev has the same pattern (5, 0, 1).
4. **Escalating order disagreements lowers the error rate, not enough to trust the rest.** See the table below.
5. **Reasoning is the lowest category** (10/24, and 14 of its 24 items are human ties); humanities and roleplay
   the highest (19/24). With 6 questions per category no ranking of categories is supported.

### Confusion matrix, Gemini (primary rule)
| Human | FIRST | SECOND | TIE | No vote: orders disagree | No vote: invalid output |
|---|---|---|---|---|---|
| FIRST (78) | 64 | 5 | 1 | 8 | 0 |
| SECOND (77) | 10 | 60 | 0 | 6 | 1 |
| TIE (37) | 13 | 7 | 2 | 14 | 1 |

### Per category (24 items, 6 questions each)
Right / all items; a missing vote is a miss. Macro-F1 is over items with a vote; several categories have
only 1 or 2 human ties, which makes it unstable.

| Category | Human ties | Gemini | Macro-F1 (votes) | GPT-4 | Model strength |
|---|---|---|---|---|---|
| coding | 2 | 18 | 0.545 (22) | 13 | 20 |
| extraction | 7 | 15 | 0.592 (19) | 11 | 15 |
| humanities | 1 | 19 | 0.549 (23) | 18 | 19 |
| math | 7 | 14 | 0.733 (17) | 17 | 16 |
| reasoning | 14 | 10 | 0.495 (19) | 10 | 8 |
| roleplay | 2 | 19 | 0.619 (21) | 19 | 20 |
| stem | 2 | 17 | 0.507 (23) | 17 | 19 |
| writing | 2 | 14 | 0.542 (18) | 18 | 17 |

### Order-consistent subset
| Measure | Test | Dev (64 items) |
|---|---|---|
| Coverage | 162/192, 84.4% [78.1, 89.6] | 55/64, 85.9% [78.1, 93.8] |
| Escalation rate (28 disagreements + 2 invalid on test; 6 + 3 on dev) | 15.6% [10.4, 21.9] | 14.1% [6.2, 21.9] |
| Selective risk: wrong among kept | 36/162, 22.2% [14.8, 30.5] | 14/55, 25.5% [14.5, 37.9] |
| Risk of one order without escalation | 56/190, 29.5% [22.0, 37.4] | 19/61, 31.1% [20.0, 43.3] |
| Risk reduction, points | 7.3 [3.7, 11.1] | 5.7 [0.8, 11.6] |
| Risk of the model-strength rule on the same kept items | 40/162, 24.7% [17.3, 32.9] | 17/55, 30.9% [18.0, 45.0] |

The last row matters: a rule that never reads the answers is about as good on the kept items. Part of the lower
risk is that these items are easier, not that the judge became more reliable.

### Paired differences, Gemini minus the other system (test)
| Compared with | All items | Improved / regressed | Only where Gemini has a vote (162) |
|---|---|---|---|
| Model strength | -4.2 [-9.4, +0.5] | 7 / 15 | +2.5 [-0.6, +6.1] |
| Longer answer | +6.2 [-1.0, +14.1] | 33 / 21 | +13.0 [+5.1, +21.0] |
| GPT-4 (published) | +1.6 [-5.7, +8.9] | 18 / 15 | +9.3 [+3.8, +15.4] |

The last column is not a fair contest: the items were chosen by Gemini's own consistency, and GPT-4 can still have a
missing vote there. It is not evidence that Gemini beats GPT-4.

### Human-human agreement
| Items with 2+ votes | Agreement of vote pairs |
|---|---|
| The run's items (78, unique majority only) | 89.8% [84.6, 94.5] |
| All items of the same 48 questions (544, no-majority items included) | 67.8% [63.6, 71.8] |

The first figure is inflated by construction. The second is the fairer picture of how often two people agree,
but Gemini has no predictions on most of those items, so the two cannot be subtracted.

## Representative failures
Chosen to show each type, not drawn at random. Causes are **Claude's reading and hypotheses, not
human-verified ground truth**, the same as the 36 codes in `RESULTS_G7.md`.

| Item | What happens | Likely cause |
|---|---|---|
| `q87, gpt-3.5-turbo vs vicuna, t2` | "Use only four-word sentences." The judge praises whichever answer is shown first, even the one written in ordinary long sentences | position; it asserts a constraint without checking it |
| `q132, alpaca vs claude, t1` | Same four labels, one list numbered. Numbers are a virtue in one order and a fault in the other | no real difference, so it invents one; should be TIE |
| `q111, alpaca vs claude, t1` | Triangle area. One order computes 3 (right) and says both are wrong; the other calls 6 correct | unstable calculation; both-wrong is not treated as TIE |
| `q118, gpt-4 vs llama, t1` | Both orders call the wrong remainder 2 correct (it is 0) | cannot check math; swapping the order does not reveal it |
| `q124, alpaca vs claude, t2` | Code that crashes is judged to have no bug | code is read, not run |
| `q81, claude vs gpt-3.5, t2` | "Start every sentence with A" is judged the wrong way round | a rule that a few lines of code can check |

Two kinds of error need two remedies. Order-dependent errors are visible by swapping. **Shared errors are
the same in both orders, so swapping never shows them**; only a check, a reference or a human does.

## Does the "stronger model" baseline apply to G8?
**No.** Read as the B2 rule ("pick the model that won more on dev"), it needs different models with a known record.
In G8 all three versions are the same model with another system prompt, so B2 would always say TIE. G8 needs its own
simple rules to beat:
- deterministic checks only, without any judge;
- "nothing changed" for every case, which always passes the gate;
- the longer answer, to see whether the judge only follows length.

The lesson does carry over: if the judge does not add something to checks alone, leave it out.

## Dev shows the same main pattern
Ties 0/13 found (10 got a winner, 3 no vote), order disagreements go to slot A, same direction of risk reduction. This matters for G7.2:
its ideas can be justified from dev and the G6 error analysis, without the test items.

## What is proven and what is not
- **Shown on this data:** Gemini rarely says TIE; order disagreements lean to the first slot; kept items have
  a lower error rate than unfiltered ones.
- **Not shown:** which category is hardest, why the errors happen, that the kept votes are reliable, or that any of
  this holds for support answers (Track B).
- **The G7 test set is used up for design.** Its failures have now been read twice. A judge changed after this
  cannot be confirmed on it. All 80 MT-Bench questions are in dev or test, so a fresh test set means new data.
