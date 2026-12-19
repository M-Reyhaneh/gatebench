"""Verified token prices, one row per (provider host, model id).

Every row was copied from the provider's official pricing page on the date it records. A model
that is not listed has no known price, and live calls to it are refused (fail closed).

Money is kept as integer nano-USD (1e-9 USD) so sums in the ledger are exact.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

NANO_PER_USD = 10**9
_NANO_PER_TOKEN_PER_USD_PER_MTOK = NANO_PER_USD // 10**6  # $1 per 1M tokens = 1000 nano-USD/token


class UnknownPriceError(LookupError):
    pass


@dataclass(frozen=True)
class Price:
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal  # includes thinking/reasoning tokens where the page says so
    tier: str
    source: str
    verified_on: str  # date the price was read on the official page

    @property
    def input_nano_per_token(self) -> int:
        return _to_nano_per_token(self.input_usd_per_mtok)

    @property
    def output_nano_per_token(self) -> int:
        return _to_nano_per_token(self.output_usd_per_mtok)

    def cost_nano(self, input_tokens: int, output_tokens: int) -> int:
        return input_tokens * self.input_nano_per_token + output_tokens * self.output_nano_per_token


def _to_nano_per_token(usd_per_mtok: Decimal) -> int:
    value = usd_per_mtok * _NANO_PER_TOKEN_PER_USD_PER_MTOK
    if value != value.to_integral_value():
        raise ValueError(f"price {usd_per_mtok} is finer than 1 nano-USD per token")
    return int(value)


GEMINI_PRICING_URL = "https://aistudio.google.com/docs/pricing"  # ai.google.dev redirects here

PRICES: dict[tuple[str, str], Price] = {
    # Free Tier is "Free of charge"; the Paid Tier price is recorded as an upper bound so the
    # cap stays meaningful even while the real bill is $0 (user decision B, 2026-12-19).
    ("generativelanguage.googleapis.com", "gemini-3.5-flash-lite"): Price(
        input_usd_per_mtok=Decimal("0.30"),
        output_usd_per_mtok=Decimal("2.50"),
        tier="paid (upper bound; Free Tier is billed $0)",
        source=GEMINI_PRICING_URL,
        verified_on="2026-12-19",
    ),
}


def price_for(provider: str, model_id: str) -> Price:
    try:
        return PRICES[(provider, model_id)]
    except KeyError:
        raise UnknownPriceError(
            f"no verified price for {model_id!r} at {provider!r}; add it to pricing.PRICES"
            " from the official pricing page (with date) before making live calls"
        ) from None
