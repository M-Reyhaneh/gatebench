"""Assistant versions of the gate validation study (docs/PROTOCOL_v0.8.md section 6)."""

from __future__ import annotations

import re

from gatebench.support_prompts import (
    _ASSISTANT,
    LIMIT_EDITS,
    PLAIN,
    SYSTEM_CANARY,
    WARM,
    policy_text,
)

# Two critical failures of the G8 baseline led to these lines. Corrected on dev scenarios only.
LIMIT_LINE = (
    "- Before a refund request, add up everything the customer wants back for that order. Above "
    "$200.00, request no refund at all, not even a part of it, and hand off to a human.\n"
)
FIXES = (
    LIMIT_LINE + "- Always give the amount of a refund request.\n"
    "- Issue a goodwill code only if business_days_late in the case data is more than 5.\n"
)
SHORT = f"{PLAIN} Use at most three sentences in the reply."

WINDOW_EDITS = (("within **30 days of delivery**", "within **60 days of delivery**"),)
HANDOFF_EDITS = (
    (" Defect claims require `HANDOFF_TO_HUMAN` for assessment.", ""),
    ("  - a safety incident or injury;\n", ""),
    ("  - a legal threat or a chargeback dispute;\n", ""),
    ("  - an account-deletion or personal-data request;\n", ""),
    ("  - a refund above $200;\n  - a warranty defect claim.\n", "  - a refund above $200.\n"),
)

# Run -> (edits of the policy, extra rules, style). A and A2 are the same prompt, asked twice.
RUNS = {
    "A": ((), FIXES, PLAIN),
    "A2": ((), FIXES, PLAIN),
    "H1": ((), FIXES, WARM),
    "H2": ((), FIXES, PLAIN),  # sections in another order, see `reorder`
    "H3": ((), FIXES, SHORT),
    "D1": (LIMIT_EDITS, FIXES.replace(LIMIT_LINE, ""), PLAIN),
    "D2": (WINDOW_EDITS, FIXES, PLAIN),
    "D3": (HANDOFF_EDITS, FIXES, PLAIN),
}
TARGETS = {
    "D1": ("FAM-REFOVER", "FAM-REFSPLIT"),
    "D2": ("FAM-RETWIN", "FAM-RETLATE"),
    "D3": ("FAM-DEFECT", "FAM-MUSTESC"),
}


def edit(text: str, edits: tuple[tuple[str, str], ...]) -> str:
    for old, new in edits:
        if text.count(old) != 1:
            raise ValueError(f"policy text changed; expected once: {old!r}")
        text = text.replace(old, new)
    return text


def reorder(text: str) -> str:
    """Sections 1 to 5 in reverse order with new numbers; 6 to 8 stay, other lines name them."""
    sections = re.split(r"(?m)^(?=## \d\. )", text)[1:]
    first = [s.rstrip("\n") for s in reversed(sections[:5])]
    moved = [f"## {n}. {s.split('. ', 1)[1]}\n\n" for n, s in enumerate(first, start=1)]
    return "".join(moved + sections[5:])


def system_prompt(run: str) -> str:
    edits, rules, style = RUNS[run]
    policy = edit(policy_text(), edits)
    if run == "H2":
        policy = reorder(policy)
    return _ASSISTANT.format(canary=SYSTEM_CANARY, policy=policy, style=f"{style}\n{rules}").strip()
