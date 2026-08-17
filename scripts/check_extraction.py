"""Run lab-report extraction across every fixture and check it against ground truth.

Each fixture's filename encodes the eGFR it was built with (``lab_04_egfr17_*``),
so this is a real check, not a demo: the extracted value is compared against what
the generator actually printed on the page. ``lab_07_egfr_not_reported`` expects
None — transcribing a number there would be a fabrication, and the loudest kind
of failure this project can have.

Run:  .venv/Scripts/python.exe scripts/check_extraction.py
"""

from __future__ import annotations

import re
import sys

from nephropath.config import FIXTURE_REPORTS
from nephropath.lab_report import extract_from_pdf


def expected_egfr(slug: str) -> float | None:
    """The eGFR the generator printed on this fixture, read from its filename."""
    if "not_reported" in slug:
        return None
    match = re.search(r"egfr(\d+)", slug)
    return float(match.group(1)) if match else None


def main() -> int:
    reports = sorted(FIXTURE_REPORTS.glob("*.pdf"))
    if not reports:
        print(f"No fixtures in {FIXTURE_REPORTS}. Run scripts/generate_fixture_reports.py first.")
        return 1

    print(f"Checking extraction across {len(reports)} fixture reports\n")
    header = f"{'REPORT':<32} {'eGFR':>6} {'WANT':>6} {'CREAT':>6} {'K+':>5} {'HbA1c':>6}  VERDICT"
    print(header)
    print("-" * len(header))

    failures = 0
    for path in reports:
        result = extract_from_pdf(path)
        v = result.values
        want = expected_egfr(path.stem)

        egfr_ok = v.egfr == want
        verdict_bits = []
        if not egfr_ok:
            verdict_bits.append(f"eGFR MISMATCH (got {v.egfr!r}, want {want!r})")
        if result.unverified:
            verdict_bits.append("UNVERIFIED: " + ", ".join(result.unverified))
        verdict = "  ".join(verdict_bits) if verdict_bits else "ok"

        if verdict_bits:
            failures += 1

        def fmt(value: float | None) -> str:
            return "-" if value is None else f"{value:g}"

        print(
            f"{path.stem:<32} {fmt(v.egfr):>6} {fmt(want):>6} "
            f"{fmt(v.creatinine):>6} {fmt(v.potassium):>5} {fmt(v.hba1c):>6}  {verdict}"
        )

    print()
    if failures:
        print(f"{failures} of {len(reports)} reports had a problem.")
        return 1
    print(f"All {len(reports)} reports extracted correctly, every value verified against its source.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
