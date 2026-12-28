# Scripts

One script per experiment. Run them from the repository root with `uv run python scripts/<name>`.
Except for the simulation, they need the downloaded data, and the reports also need stored runs that are
not published.

| Script | Stage | What it does | Calls a model? |
|---|---|---|---|
| `g2_live_call.py` | G2 | one judge call to check the adapter | yes, 1 call |
| `g6_compare_prompts.py` | G6 | compares two judge prompts on dev | no, stored runs |
| `g7_test_run.py` | G7 | the one-time test run; refuses to start unless everything is committed | yes |
| `g7_report.py` | G7 | scores the finished test run | no, stored runs |
| `g71_diagnostics.py` | G7.1 | exploratory error diagnostics | no, stored runs |
| `g72_run.py` | G7.2 | runs one arm of the improvement study on dev | yes |
| `g72_report.py` | G7.2 | compares the arms | no, stored runs |
| `g8_run.py` | G8 | runs one phase of the Track B demo: dev, smoke, final or judge | yes |
| `g8_report.py` | G8 | gate decisions and sensitivity table from the final run | no, stored runs |
| `g8_correction.py` | G8 | effect of the refund-amount bug, from the published replies | no, published replies |
| `g9_gate_simulation.py` | G9 | simulates the release rule | no, random draws |
| `validation_run.py` | validation | dev rounds and the eight runs of `PROTOCOL_v0.8.md` | yes |
| `validation_report.py` | validation | blind review sheet, reading and report of the eight runs | no, stored runs |
| `full_gate_simulation.py` | validation | simulates the complete gate of `gatebench-core` | no, random draws |
