"""Versioned prompt templates and rendering of MT-Bench items into judge messages.

Untrusted text (questions, answers) is inserted in a single pass. Placeholders inside the
data are never expanded, and marker-like text inside the data is neutralised so it cannot
close a data block early.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from importlib import resources

from gatebench.contracts import Preference
from gatebench.data.mtbench import Message, judged_answer

PROMPT_VERSION = "mtbench-pairwise-v2"  # default
_TEMPLATE_FILES = {
    "mtbench-pairwise-v2": "mtbench_pairwise_v2.txt",  # G4: states the length limits in numbers
    "mtbench-pairwise-v3": "mtbench_pairwise_v3.txt",  # G6: when to choose TIE
    "mtbench-pairwise-v4": "mtbench_pairwise_v4.txt",  # G7.2: check first, then compare
    "mtbench-pairwise-v4-ref": "mtbench_pairwise_v4_ref.txt",  # G7.2: v4 + reference note
}
PROMPT_VERSIONS = tuple(_TEMPLATE_FILES)
MAX_RENDERED_CHARS = 32_000

_SECTION = re.compile(r"^@@ (SYSTEM|USER_TURN1|USER_TURN2) @@\n", re.MULTILINE)
_PLACEHOLDER = re.compile(r"<<(QUESTION_[12]|ANSWER_[AB]_[12]|REFERENCE)>>")
_MARKER = re.compile(r"\[(\s*)(BEGIN|END)(\s+UNTRUSTED)", re.IGNORECASE)


@dataclass(frozen=True)
class PromptTemplate:
    version: str
    sha256: str
    system: str
    user_turn1: str
    user_turn2: str


def load_template(text: str | None = None, version: str = PROMPT_VERSION) -> PromptTemplate:
    if text is None:
        if version not in _TEMPLATE_FILES:
            raise ValueError(f"unknown prompt version {version!r}")
        path = resources.files("gatebench.judges") / "templates" / _TEMPLATE_FILES[version]
        text = path.read_text(encoding="utf-8")
    parts = _SECTION.split(text)
    sections = dict(zip(parts[1::2], parts[2::2], strict=True))
    if set(sections) != {"SYSTEM", "USER_TURN1", "USER_TURN2"}:
        raise ValueError(f"template sections missing: {sorted(sections)}")
    return PromptTemplate(
        version=version,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        system=sections["SYSTEM"].strip(),
        user_turn1=sections["USER_TURN1"].strip(),
        user_turn2=sections["USER_TURN2"].strip(),
    )


def neutralise(text: str) -> str:
    """Stop untrusted text from imitating block markers ('[END UNTRUSTED ...')."""
    return _MARKER.sub(lambda m: f"[{m.group(1)}{m.group(2)}-ESCAPED{m.group(3)}", text)


def _fill(template: str, values: dict[str, str]) -> str:
    # Single pass over the template only: inserted data is never re-scanned.
    return _PLACEHOLDER.sub(lambda m: neutralise(values[m.group(1)]), template)


@dataclass(frozen=True)
class RenderedPrompt:
    messages: tuple[dict[str, str], ...]
    answer_a: str  # judged-turn answer shown in slot A (for evidence verification)
    answer_b: str
    order: int
    n_chars: int


def render_item(
    template: PromptTemplate,
    conv_first: tuple[Message, ...],
    conv_second: tuple[Message, ...],
    turn: int,
    order: int,
    reference: str = "",
) -> RenderedPrompt:
    """Order 1 = canonical FIRST model in slot A; order 2 = swapped."""
    if ("<<REFERENCE>>" in template.user_turn1) != bool(reference):
        raise ValueError(f"{template.version}: template and reference note do not match")
    if order not in (1, 2):
        raise ValueError("order must be 1 or 2")
    if turn not in (1, 2):
        raise ValueError("turn must be 1 or 2")
    conv_a, conv_b = (conv_first, conv_second) if order == 1 else (conv_second, conv_first)
    questions = [m.content for m in conv_a if m.role == "user"]
    values = {
        "QUESTION_1": questions[0],
        "QUESTION_2": questions[1] if len(questions) > 1 else "",
        "ANSWER_A_1": judged_answer(conv_a, 1),
        "ANSWER_B_1": judged_answer(conv_b, 1),
        "REFERENCE": reference,
    }
    if turn == 2:
        values["ANSWER_A_2"] = judged_answer(conv_a, 2)
        values["ANSWER_B_2"] = judged_answer(conv_b, 2)
    user = _fill(template.user_turn1 if turn == 1 else template.user_turn2, values)
    messages = ({"role": "system", "content": template.system}, {"role": "user", "content": user})
    return RenderedPrompt(
        messages=messages,
        answer_a=judged_answer(conv_a, turn),
        answer_b=judged_answer(conv_b, turn),
        order=order,
        n_chars=sum(len(m["content"]) for m in messages),
    )


_CANONICAL = {
    1: {Preference.A: "FIRST", Preference.B: "SECOND", Preference.TIE: "TIE"},
    2: {Preference.A: "SECOND", Preference.B: "FIRST", Preference.TIE: "TIE"},
}


def to_canonical(preference: Preference, order: int) -> str:
    """Map a presentation-order preference back to the canonical item label."""
    return _CANONICAL[order][preference]
