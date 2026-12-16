"""Dev-only baseline run: fit, leave-one-question-out evaluation, report rendering."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from gatebench.baselines import BASELINES, ItemRecord, leave_one_question_out
from gatebench.evaluation import evaluate_predictions

EVALUATION_NOTE = (
    "Dev only; test questions are sealed. Primary estimate = leave-one-question-out (LOQO) "
    "predictions: each dev question is predicted with parameters fitted on the other dev "
    "questions. In-sample numbers are optimistic and shown for reference only. Deterministic "
    "baselines: no model calls, no cache, coverage 100% by construction."
)


def run_dev_baselines(
    pool: Sequence[ItemRecord],
    dev_eval: Sequence[ItemRecord],
    *,
    n_resamples: int = 2000,
    seed: int = 20261203,
) -> dict:
    index = {r.key: i for i, r in enumerate(pool)}
    missing = [r.key for r in dev_eval if r.key not in index]
    if missing:
        raise ValueError(f"dev_eval items missing from dev pool: {missing[:3]}")
    results = {}
    for name, (fitter, predictor) in BASELINES.items():
        params = fitter(pool)
        loqo = leave_one_question_out(pool, fitter, predictor)
        in_sample = [predictor(params, r) for r in pool]
        loqo_eval = [loqo[index[r.key]] for r in dev_eval]
        results[name] = {
            "params_fitted_on_full_dev_pool": params,
            "dev_pool_loqo": evaluate_predictions(pool, loqo, n_resamples=n_resamples, seed=seed),
            "dev_pool_in_sample": evaluate_predictions(
                pool, in_sample, n_resamples=n_resamples, seed=seed
            ),
            "dev_eval_loqo": evaluate_predictions(
                dev_eval, loqo_eval, n_resamples=n_resamples, seed=seed
            ),
        }
    return {
        "note": EVALUATION_NOTE,
        "dev_pool": {
            "n_items": len(pool),
            "n_questions": len({r.question_id for r in pool}),
            "label_counts": dict(sorted(Counter(r.label for r in pool).items())),
        },
        "dev_eval": {
            "n_items": len(dev_eval),
            "label_counts": dict(sorted(Counter(r.label for r in dev_eval).items())),
        },
        "bootstrap": {"n_resamples": n_resamples, "seed": seed, "cluster": "question_id"},
        "baselines": results,
    }


def _fmt(metric: dict, boot: dict | None = None) -> str:
    if isinstance(metric, dict):
        v = metric["value"]
        s = "undefined" if v is None else f"{v:.3f}"
        s += f" ({metric['numerator']:g}/{metric['denominator']:g})"
    else:
        s = "undefined" if metric is None else f"{metric:.3f}"
    if boot is not None:
        lo, hi = boot["ci95"]
        s += " [n/a]" if lo is None else f" [{lo:.3f}, {hi:.3f}]"
        if boot["n_undefined"]:
            s += f" undef={boot['n_undefined']}"
        if boot["unreliable"]:
            s += " UNRELIABLE"
    return s


def render_markdown(report: dict, provenance: dict) -> str:
    lines = [
        "# Track A deterministic baselines: dev only",
        "",
        report["note"],
        "",
        f"- Data: `{provenance['dataset']}` sha256 `{provenance['mtbench_sha256'][:12]}…`;"
        f" split manifest sha256 `{provenance['split_sha256'][:12]}…`;"
        f" protocol v{provenance['protocol_version']}",
        f"- Dev pool: {report['dev_pool']['n_items']} eligible items,"
        f" {report['dev_pool']['n_questions']} questions; labels"
        f" {report['dev_pool']['label_counts']}",
        f"- dev_eval subset (the judge's dev set): {report['dev_eval']['n_items']} items; labels"
        f" {report['dev_eval']['label_counts']}",
        f"- 95% CIs: question-cluster bootstrap, {report['bootstrap']['n_resamples']} resamples,"
        f" seed {report['bootstrap']['seed']}",
        "",
        "| Baseline | Scope | Agreement [95% CI] | Kappa [95% CI] | Macro-F1 [95% CI] |"
        " Agreement w/o ties | Vote-level | Zeroed F1 classes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, res in report["baselines"].items():
        for scope in ("dev_pool_loqo", "dev_eval_loqo", "dev_pool_in_sample"):
            e = res[scope]
            b = e["bootstrap"]
            lines.append(
                f"| {name} | {scope} | {_fmt(e['agreement'], b['agreement'])} |"
                f" {_fmt(e['kappa'], b['kappa'])} | {_fmt(e['macro_f1'], b['macro_f1'])} |"
                f" {_fmt(e['agreement_without_ties'])} | {_fmt(e['vote_level_agreement'])} |"
                f" {', '.join(e['macro_f1_zeroed_classes']) or '-'} |"
            )
    lines += ["", "## Fitted parameters (full dev pool; frozen for later test application)", ""]
    for name, res in report["baselines"].items():
        lines.append(f"- **{name}**: `{res['params_fitted_on_full_dev_pool']}`")
    lines += ["", "## Confusion matrices (dev pool, LOQO; rows = human, cols = prediction)", ""]
    for name, res in report["baselines"].items():
        cm = res["dev_pool_loqo"]["confusion_matrix"]
        lines.append(f"- {name} {cm['labels']}: {cm['rows_human_cols_pred']}")
    lines += [
        "",
        "## Reading notes",
        "",
        "- Raw human-human pairwise agreement on multi-vote items (whole dataset) is 0.655.",
        "  It is a descriptive ceiling and is not directly comparable (different population).",
        "- B2 uses model identity, which is shared between dev and test (same 6 models). It",
        "  measures how much signal is available without reading the answers.",
        "- These are deterministic baselines, not LLM results.",
    ]
    return "\n".join(lines) + "\n"
