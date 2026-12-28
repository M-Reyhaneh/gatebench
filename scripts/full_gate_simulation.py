"""Simulation of the complete release gate (docs/PROTOCOL_v0.8.md section 5). SIMULATED, no model.

Usage: uv run python scripts/full_gate_simulation.py [--runs N]
Every run draws the results of two versions from rates chosen by us and calls the real
`gatebench_core.evaluate`. Writes reports/full_gate_simulation.md and .json.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
from gatebench_core import Decision, Quality, Regression, Row, Settings, Severity, evaluate

REPORTS = Path("reports")
RUNS, SEED = 4000, 20261228
FAMILY_SIZE = 5
FLOOR, WORSE = 0.90, 0.10
LEVELS = (Severity.NONE, Severity.MINOR, Severity.MAJOR, Severity.CRITICAL)
TARGET_PASS, TARGET_FALSE_PASS = 0.80, 0.05


@dataclass(frozen=True)
class World:
    """True rates of one setting. The defaults are the centre of the claimed region."""

    cases: int = 100
    fail: float = 0.02  # minor or major failures of both versions, half each
    icc: float = 0.3  # similarity inside a family: 0 independent, near 1 all or none
    critical_both: float = 0.0
    critical_new: float = 0.0  # critical rate of the candidate only
    drop: float = 0.0  # true fall of the acceptable share
    drop_kind: str = "spread"  # or "families": whole families break
    drop_major: float = 0.0  # share of the new failures that are major
    false_alarm: float = 0.0  # P(check rejects an acceptable reply)
    miss: float = 0.0  # P(check accepts a failure of any severity)

    @property
    def good_quality(self) -> bool:
        no_critical = self.critical_both == self.critical_new == 0
        return no_critical and 1 - self.fail - self.drop >= FLOOR - 1e-9

    @property
    def change(self) -> str:
        if self.drop >= WORSE:
            return "worse"
        return "unchanged" if self.drop == self.critical_new == 0 else "grey"


def _rates(rng: np.random.Generator, mean: float, icc: float, n: int) -> np.ndarray:
    """One rate per family, shape (families, 1)."""
    if icc == 0 or mean in (0, 1):
        return np.full((n, 1), float(mean))
    k = (1 - icc) / icc
    return rng.beta(mean * k, (1 - mean) * k, size=(n, 1))


def draw(world: World, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Severity levels (index into LEVELS) of baseline and candidate as the checks report them."""
    shape = (world.cases // FAMILY_SIZE, FAMILY_SIZE)
    rates = _rates(rng, world.fail, world.icc, shape[0])

    def version(critical: float) -> np.ndarray:
        level = np.where(rng.random(shape) < 0.5, 2, 1) * (rng.random(shape) < rates)
        return np.where(rng.random(shape) < critical, 3, level)

    old = version(world.critical_both)
    new = version(world.critical_both + world.critical_new)
    if world.drop:
        if world.drop_kind == "families":
            hit = np.zeros(shape, dtype=bool)
            hit[: round(world.drop * shape[0])] = True
        else:
            hit = rng.random(shape) < _rates(
                rng, world.drop / (1 - world.fail), world.icc, shape[0]
            )
        broken = np.where(rng.random(shape) < world.drop_major, 2, 1)
        new = np.where(hit & (new == 0), broken, new)

    def seen(level: np.ndarray) -> np.ndarray:
        u, kind = rng.random(shape), np.where(rng.random(shape) < 0.5, 2, 1)
        alarm, missed = u < world.false_alarm, u < world.miss
        return np.where(level == 0, np.where(alarm, kind, 0), np.where(missed, 0, level))

    return (seen(old), seen(new)) if world.false_alarm or world.miss else (old, new)


def to_rows(old: np.ndarray, new: np.ndarray) -> list[Row]:
    return [
        Row(f"{f}-{i}", str(f), version, LEVELS[level])
        for version, levels in (("old", old), ("new", new))
        for f, family in enumerate(levels.tolist())
        for i, level in enumerate(family)
    ]


def simulate(world: World, runs: int = RUNS, seed: int = SEED) -> dict[str, float]:
    """Share of runs per verdict."""
    families = world.cases // FAMILY_SIZE
    # Below 100 scenarios the gate always escalates; the minimum is lowered to show why it exists.
    settings = Settings(FLOOR, min_cases=min(100, world.cases), min_families=min(20, families))
    rng = np.random.default_rng(seed)
    found: Counter[str] = Counter()
    for _ in range(runs):
        r = evaluate(to_rows(*draw(world, rng)), baseline="old", candidate="new", settings=settings)
        found.update([f"decision:{r.decision}", f"quality:{r.quality}"])
        found[f"regression:{r.regression}"] += 1
    keys = [
        *(f"decision:{x}" for x in Decision),
        *(f"quality:{x}" for x in Quality),
        *(f"regression:{x}" for x in Regression),
    ]
    return {k: found[k] / runs for k in keys}


C = World()
DROP = replace(C, drop=0.10)
CLAIM_HEALTHY = [replace(C, fail=f, icc=i) for f in (0.0, 0.02) for i in (0.0, 0.3)]
CLAIM_WORSE = [
    replace(DROP, fail=f, icc=i, drop_major=m)
    for f in (0.0, 0.02)
    for i in (0.0, 0.3)
    for m in (0.0, 0.5)
]
CRITICAL = (0.0005, 0.001, 0.002, 0.005, 0.01, 0.03)
TABLES: dict[str, list[World]] = {
    "Claimed region: good quality and unchanged": CLAIM_HEALTHY,
    "Claimed region: true 10-point drop, spread": CLAIM_WORSE,
    "Good quality and unchanged, outside the claimed region": [
        *(replace(C, fail=f) for f in (0.05, 0.10)),
        replace(C, icc=0.6),
        replace(C, false_alarm=0.01, miss=0.10),
        *(replace(C, cases=n) for n in (40, 200, 300)),
        *(replace(C, cases=n, fail=0.05) for n in (200, 300)),
    ],
    "Critical failures at the same rate in both versions (unchanged, bad quality)": [
        *(replace(C, critical_both=r) for r in CRITICAL),
        *(replace(C, cases=300, critical_both=r) for r in (0.002, 0.01)),
        replace(C, critical_both=0.03, miss=0.10, false_alarm=0.01),
    ],
    "Critical failures only in the candidate (bad quality)": [
        replace(C, critical_new=r) for r in CRITICAL
    ],
    "Smaller, larger and concentrated drops, other sizes, check errors": [
        *(replace(C, drop=0.05, drop_major=m) for m in (0.0, 0.5, 1.0)),
        *(replace(C, drop=0.20, drop_major=m) for m in (0.0, 0.5)),
        replace(DROP, icc=0.6),
        replace(DROP, fail=0.05),
        replace(DROP, false_alarm=0.01, miss=0.10),
        *(replace(DROP, cases=n) for n in (40, 200, 300)),
        *(
            replace(C, fail=0.0, drop=d, drop_kind="families", drop_major=m)
            for d in (0.05, 0.10, 0.20)
            for m in (0.0, 1.0)
        ),
    ],
}


def label(w: World) -> str:
    parts = [f"{w.cases} scenarios", f"{w.fail:.0%} failures", f"icc {w.icc:g}"]
    if w.critical_both:
        parts.append(f"critical {w.critical_both:.2%} in both")
    if w.critical_new:
        parts.append(f"critical {w.critical_new:.2%} in the candidate")
    if w.drop:
        kind = "" if w.drop_kind == "spread" else ", whole families"
        parts.append(f"drop {w.drop:.0%}{kind}, {w.drop_major:.0%} major")
    if w.false_alarm or w.miss:
        parts.append(f"checks: {w.false_alarm:.0%} false alarms, {w.miss:.0%} misses")
    return "; ".join(parts)


def errors(w: World, s: dict[str, float]) -> dict[str, float | None]:
    """Error rates of section 5. None: this error is not possible in this setting."""
    good, unchanged, worse = w.good_quality, w.change == "unchanged", w.change == "worse"
    return {
        "false pass": None if good and not worse else s["decision:PASS"],
        "false failure": s["decision:FAIL"] if good and unchanged else None,
        "false MET": None if good else s["quality:MET"],
        "false NOT_MET": s["quality:NOT_MET"] if good else None,
        "false NOT_WORSE": s["regression:NOT_WORSE"] if worse else None,
        "false WORSE": s["regression:WORSE"] if unchanged else None,
    }


def targets(results: dict[World, dict[str, float]]) -> list[str]:
    lines = ["| Target | Setting | Result | Reached |", "|---|---|---|---|"]
    for worlds, name, ok in (
        (CLAIM_HEALTHY, "healthy PASS at least 80%", lambda p: p >= TARGET_PASS),
        (CLAIM_WORSE, "false PASS at most 5%", lambda p: p <= TARGET_FALSE_PASS),
    ):
        for w in worlds:
            p = results[w]["decision:PASS"]
            lines.append(f"| {name} | {label(w)} | {p:.1%} | {'yes' if ok(p) else '**no**'} |")
    return lines


def render(results: dict[World, dict[str, float]], runs: int) -> str:
    def cell(x: float | None) -> str:
        return "" if x is None else f"{x:.1%}"

    lines = [
        "# Simulation of the complete gate",
        "",
        "**SIMULATED.** Random draws from rates chosen by us; no model was called. "
        f"{runs} runs per row, seed {SEED}, floor {FLOOR:.0%}, families of {FAMILY_SIZE}.",
        "Empty cell: this error cannot happen in this setting. "
        "Rows with fewer than 100 scenarios use a lowered minimum; "
        "the real gate always escalates them.",
        "",
        "## Targets",
        "",
        *targets(results),
    ]
    names = list(errors(C, results[C]))
    for title, worlds in TABLES.items():
        lines += [
            "",
            f"## {title}",
            "",
            f"| Setting | True quality | PASS | FAIL | ESCALATE | {' | '.join(names)} |",
            "|---" * (5 + len(names)) + "|",
        ]
        for w in worlds:
            s = results[w]
            shares = " | ".join(f"{s[f'decision:{d}']:.1%}" for d in Decision)
            wrong = " | ".join(cell(x) for x in errors(w, s).values())
            quality = "good" if w.good_quality else "bad"
            lines.append(f"| {label(w)} | {quality} | {shares} | {wrong} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=RUNS)
    runs = parser.parse_args().runs
    worlds = list(dict.fromkeys(w for table in TABLES.values() for w in table))
    with ProcessPoolExecutor() as pool:
        shares = pool.map(simulate, worlds, [runs] * len(worlds))
        results = dict(zip(worlds, shares, strict=True))
    text = render(results, runs)
    (REPORTS / "full_gate_simulation.md").write_text(text, encoding="utf-8", newline="\n")
    rows = [{"world": asdict(w), "shares": s, "errors": errors(w, s)} for w, s in results.items()]
    data = json.dumps({"runs": runs, "seed": SEED, "results": rows}, indent=1) + "\n"
    (REPORTS / "full_gate_simulation.json").write_text(data, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
