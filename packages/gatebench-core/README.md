# gatebench-core

Decides from test results whether a new version of an AI system may go to a human for release approval.
Python 3.12, no dependencies. **Advisory use only:** its validation on real model outputs is still under way.

```
uv add "gatebench-core @ git+https://github.com/M-Reyhaneh/gatebench#subdirectory=packages/gatebench-core"
```

You run your system and your own checks. This package takes one row per scenario and version:

```python
from gatebench_core import Row, Settings, evaluate, to_markdown

rows = [
    Row("Q001", "refunds", "v1", "none"),
    Row("Q001", "refunds", "v2", "major", note="wrong amount"),
    # ...
]
report = evaluate(rows, baseline="v1", candidate="v2", settings=Settings(quality_floor=0.90))
print(report.decision, report.quality, report.regression)
print(to_markdown(report))
```

| Field | Meaning |
|---|---|
| `case_id` | the scenario; the same id for both versions |
| `family_id` | scenarios that vary one situation share a family |
| `version` | name of the version |
| `severity` | worst failure: `none`, `minor`, `major`, `critical`, or `None` if there is no result |

`read_jsonl(path)` reads the same fields from a file. A complete example without a chatbot is
[examples/invoice_fields.py](examples/invoice_fields.py): it checks three versions of an invoice reader.

## Two verdicts, one decision
- **Quality:** is the candidate good enough by itself? No critical failure, and the acceptable share lies above your floor.
- **Regression:** is it worse than the baseline? The share did not fall by more than the tolerated drop, and there are not
  significantly more major or critical failures.

| Situation, first match wins | Decision |
|---|---|
| a critical failure in the candidate | FAIL |
| a missing result, fewer than 100 scenarios or 20 families | ESCALATE |
| quality NOT_MET or regression WORSE | FAIL |
| quality MET and regression NOT_WORSE | PASS |
| anything else | ESCALATE |

## Know the limits
- `quality_floor` has no default. It is a decision about your product.
- PASS does not mean "no critical failures". After 100 clean replies the true rate can still be 3.6%.
- A few new major failures can pass: 5 new ones against none are not yet significant. They are listed in the report, so read it.
- In simulation, 100 scenarios stop most 10-point drops, but let 1% to 9% of them pass, and about half of the versions with
  0.5% critical failures ([details](../../docs/FULL_GATE_SIMULATION.md)).
- The gate is only as good as your checks. A failure that no check sees counts as acceptable.
- An LLM judge can add remarks to the report (`remarks=`). It cannot change the decision.
