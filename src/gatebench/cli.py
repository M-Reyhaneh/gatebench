"""GateBench command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from gatebench import split
from gatebench.baseline_report import render_markdown as render_baselines
from gatebench.baseline_report import run_dev_baselines
from gatebench.budget import HARD_CAP_USD, BudgetedJudge, CostLedger, render_summary, usd
from gatebench.cache import DEFAULT_CACHE_PATH, JudgeCache
from gatebench.data import mtbench
from gatebench.data.profile import profile_votes, render_markdown
from gatebench.env import load_env, provider_settings
from gatebench.evaluation import SealedSplitError, build_records
from gatebench.judges.fake import FakeJudge
from gatebench.judges.openai_compat import OpenAICompatibleJudge
from gatebench.judges.prompts import PROMPT_VERSION, PROMPT_VERSIONS, load_template
from gatebench.judges.verdict import VERDICT_SCHEMA_VERSION
from gatebench.pricing import NANO_PER_USD
from gatebench.run_report import FAKE_BANNER, LIVE_BANNER, summarize_run
from gatebench.run_report import render_markdown as render_run
from gatebench.runner import RunSpec, RunStore, execute_run, items_for_subset
from gatebench.split import item_id

RAW_PATH = Path("data/raw/mtbench/human.parquet")
MANIFEST_PATH = Path("data/manifests/mtbench_human.json")
GPT4_PATH = Path("data/raw/mtbench/gpt4_pair.parquet")
GPT4_MANIFEST_PATH = Path("data/manifests/mtbench_gpt4_pair.json")
CATEGORIES_PATH = Path("data/manifests/mtbench_categories.json")
SPLIT_PATH = Path("data/manifests/mtbench_split.json")
RUNS_DIR = Path("runs")
RUN_DB_PATH = RUNS_DIR / "runs.sqlite"
COST_LEDGER_PATH = RUNS_DIR / "cost_ledger.sqlite"
FAKE_CACHE_PATH = Path("cache/fake_judge_cache.sqlite")  # fake outputs never share the live cache
LIVE_CACHE_PATH = DEFAULT_CACHE_PATH
REPORT_DIR = Path("reports")


def _read_manifest() -> dict | None:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else None


def _fetch(raw: Path, manifest_path: Path, file: str) -> int:
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
    )
    expected = manifest["sha256"] if manifest else None
    if raw.exists() and expected and mtbench.sha256_file(raw) == expected:
        print(f"Already present and verified: {raw} sha256={expected}")
        return 0
    prov = mtbench.download_split(raw, file=file, expected_sha256=expected)
    if manifest is None:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(prov.to_json(), encoding="utf-8")
        print(f"Recorded new manifest {manifest_path} (first download; review and keep it).")
    print(f"Downloaded {raw} ({prov.size_bytes} bytes) sha256={prov.sha256}")
    return 0


def cmd_fetch_mtbench(args: argparse.Namespace) -> int:
    return _fetch(RAW_PATH, MANIFEST_PATH, mtbench.HUMAN_FILE)


def cmd_fetch_gpt4_pair(args: argparse.Namespace) -> int:
    return _fetch(GPT4_PATH, GPT4_MANIFEST_PATH, mtbench.GPT4_PAIR_FILE)


def cmd_profile_mtbench(args: argparse.Namespace) -> int:
    manifest = _read_manifest()
    if manifest is None or not RAW_PATH.exists():
        print("Missing data or manifest; run `gatebench data fetch-mtbench`.", file=sys.stderr)
        return 2
    df = mtbench.load_raw(RAW_PATH, expected_sha256=manifest["sha256"])
    votes = mtbench.normalize_frame(df)
    profile = profile_votes(votes)
    REPORT_DIR.mkdir(exist_ok=True)
    payload = {"provenance": manifest, "profile": profile}
    (REPORT_DIR / "mtbench_profile.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (REPORT_DIR / "mtbench_profile.md").write_text(
        render_markdown(profile, manifest), encoding="utf-8"
    )
    print(f"Validated {len(votes)} rows. Wrote reports/mtbench_profile.{{json,md}}")
    return 0


def cmd_split_mtbench(args: argparse.Namespace) -> int:
    """Write the split manifest once; afterwards only regenerate and compare (never overwrite)."""
    manifest = _read_manifest()
    if manifest is None or not RAW_PATH.exists():
        print("Missing data or manifest; run `gatebench data fetch-mtbench`.", file=sys.stderr)
        return 2
    categories_doc = json.loads(CATEGORIES_PATH.read_text(encoding="utf-8"))
    categories = {int(k): v for k, v in categories_doc["categories"].items()}
    votes = mtbench.normalize_frame(mtbench.load_raw(RAW_PATH, expected_sha256=manifest["sha256"]))
    built = split.build_manifest(
        categories,
        mtbench.eligible_items(votes),
        inputs={"mtbench_human": manifest["sha256"], "categories": categories_doc["sha256"]},
    )
    split.verify_manifest(built)
    if SPLIT_PATH.exists():
        stored = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
        split.verify_manifest(stored)
        if stored != built:
            print("Regenerated split differs from the frozen manifest; refusing.", file=sys.stderr)
            return 1
        print(f"Frozen split verified: {SPLIT_PATH} sha256={stored['manifest_sha256']}")
        return 0
    SPLIT_PATH.write_text(json.dumps(built, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {SPLIT_PATH} counts={built['counts']} sha256={built['manifest_sha256']}")
    return 0


def cmd_baselines_dev(args: argparse.Namespace) -> int:
    """Fit and evaluate B0-B2 on dev only (test stays sealed)."""
    manifest = _read_manifest()
    if manifest is None or not RAW_PATH.exists() or not SPLIT_PATH.exists():
        print("Missing data, manifest or split; run the data commands first.", file=sys.stderr)
        return 2
    split_manifest = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    votes = mtbench.normalize_frame(mtbench.load_raw(RAW_PATH, expected_sha256=manifest["sha256"]))
    pool = build_records(votes, split_manifest, scope="dev_pool")
    dev_eval = build_records(votes, split_manifest, scope="dev_eval")
    report = run_dev_baselines(pool, dev_eval, n_resamples=args.resamples)
    provenance = {
        "dataset": manifest["dataset"],
        "mtbench_sha256": manifest["sha256"],
        "split_sha256": split_manifest["manifest_sha256"],
        "protocol_version": split_manifest["protocol_version"],
    }
    REPORT_DIR.mkdir(exist_ok=True)
    (REPORT_DIR / "baselines_dev.json").write_text(
        json.dumps({"provenance": provenance, **report}, indent=2) + "\n", encoding="utf-8"
    )
    (REPORT_DIR / "baselines_dev.md").write_text(
        render_baselines(report, provenance), encoding="utf-8"
    )
    print(f"Dev pool {len(pool)} items; wrote reports/baselines_dev.{{json,md}}")
    return 0


def _make_fake_judge(mode: str, labels: dict[str, str]):
    if mode == "random":
        return FakeJudge.seeded_random()
    if mode == "always-a":
        return FakeJudge.always("A")
    if mode == "oracle":
        return FakeJudge.from_canonical(labels)
    raise ValueError(mode)


def _live_judge(min_interval_s: float = 0.0) -> OpenAICompatibleJudge:
    load_env()
    settings = provider_settings()
    return OpenAICompatibleJudge(
        base_url=settings.base_url,
        model=settings.model,
        api_key=settings.api_key,
        provider=urlparse(settings.base_url).hostname or "unknown",
        send_seed=settings.send_seed,
        min_interval_s=min_interval_s,
    )


def cmd_judge_run(args: argparse.Namespace) -> int:
    """Run a judge over a dev subset: FAKE by default, REAL with --live (test stays sealed)."""
    if args.live and args.fake_mode:
        print("--live and --fake-mode are exclusive.", file=sys.stderr)
        return 2
    manifest = _read_manifest()
    if manifest is None or not RAW_PATH.exists() or not SPLIT_PATH.exists():
        print("Missing data, manifest or split; run the data commands first.", file=sys.stderr)
        return 2
    split_manifest = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    votes = mtbench.normalize_frame(mtbench.load_raw(RAW_PATH, expected_sha256=manifest["sha256"]))
    try:
        items = items_for_subset(votes, split_manifest, args.subset)
        records = build_records(votes, split_manifest, scope=args.subset)
    except SealedSplitError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 3
    if args.limit is not None:
        items = items[: args.limit]  # first N by item id
        keep = {it.item_id for it in items}
        records = [r for r in records if item_id(r.key) in keep]
    labels = {item_id(r.key): r.label for r in records}
    template = load_template(version=args.prompt_version)
    stamp = f"{datetime.now(UTC):%Y%m%dT%H%M%S}"
    if args.live:
        mode = "live"
        run_id = args.run_id or f"{args.subset}-live-{stamp}"
    else:
        mode = args.fake_mode or "random"
        run_id = args.run_id or f"{args.subset}-fake-{mode}-{stamp}"
    spec = RunSpec(
        run_id=run_id,
        subset=args.subset,
        call_cap=args.cap,
        orders=tuple(int(o) for o in args.orders.split(",")),
        repeats=args.repeats,
        bypass_cache=args.bypass_cache,
    )
    spend = None
    if args.live:
        print(LIVE_BANNER)
        with (
            _live_judge(args.min_interval_s) as live,
            CostLedger(COST_LEDGER_PATH) as ledger,
            RunStore(RUN_DB_PATH) as store,
            JudgeCache(LIVE_CACHE_PATH) as cache,
        ):
            judge = BudgetedJudge(live, ledger)  # unknown price: refused before any call
            before = ledger.committed_nano()
            result = execute_run(spec, items, judge, template, store, cache)
            spend = (ledger.committed_nano() - before) / NANO_PER_USD
    else:
        judge = _make_fake_judge(mode, labels)
        with RunStore(RUN_DB_PATH) as store, JudgeCache(FAKE_CACHE_PATH) as cache:
            result = execute_run(spec, items, judge, template, store, cache)
    info = judge.model_info()
    meta = {
        **spec.to_dict(),
        "status": result.status,
        "resumed": result.resumed,
        "limit": args.limit,
        "provider": info.provider,
        "model_id": info.model_id,
        "kind": info.kind,
        "model_sha256": info.model_sha256,
        "prompt_version": template.version,
        "prompt_sha256": template.sha256,
        "schema_version": VERDICT_SCHEMA_VERSION,
    }
    summary = summarize_run(
        result.calls, records, run_meta=meta, n_resamples=args.resamples, live_spend_usd=spend
    )
    out = RUNS_DIR / run_id
    out.mkdir(parents=True, exist_ok=True)
    with (out / "calls.jsonl").open("w", encoding="utf-8") as fh:
        for call in result.calls:
            fh.write(json.dumps(call, ensure_ascii=False) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(render_run(summary), encoding="utf-8")
    banner = LIVE_BANNER if args.live else FAKE_BANNER
    print(f"{banner}\nRun {run_id}: {result.status}; {len(result.calls)} calls; wrote {out}")
    if spend is not None:
        print(f"Ledger cost of this invocation (paid-tier upper bound): ${spend:.6f}")
    return 0 if result.status == "completed" else 4


def cmd_budget_report(args: argparse.Namespace) -> int:
    """Print the cumulative cost from the persistent ledger (read only)."""
    if not COST_LEDGER_PATH.exists():
        print(f"No cost ledger yet ({COST_LEDGER_PATH}); no live attempt has been made.")
        print(f"Budget cap: {usd(int(HARD_CAP_USD * NANO_PER_USD))}")
        return 0
    with CostLedger(COST_LEDGER_PATH) as ledger:
        print(render_summary(ledger.summary()))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gatebench")
    sub = parser.add_subparsers(dest="group", required=True)
    data = sub.add_parser("data", help="dataset ingestion")
    data_sub = data.add_subparsers(dest="command", required=True)
    data_sub.add_parser("fetch-mtbench", help="download pinned MT-Bench human split").set_defaults(
        func=cmd_fetch_mtbench
    )
    data_sub.add_parser(
        "fetch-gpt4-pair", help="download pinned published GPT-4 judgments (second judge)"
    ).set_defaults(func=cmd_fetch_gpt4_pair)
    data_sub.add_parser("profile-mtbench", help="validate and profile MT-Bench").set_defaults(
        func=cmd_profile_mtbench
    )
    data_sub.add_parser(
        "split-mtbench", help="write (once) or verify the frozen dev/test split manifest"
    ).set_defaults(func=cmd_split_mtbench)
    base = sub.add_parser("baselines", help="deterministic baselines")
    base_sub = base.add_subparsers(dest="command", required=True)
    run_dev = base_sub.add_parser("run-dev", help="fit and evaluate B0-B2 on dev only")
    run_dev.add_argument("--resamples", type=int, default=2000)
    run_dev.set_defaults(func=cmd_baselines_dev)
    judge = sub.add_parser("judge", help="judge runs")
    judge_sub = judge.add_subparsers(dest="command", required=True)
    jr = judge_sub.add_parser("run", help="run the judge (FAKE, or REAL with --live) on dev")
    jr.add_argument("--subset", required=True)
    jr.add_argument("--fake-mode", choices=["random", "always-a", "oracle"])  # default random
    jr.add_argument("--live", action="store_true", help="REAL provider calls from .env")
    jr.add_argument("--limit", type=int, help="only the first N items of the subset")
    jr.add_argument(
        "--min-interval-s", type=float, default=0.0, help="live: seconds between request starts"
    )
    jr.add_argument("--prompt-version", choices=PROMPT_VERSIONS, default=PROMPT_VERSION)
    jr.add_argument("--run-id")
    jr.add_argument("--cap", type=int, default=200)
    jr.add_argument("--orders", default="1,2")
    jr.add_argument("--repeats", type=int, default=1)
    jr.add_argument("--bypass-cache", action="store_true")
    jr.add_argument("--resamples", type=int, default=2000)
    jr.set_defaults(func=cmd_judge_run)
    budget = sub.add_parser("budget", help="dollar budget")
    budget_sub = budget.add_subparsers(dest="command", required=True)
    budget_sub.add_parser("report", help="cumulative cost from the ledger").set_defaults(
        func=cmd_budget_report
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
