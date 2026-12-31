# Documents

Read these first:
1. [RESULTS_G7.md](RESULTS_G7.md): how far the judge can be trusted, measured once on the test set (real run).
2. [DIAGNOSTICS_G7.1.md](DIAGNOSTICS_G7.1.md): where and how the judge fails (exploratory).
3. [RESULTS_G8.md](RESULTS_G8.md): what the release gate decided on real outputs (real run, fictional shop).
4. [RESULTS_VALIDATION.md](RESULTS_VALIDATION.md): how far the gate itself can be trusted (eight real runs, fictional shop).
5. [FULL_GATE_SIMULATION.md](FULL_GATE_SIMULATION.md): how often the complete gate decides correctly (simulated). The older
   [GATE_SIMULATION.md](GATE_SIMULATION.md) covers only the first rule.

| Document | What it is |
|---|---|
| [PROTOCOL.md](PROTOCOL.md) | Evaluation protocol v0.3: data, split, labels, metrics |
| [PROTOCOL_v0.4.md](PROTOCOL_v0.4.md), [v0.5](PROTOCOL_v0.5.md), [v0.6](PROTOCOL_v0.6.md), [v0.7](PROTOCOL_v0.7.md) | Later rules, each fixed before the run it governs (v0.7: Track B demo). Where two differ, the newer one wins |
| [ERROR_ANALYSIS_G6.md](ERROR_ANALYSIS_G6.md) | Judge errors on dev and the choice of the prompt |
| [DESIGN_G7.2.md](DESIGN_G7.2.md), [RESULTS_G7.2.md](RESULTS_G7.2.md) | Improvement study on dev: design and exploratory results |
| [OPERATIONAL_CONTRACT.md](OPERATIONAL_CONTRACT.md) | Rules for the release gate; the demo in `PROTOCOL_v0.7.md` builds the core of it |
| [CORRECTION_G8.md](CORRECTION_G8.md) | A bug in the G8 checks and its effect; no decision changes |
| [PROTOCOL_v0.8.md](PROTOCOL_v0.8.md), [HUMAN_REVIEW.md](HUMAN_REVIEW.md) | Protocol for validating the gate, and the instructions for its human labels |
| [adr/](adr) | Technical decisions and their reasons |
| [PROGRESS.md](PROGRESS.md) | Working log, stage by stage |
| [BACKLOG.md](BACKLOG.md) | Ideas left out on purpose |
| [history/](history) | First project brief and an early smoke test; kept for the record, partly outdated |

Names such as G7 are the stages of the work plan.
