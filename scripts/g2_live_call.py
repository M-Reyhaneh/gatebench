"""Stage G2: ONE real judge call on one dev item (REAL network call, not a test).

Usage: uv run python scripts/g2_live_call.py

Reads LLM_BASE_URL, LLM_MODEL and LLM_API_KEY from .env. Makes exactly one provider attempt
(max_retries=0) so a failure does not use up the free daily quota. The attempt goes through
the dollar budget (stage G3): it is refused before sending if the cap would be exceeded, and
its cost is recorded in runs/cost_ledger.sqlite. The call record (without
the key) is written to reports/live/, which is git-ignored.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from gatebench.budget import BudgetedJudge, BudgetExceeded, CostLedger, render_summary
from gatebench.cli import COST_LEDGER_PATH, MANIFEST_PATH, RAW_PATH, SPLIT_PATH
from gatebench.data import mtbench
from gatebench.env import load_env, provider_settings
from gatebench.judges.base import GenerationSettings, JudgeRequest, call_judge
from gatebench.judges.openai_compat import OpenAICompatibleJudge
from gatebench.judges.prompts import load_template, render_item
from gatebench.judges.verdict import verdict_json_schema
from gatebench.runner import call_to_dict, items_for_subset

SUBSET = "smoke"  # dev items only; test subsets stay sealed
OUT_DIR = Path("reports/live")


class _KeepMeta:
    """Delegates to the judge and keeps provider_meta (e.g. the served model) for the log."""

    def __init__(self, judge: OpenAICompatibleJudge):
        self._judge = judge
        self.meta: dict = {}

    def model_info(self):
        return self._judge.model_info()

    def complete(self, request: JudgeRequest):
        raw = self._judge.complete(request)
        self.meta = raw.provider_meta
        return raw


def main() -> int:
    load_env()
    settings = provider_settings()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    split_manifest = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))
    votes = mtbench.normalize_frame(mtbench.load_raw(RAW_PATH, expected_sha256=manifest["sha256"]))
    item = items_for_subset(votes, split_manifest, SUBSET)[0]

    template = load_template()
    rendered = render_item(template, item.conv_first, item.conv_second, turn=item.key[3], order=1)
    request = JudgeRequest(
        item_id=item.item_id,
        order=1,
        messages=rendered.messages,
        answer_a=rendered.answer_a,
        answer_b=rendered.answer_b,
        settings=GenerationSettings(),
        prompt_version=template.version,
        prompt_sha256=template.sha256,
        json_schema=verdict_json_schema(),
    )

    provider = urlparse(settings.base_url).hostname or "unknown"
    print(f"REAL CALL -> {provider} model={settings.model} item={item.item_id}")
    with (
        OpenAICompatibleJudge(
            base_url=settings.base_url,
            model=settings.model,
            api_key=settings.api_key,
            provider=provider,
            send_seed=settings.send_seed,
        ) as judge,
        CostLedger(COST_LEDGER_PATH) as ledger,
    ):
        recorder = _KeepMeta(judge)
        try:
            # Unknown price: UnknownPriceError. Over the cap: BudgetExceeded, before sending.
            call = call_judge(BudgetedJudge(recorder, ledger), request, max_retries=0)
        except BudgetExceeded as exc:
            print(f"REFUSED before sending: {exc}")
            return 2
        budget_summary = ledger.summary()

    record = {**call_to_dict(call), "provider_meta": recorder.meta}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"g2_live_call_{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"outcome={call.outcome.status.value} error={call.error_category}")
    print(f"served_model={recorder.meta.get('served_model')}")
    print(f"latency_ms={call.latency_ms}")
    print(f"tokens in/out={call.prompt_tokens}/{call.completion_tokens}")
    print(f"wrote {out}")
    print(f"--- budget ({COST_LEDGER_PATH}) ---")
    print(render_summary(budget_summary))
    print("--- raw model output (untrusted) ---")
    print(call.raw_text if call.raw_text is not None else f"<none> {call.outcome.detail}")
    return 0 if call.raw_text is not None else 1


if __name__ == "__main__":
    sys.exit(main())
