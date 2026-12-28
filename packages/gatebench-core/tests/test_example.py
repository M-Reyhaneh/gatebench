"""The non-shop example: a repaired reader passes, a reader that misreads amounts does not."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "examples"))
import invoice_fields


def test_repaired_reader_passes():
    report = invoice_fields.compare("v1", "v2")
    assert (report.n_cases, report.n_families) == (100, 20)
    assert report.counts["v1"]["major"] == 25  # v1 cannot read dates such as "3 Mar 2026"
    assert (report.quality, report.regression, report.decision) == ("MET", "NOT_WORSE", "PASS")


def test_reader_that_misreads_amounts_fails():
    report = invoice_fields.compare("v2", "v3")
    assert report.counts["v3"]["critical"] == 20  # the 4 layouts with amounts such as 1.234,50
    assert (report.quality, report.regression, report.decision) == ("NOT_MET", "WORSE", "FAIL")
    assert all(case.startswith("INV-eu-") for case in report.new_serious)
