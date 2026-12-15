"""One function that does the whole job for a month. build.py and app.py both call it."""
from dataclasses import dataclass

import pandas as pd

from . import checks, config, data, metrics


@dataclass
class Result:
    month: int
    checks: list
    ok: bool                      # False if any check failed
    summary: pd.DataFrame = None  # as shown in the report (None when not ok)
    trend: pd.DataFrame = None
    months_in_file: list = None


def parse_month(text):
    """Accept 2026-10, 202610 or 2026/10."""
    digits = "".join(ch for ch in str(text) if ch.isdigit())
    if len(digits) != 6 or not 1 <= int(digits[4:]) <= 12:
        raise ValueError(f"'{text}' is not a month. Write it like 2026-10.")
    return int(digits)


def run(month, data_path=config.DATA_FILE, apply_fixes=True):
    raw, labels = data.load_raw(data_path)
    return run_on(raw, labels, month, apply_fixes)


def run_on(raw, labels, month, apply_fixes=True):
    """Clean, check, then calculate. Figures are only produced when no check fails."""
    clean, log = data.clean(raw, apply_fixes)
    valid_codes = data.load_dictionary()
    results = checks.run_data_checks(raw, clean, labels, valid_codes, log, month)
    months = sorted(clean["wave_month"].dropna().astype(int).unique())
    if any(c.status == checks.FAIL for c in results):
        return Result(month, results, ok=False, months_in_file=months)

    results += checks.run_figure_checks(metrics.summary_raw(clean, month), clean, month)
    if any(c.status == checks.FAIL for c in results):
        return Result(month, results, ok=False, months_in_file=months)

    return Result(month, results, ok=True, summary=metrics.summary(clean, month),
                  trend=metrics.trend(clean, month), months_in_file=months)
