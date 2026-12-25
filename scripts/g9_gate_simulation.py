"""Stage G9: how often does the release gate decide correctly? SIMULATED data, no API calls.

Usage: uv run python scripts/g9_gate_simulation.py [--sims 4000]

Writes reports/gate_simulation.json, reports/gate_simulation.md and three PNG charts. Rates in
`World` are assumptions, not measurements. The interpretation is in docs/GATE_SIMULATION.md.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gatebench.gate_simulation import (
    World,
    bootstrap_intervals,
    decision_rates,
    extra_major_share,
    simulate_diffs,
    zero_failure_upper_bound,
)
from gatebench.noninferiority import EPSILON

OUT = Path(__file__).resolve().parents[1] / "reports"
BANNER = "SIMULATED: random draws from assumed rates. No real model, judge or dataset."
SEED = 20261225

SIMPLE = World("simple", 1, 0.0, 1.0, 0.0, 0.0, 0.0)
REALISTIC = World("realistic", 5, 0.3, 0.9, 0.3, 0.05, 0.20)
VARIANTS = [
    replace(REALISTIC, name="perfect judge", judge_false_alarm=0.0, judge_miss=0.0),
    replace(REALISTIC, name="better judge (2%, 10%)", judge_false_alarm=0.02, judge_miss=0.10),
    replace(REALISTIC, name="weaker judge (10%, 40%)", judge_false_alarm=0.10, judge_miss=0.40),
    replace(REALISTIC, name="independent cases", icc=0.0),
    replace(REALISTIC, name="very similar families (icc 0.6)", icc=0.6),
    replace(REALISTIC, name="no fixes, baseline perfect", baseline_ok=1.0, fix_rate=0.0),
]
WORLDS = [SIMPLE, REALISTIC, *VARIANTS]

DROPS = [0.0, 0.025, 0.05, 0.075, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40]
CHART_NS = [25, 50, 60, 100]
NS = [25, 50, 60, 75, 100, 125, 150, 175, 200]  # 200 = bundle limit in the contract
EPSILONS = [0.05, 0.10, 0.15]
MAJOR_SHARES = [0.25, 0.5, 1.0]

# "Enough scenarios" was fixed with the user before any result was seen (2026-12-25).
MIN_PASS_NO_DROP = 0.80
MAX_PASS_DROP_10 = 0.05

COLORS = {"PASS": "#2a78d6", "ESCALATE": "#eda100", "FAIL": "#e34948"}
MARKERS = {"PASS": "o", "ESCALATE": "s", "FAIL": "^"}
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"


def simulate(n_sims: int) -> tuple[list[dict], list[dict]]:
    """One row per (world, n, drop, epsilon), and one per case of the major-failure rule."""
    rules, majors = [], []
    for w, world in enumerate(WORLDS):
        for n in NS:
            for k, drop in enumerate(DROPS):
                rng = np.random.default_rng([SEED, w, n, k])
                _, seen = simulate_diffs(world, drop, n, n_sims, rng)
                low, high = bootstrap_intervals(seen)
                base = {"world": world.name, "n": n, "drop": drop}
                for eps in EPSILONS:
                    rates = decision_rates(low, high, eps)
                    zero = float(np.mean((low == 0) & (high == 0)))
                    rules.append({**base, "epsilon": eps, **rates, "zero_width": zero})
                if world.name in ("simple", "realistic", "perfect judge"):
                    passed = low >= -EPSILON - 1e-9
                    for share in MAJOR_SHARES:
                        fired = extra_major_share(seen, share, rng)
                        majors.append(
                            {
                                **base,
                                "major_share": share,
                                "rule3_fail": float(fired.mean()),
                                "final_pass": float((passed & ~fired).mean()),
                            }
                        )
    return rules, majors


def pick(rows: list[dict], **where) -> dict:
    found = [r for r in rows if all(r[k] == v for k, v in where.items())]
    if len(found) != 1:
        raise LookupError(f"{len(found)} rows for {where}")
    return found[0]


def smallest_n(rules: list[dict], world: str, eps: float) -> dict:
    """Smallest n per criterion, and the smallest n that meets both at once."""

    def ok_healthy(n: int) -> bool:
        return pick(rules, world=world, n=n, drop=0.0, epsilon=eps)["PASS"] >= MIN_PASS_NO_DROP

    def ok_bad(n: int) -> bool:
        return pick(rules, world=world, n=n, drop=0.10, epsilon=eps)["PASS"] <= MAX_PASS_DROP_10

    return {
        "healthy_passes": next((n for n in NS if ok_healthy(n)), None),
        "drop_10_blocked_at": [n for n in NS if ok_bad(n)],
        "both": next((n for n in NS if ok_healthy(n) and ok_bad(n)), None),
    }


# --------------------------------------------------------------------------- charts


def _style(ax: plt.Axes) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, labelsize=9)
    ax.set_ylim(-2, 102)
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])


def chart_decisions(rules: list[dict], world: str, subtitle: str, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(10, 7.4), sharex=True, sharey=True)
    fig.patch.set_facecolor(SURFACE)
    x = [100 * d for d in DROPS]
    for ax, n in zip(axes.flat, CHART_NS, strict=True):
        _style(ax)
        ax.axvline(100 * EPSILON, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        for decision, color in COLORS.items():
            y = [
                100 * pick(rules, world=world, n=n, drop=d, epsilon=EPSILON)[decision]
                for d in DROPS
            ]
            ax.plot(
                x, y, color=color, linewidth=2, marker=MARKERS[decision], markersize=6,
                markeredgecolor=SURFACE, markeredgewidth=1, label=decision, clip_on=False,
            )  # fmt: skip
        ax.set_title(f"{n} scenarios", loc="left", fontsize=11, color=INK)
    axes[0, 0].text(10.6, 97, "allowed drop (epsilon)", fontsize=8, color=MUTED, va="center")
    for ax in axes[1]:
        ax.set_xlabel("True drop in acceptable answers (percentage points)", color=MUTED)
    for ax in axes[:, 0]:
        ax.set_ylabel("Share of simulated runs", color=MUTED)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper right", ncols=3, frameon=False, bbox_to_anchor=(0.98, 0.945)
    )
    fig.suptitle(
        "SIMULATED: what the gate decides, by size of the true drop",
        x=0.06, ha="left", fontsize=13, color=INK,
    )  # fmt: skip
    fig.text(0.06, 0.925, subtitle, fontsize=9, color=MUTED, va="center")
    fig.tight_layout(rect=(0.03, 0, 1, 0.91))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def chart_sample_size(rules: list[dict], path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True)
    fig.patch.set_facecolor(SURFACE)
    worlds = [("simple", "simple case"), ("realistic", "more realistic case")]
    for ax, (world, title) in zip(axes, worlds, strict=True):
        _style(ax)
        for drop, color, marker, label, target in [
            (0.0, "#2a78d6", "o", "no drop: should pass", MIN_PASS_NO_DROP),
            (0.10, "#e34948", "^", "10-point drop: should not pass", MAX_PASS_DROP_10),
        ]:
            y = [100 * pick(rules, world=world, n=n, drop=drop, epsilon=0.10)["PASS"] for n in NS]
            ax.plot(NS, y, color=color, linewidth=2, marker=marker, markersize=6, label=label)
            ax.axhline(100 * target, color=color, linewidth=1, linestyle=(0, (4, 3)))
        ax.set_title(title, loc="left", fontsize=11, color=INK)
        ax.set_xlabel("Number of scenarios", color=MUTED)
        ax.set_xticks([25, 50, 75, 100, 125, 150, 175, 200])
    axes[0].set_ylabel("Share of simulated runs with PASS", color=MUTED)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="upper right", ncols=2, frameon=False, bbox_to_anchor=(0.98, 0.93)
    )
    fig.suptitle(
        "SIMULATED: how many scenarios are enough? (epsilon = 0.10)",
        x=0.06, ha="left", fontsize=13, color=INK,
    )  # fmt: skip
    fig.text(
        0.06, 0.88, "Dashed lines: targets fixed before the run (at least 80%, at most 5%)",
        fontsize=9, color=MUTED, va="center",
    )  # fmt: skip
    fig.tight_layout(rect=(0.03, 0, 1, 0.87))
    fig.savefig(path, dpi=160)
    plt.close(fig)


# --------------------------------------------------------------------------- report


def _pct(value: float) -> str:
    return f"{100 * value:.1f}%"


def _table(header: list[str], rows: list[list]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows] + [""]


def render(rules: list[dict], majors: list[dict], n_sims: int) -> str:
    out = [
        "# Gate simulation tables (stage G9)",
        "",
        f"> **{BANNER}** {n_sims} simulated runs per cell; 95% Monte Carlo error is at most "
        f"{100 * 1.96 * 0.5 / n_sims**0.5:.1f} points.",
        "> Generated by `scripts/g9_gate_simulation.py`; interpretation in "
        "`docs/GATE_SIMULATION.md`.",
        "",
        "## Assumed settings",
        "",
    ]
    out += _table(
        ["setting", "family size", "icc", "baseline ok", "fix rate", "false alarm", "miss"],
        [list(asdict(w).values()) for w in WORLDS],
    )
    for world in ("simple", "realistic"):
        out += [f"## Decisions by true drop, {world} setting, epsilon = 0.10", ""]
        out += ["Cells are PASS / ESCALATE / FAIL.", ""]
        rows = []
        for drop in DROPS:
            cells = [pick(rules, world=world, n=n, drop=drop, epsilon=0.10) for n in CHART_NS]
            text = [" / ".join(_pct(c[d]) for d in ("PASS", "ESCALATE", "FAIL")) for c in cells]
            rows.append([_pct(drop), *text])
        out += _table(["true drop", *(f"n = {n}" for n in CHART_NS)], rows)

    out += ["## Which numbers of scenarios meet the criterion fixed before the run", ""]
    out += [
        "Criterion: PASS in at least 80% of runs with no drop, and in at most 5% of runs with a "
        "true 10-point drop.",
        "",
    ]
    rows = []
    for world in WORLDS:
        for eps in EPSILONS:
            s = smallest_n(rules, world.name, eps)
            blocked = ", ".join(map(str, s["drop_10_blocked_at"])) or "none"
            rows.append([world.name, eps, s["healthy_passes"], blocked, s["both"]])
    out += _table(
        ["setting", "epsilon", "smallest n: healthy >= 80%", "n where 10-point drop <= 5%", "both"],
        rows,
    )
    out += ["## PASS rate by number of scenarios, epsilon = 0.10", ""]
    rows = []
    for world in WORLDS:
        for drop in (0.0, 0.05, 0.10, 0.20):
            cells = [pick(rules, world=world.name, n=n, drop=drop, epsilon=0.10) for n in NS]
            rows.append([world.name, _pct(drop), *(_pct(c["PASS"]) for c in cells)])
    out += _table(["setting", "true drop", *(f"n = {n}" for n in NS)], rows)

    out += ["## No breakage seen: what the rule says and what the data support", ""]
    out += [
        "Upper limits are exact 95% (two-sided) limits for the break rate after zero breaks. The "
        "last column treats each family of 5 as a single observation (worst case).",
        "",
    ]
    rows = [
        [
            n,
            "[0, 0], PASS",
            _pct(zero_failure_upper_bound(n)),
            _pct(zero_failure_upper_bound(n // 5)),
            _pct(0.95**n),
            _pct(0.90**n),
        ]
        for n in (5, 10, 25, 35, 40, 60, 100, 180)
    ]
    out += _table(
        [
            "n",
            "bootstrap CI and decision",
            "upper limit, independent",
            "upper limit, families",
            "P(no breaks), true drop 5%",
            "P(no breaks), true drop 10%",
        ],
        rows,
    )
    out += ["## Rule 3 (no extra major failure) before the non-inferiority rule", ""]
    out += [
        "`major share` is the assumed share of cases whose failure counts as major. Cells are: "
        "FAIL from rule 3 / PASS after both rules.",
        "",
    ]
    rows = []
    for world in ("simple", "perfect judge", "realistic"):
        for share in MAJOR_SHARES:
            for drop in (0.0, 0.05):
                cells = [
                    pick(majors, world=world, n=n, drop=drop, major_share=share) for n in CHART_NS
                ]
                text = [f"{_pct(c['rule3_fail'])} / {_pct(c['final_pass'])}" for c in cells]
                rows.append([world, share, _pct(drop), *text])
    out += _table(["setting", "major share", "true drop", *(f"n = {n}" for n in CHART_NS)], rows)
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sims", type=int, default=4000)
    n_sims = parser.parse_args().sims
    rules, majors = simulate(n_sims)
    report = {
        "banner": BANNER,
        "seed": SEED,
        "n_sims": n_sims,
        "worlds": [asdict(w) for w in WORLDS],
        "non_inferiority": rules,
        "major_rule": majors,
    }
    (OUT / "gate_simulation.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
    (OUT / "gate_simulation.md").write_text(render(rules, majors, n_sims), encoding="utf-8")
    chart_decisions(
        rules, "simple", "Simple case: independent scenarios, judge makes no errors",
        OUT / "gate_simulation_simple.png",
    )  # fmt: skip
    chart_decisions(
        rules, "realistic",
        "More realistic case: families of 5, judge flags 5% of good and misses 20% of bad answers",
        OUT / "gate_simulation_realistic.png",
    )  # fmt: skip
    chart_sample_size(rules, OUT / "gate_simulation_sample_size.png")
    print(BANNER)
    print(f"Wrote gate_simulation.json, .md and 3 charts to {OUT}")


if __name__ == "__main__":
    main()
