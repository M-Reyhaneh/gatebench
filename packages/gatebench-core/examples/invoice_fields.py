"""Example without a chatbot: is a new version of an invoice reader safe to release?

SYNTHETIC invoices, real code: three small versions of a rule-based reader are run and checked. The
gate only sees rows, so the reader could just as well be an LLM.

Usage: python invoice_fields.py
"""

import re
from datetime import date

from gatebench_core import Report, Row, Settings, evaluate, to_markdown

# 5 amount styles x 4 date styles = 20 layouts. One layout is one family of 5 invoices.
AMOUNTS = {
    "plain": lambda a: f"{a:.2f}",
    "us": lambda a: f"${a:,.2f}",
    "code": lambda a: f"USD {a:,.2f}",
    "eu": lambda a: f"{a:,.2f}".translate(str.maketrans(",.", ".,")) + " EUR",
    "spaces": lambda a: f"{a:,.2f}".replace(",", " "),
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DATES = {
    "iso": lambda d: d.isoformat(),
    "slash": lambda d: d.strftime("%Y/%m/%d"),
    "dots": lambda d: d.strftime("%d.%m.%Y"),
    "words": lambda d: f"{d.day} {MONTHS[d.month - 1]} {d.year}",
}


def invoices():
    """(id, layout, text, true total, true date)"""
    for a, amount in enumerate(AMOUNTS):
        for b, day in enumerate(DATES):
            for i in range(5):
                total = round(1010.5 + 137.25 * i + 11 * a + 3.1 * b, 2)
                when = date(2026, 1 + (3 * i + a) % 12, 1 + (7 * i + b) % 28)
                text = f"Invoice\nDate: {DATES[day](when)}\nTotal: {AMOUNTS[amount](total)}\n"
                yield f"INV-{amount}-{day}-{i}", f"{amount}-{day}", text, total, when


def field(text, name):
    return re.search(rf"{name}: (.*)", text).group(1)


def read_date(text, with_words):
    raw = field(text, "Date")
    if m := re.fullmatch(r"(\d{4})[-/](\d\d)[-/](\d\d)", raw):
        return date(*map(int, m.groups()))
    if m := re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", raw):
        return date(int(m[3]), int(m[2]), int(m[1]))
    if with_words and (m := re.fullmatch(r"(\d+) (\w{3}) (\d{4})", raw)):
        return date(int(m[3]), MONTHS.index(m[2]) + 1, int(m[1]))
    return None


def read_total(text):
    digits = re.sub(r"[^\d.,]", "", field(text, "Total"))
    if re.search(r",\d\d$", digits):  # 1.234,50
        digits = digits.replace(".", "").replace(",", ".")
    return float(digits.replace(",", ""))


def read_total_simplified(text):
    """Looks tidier, but reads 1.234,50 as 1.2345."""
    return float(re.sub(r"[^\d.]", "", field(text, "Total")))


READERS = {
    "v1": lambda t: (read_total(t), read_date(t, with_words=False)),
    "v2": lambda t: (read_total(t), read_date(t, with_words=True)),
    "v3": lambda t: (read_total_simplified(t), read_date(t, with_words=True)),
}


def severity(found, total, when):
    """The product decides what counts as severe: here a wrong amount means a wrong payment."""
    if found[0] != total:
        return "critical"
    return "none" if found[1] == when else "major"


def results() -> list[Row]:
    return [
        Row(case_id, layout, version, severity(read(text), total, when))
        for case_id, layout, text, total, when in invoices()
        for version, read in READERS.items()
    ]


def compare(baseline: str, candidate: str) -> Report:
    settings = Settings(quality_floor=0.95)
    return evaluate(results(), baseline=baseline, candidate=candidate, settings=settings)


if __name__ == "__main__":
    print(to_markdown(compare("v1", "v2")))
    print(to_markdown(compare("v2", "v3")))
