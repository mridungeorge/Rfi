"""Checks that run every month before anyone sees a figure.

Each check returns PASS, WARN or FAIL with a plain-words message and a next step.
  FAIL = the report is not built. Someone has to decide something.
  WARN = the report is built, but read this before it goes to the client.

Data checks look at the months the report uses (report month and the 14 before it).
Figure checks look at the calculated Summary and only run if the data checks pass.
"""
from dataclasses import dataclass

import openpyxl
import pandas as pd

from . import config, metrics

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


@dataclass
class Check:
    name: str
    status: str
    message: str
    action: str = ""


def _months_used(month):
    n = config.TREND_PERIODS + config.ROLLING_MONTHS - 1      # 15 months
    return [metrics.shift_month(month, -i) for i in range(n)]


def _ml(m):
    return metrics.month_label(m)


# ---- data checks ------------------------------------------------------------------------
def check_columns(raw, valid_codes):
    needed = {"resp_id", "wave_month", "int_date", "main_bank", "nps_rec", "sat_overall", "weight"}
    missing = sorted(needed - set(raw.columns))
    if missing:
        return Check("Columns", FAIL, f"The file is missing: {', '.join(missing)}.",
                     "Ask the supplier for a corrected file. Do not build until it arrives.")
    return Check("Columns", PASS, "All the variables the report needs are in the file.")


def check_month_present(clean, month):
    in_file = set(clean["wave_month"].dropna().astype(int))
    if month not in in_file:
        return Check("Report month", FAIL,
                     f"There are no interviews for {_ml(month)} in this file "
                     f"(it runs {_ml(min(in_file))} to {_ml(max(in_file))}).",
                     "Check you have the right file and the right month.")
    gaps = [m for m in _months_used(month) if m not in in_file]
    if gaps:
        return Check("Report month", WARN,
                     f"{_ml(month)} is in the file, but {len(gaps)} earlier month(s) the report "
                     f"needs are not (earliest missing: {_ml(min(gaps))}). Those cells show 'n/a'.",
                     "Fine for an early month. If a recent month is missing, ask the supplier.")
    return Check("Report month", PASS,
                 f"{_ml(month)} and the 14 months before it are all in the file.")


def check_key_blanks(clean, month):
    d = clean[clean["wave_month"].isin(_months_used(month)) | clean["wave_month"].isna()]
    blanks = {c: int(d[c].isna().sum()) for c in ["resp_id", "wave_month", "main_bank", "weight", "int_date"]}
    bad = {c: n for c, n in blanks.items() if n}
    if bad:
        return Check("Blank key fields", FAIL,
                     "Some interviews have blanks where there must be a value: "
                     + ", ".join(f"{c} ({n} rows)" for c, n in bad.items()) + ".",
                     "Ask the supplier to complete or remove these interviews.")
    return Check("Blank key fields", PASS, "No blanks in respondent ID, month, date, main bank or weight.")


def check_duplicates(raw, clean, log, month):
    """Each respondent counts once."""
    used = _months_used(month)
    removed = log.duplicates_removed
    removed = removed[removed["wave_month"].isin(used)] if len(removed) else removed
    d = clean[clean["wave_month"].isin(used)]
    still = d[d["resp_id"].duplicated(keep=False)]
    if len(still):
        ids = still["resp_id"].nunique()
        dates = sorted(still["int_date"].dt.strftime("%d %b %Y").dropna().unique())
        exact = int(still.duplicated(keep="first").sum())
        kind = (f"{exact} rows are exact copies of another row"
                if exact else "the copies have different answers, so we cannot tell which is right")
        return Check("One row per respondent", FAIL,
                     f"{ids} respondents appear more than once ({len(still)} rows; {kind}). "
                     f"Interview dates involved: {', '.join(dates[:6])}{'...' if len(dates) > 6 else ''}. "
                     "Counting people twice changes every figure.",
                     "Ask the supplier which rows are correct, or rebuild with the fixes switched on "
                     "if they are exact copies.")
    if len(removed):
        dates = sorted(removed["int_date"].dt.strftime("%d %b %Y").unique())
        by_month = removed.groupby(removed["wave_month"].astype(int)).size()
        where = ", ".join(f"{n} in {_ml(m)}" for m, n in by_month.items())
        return Check("One row per respondent", WARN,
                     f"{len(removed)} interviews were in the file twice ({where}; interview dates "
                     f"{', '.join(dates)}). The second copies were identical and have been removed.",
                     "Tell the supplier and ask for a corrected file, so the file and the report agree.")
    return Check("One row per respondent", PASS, "Every respondent appears once.")


def check_codes(clean, labels, valid_codes, log, month):
    """Every answer code must be in the data dictionary (after approved recodes)."""
    d = clean[clean["wave_month"].isin(_months_used(month))]
    problems = []
    for var, valid in valid_codes.items():
        if var not in d.columns:
            continue
        odd = d[d[var].notna() & ~d[var].isin(valid)]
        for code, g in odd.groupby(var):
            label = labels.get(var, {}).get(code, "no label in the file")
            months = sorted(g["wave_month"].astype(int).unique())
            problems.append(f"{var} has code {code:g} ('{label}') on {len(g)} interviews in "
                            f"{', '.join(_ml(m) for m in months)}")
    if problems:
        return Check("Answer codes", FAIL,
                     "The file contains codes that are not in the data dictionary: " + "; ".join(problems)
                     + ". These people are not counted in any brand row.",
                     "Find out from the supplier what the code means. If it belongs to an existing "
                     "brand, add it to RECODES in tracker/config.py; if it is a new brand, the report "
                     "layout needs a decision.")
    applied = [r for r in log.recodes_applied if set(r[4]) & set(_months_used(month))]
    if applied:
        text = "; ".join(f"{var} code {old:g} counted as code {new:g} on {n} interviews"
                         for var, old, new, n, _ in applied)
        return Check("Answer codes", WARN, f"Approved recodes were applied: {text}.",
                     "Nothing to do if the recode in tracker/config.py is still right. "
                     "Ask the supplier to confirm which code they will send from now on.")
    return Check("Answer codes", PASS, "Every answer code is in the data dictionary.")


def check_dates(clean, month):
    d = clean[clean["wave_month"].isin(_months_used(month))]
    date_month = d["int_date"].dt.year * 100 + d["int_date"].dt.month
    off = d[date_month != d["wave_month"]]
    if len(off):
        months = sorted(off["wave_month"].astype(int).unique())
        return Check("Interview dates", FAIL,
                     f"{len(off)} interviews have a date outside the month they are counted in "
                     f"({', '.join(_ml(m) for m in months)}).",
                     "Ask the supplier whether the date or the month is wrong.")
    return Check("Interview dates", PASS, "Every interview date falls in the month it is counted in.")


def check_sample_size(clean, month):
    n = int((clean["wave_month"] == month).sum())
    target, tol = config.TARGET_INTERVIEWS, config.SAMPLE_TOLERANCE
    if abs(n - target) > target * tol:
        return Check("Sample size", FAIL,
                     f"{_ml(month)} has {n} interviews. The agreed target is {target}, so this is "
                     f"{n - target:+d} ({(n - target) / target:+.0%}).",
                     "Check for interviews sent twice or a partial upload, then ask the supplier. "
                     "If the target really changed, update TARGET_INTERVIEWS in tracker/config.py.")
    return Check("Sample size", PASS, f"{_ml(month)} has {n} interviews against a target of {target}.")


def check_weights(clean, month):
    d = clean[clean["wave_month"].isin(_months_used(month))]
    if (d["weight"] <= 0).any():
        return Check("Weights", FAIL, f"{int((d['weight'] <= 0).sum())} interviews have a zero or negative weight.",
                     "Ask the supplier to re-run the weighting.")
    means = d.groupby(d["wave_month"].astype(int))["weight"].mean()
    off = means[(means - 1).abs() > config.WEIGHT_MEAN_TOLERANCE]
    if len(off):
        text = ", ".join(f"{_ml(m)} averages {v:.3f}" for m, v in off.items())
        return Check("Weights", FAIL,
                     f"Weights should average 1.00 within each month, but {text}. "
                     "The weighting was probably run on a different set of interviews from the ones in the file.",
                     "Ask the supplier to re-run the weighting on the final set of interviews.")
    top = d.loc[d["wave_month"] == month, "weight"].max()
    if top > config.MAX_WEIGHT:
        return Check("Weights", WARN, f"The largest weight in {_ml(month)} is {top:.1f}: one person counts as {top:.1f}.",
                     "Ask the supplier whether weights should be capped.")
    return Check("Weights", PASS, f"Weights average 1.00 in every month (largest in {_ml(month)}: {top:.2f}).")


def check_brands_present(clean, month):
    """A brand that had customers last month and has none this month is a data problem, not a result."""
    prev = metrics.shift_month(month, -1)
    gone, shrunk = [], []
    for label, code in config.BRANDS:
        if code is None:
            continue
        now = int(((clean["wave_month"] == month) & (clean["main_bank"] == code)).sum())
        before = int(((clean["wave_month"] == prev) & (clean["main_bank"] == code)).sum())
        last3 = [metrics.shift_month(month, -i) for i in (1, 2, 3)]
        avg3 = ((clean["wave_month"].isin(last3)) & (clean["main_bank"] == code)).sum() / 3
        if now == 0 and before > 0:
            gone.append(f"{label} (code {code}) has no customers in {_ml(month)} but had {before} in {_ml(prev)}")
        elif avg3 and now < avg3 * config.BASE_DROP_WARN:
            shrunk.append(f"{label} has {now} customers against an average of {avg3:.0f} over the previous three months")
    if gone:
        return Check("Brands present", FAIL, "; ".join(gone) + ". A whole brand does not vanish in a month.",
                     "Look for a new or changed code at main_bank (a rename or a re-code by the supplier).")
    if shrunk:
        return Check("Brands present", WARN, "; ".join(shrunk) + ".", "Check with the supplier before sending.")
    return Check("Brands present", PASS, "Every brand has customers this month, in line with recent months.")


def check_dont_know(clean, month):
    d = clean[clean["wave_month"] == month]
    rate = (~d["nps_rec"].between(0, 10)).mean()
    if rate > config.DK_RATE_WARN:
        return Check("Don't know rate", WARN,
                     f"{rate:.0%} of {_ml(month)} respondents gave no 0 to 10 score at the NPS question.",
                     "Ask the supplier whether the question or its routing changed.")
    return Check("Don't know rate", PASS, f"{rate:.1%} gave no 0 to 10 score at the NPS question (left out of NPS).")


# ---- figure checks ----------------------------------------------------------------------
def check_arithmetic(raw_summary, clean, month):
    problems = []
    for r in raw_summary.to_dict("records"):
        if r["base"] == 0:
            continue
        if abs(r["promoters"] + r["passives"] + r["detractors"] - 100) > 0.01:
            problems.append(f"{r['brand']}: promoters, passives and detractors do not add to 100%")
        if not -100 <= r["nps"] <= 100:
            problems.append(f"{r['brand']}: NPS is outside -100 to +100")
    brand_bases = sum(r["base"] for r in raw_summary.to_dict("records") if r["brand"] != "Total market")
    d = clean[(clean["wave_month"] == month) & clean["nps_rec"].between(0, 10)]
    other = int((~d["main_bank"].isin([c for _, c in config.BRANDS if c is not None])).sum())
    total = int(raw_summary.loc[raw_summary["brand"] == "Total market", "base"].iloc[0])
    if brand_bases + other != total:
        problems.append(f"brand bases ({brand_bases}) plus Other ({other}) do not add to the total base ({total})")
    if problems:
        return Check("Figures add up", FAIL, "; ".join(problems) + ".", "This is a bug in the code. Do not send.")
    return Check("Figures add up", PASS,
                 "Promoters, passives and detractors add to 100% in every row; brand bases plus Other equal the total.")


def check_small_bases(raw_summary):
    small = [f"{r['brand']} (base {r['base']})" for r in raw_summary.to_dict("records") if r["base"] < config.MIN_BASE]
    if small:
        return Check("Small bases", WARN, f"Shown as * because the base is under {config.MIN_BASE}: {', '.join(small)}.",
                     "Expected for a small brand. If the brand is usually bigger, look at 'Brands present'.")
    return Check("Small bases", PASS, f"Every row has a base of {config.MIN_BASE} or more.")


def check_movement(raw_summary, month):
    """Is any month-on-month NPS change bigger than sampling alone would produce?"""
    big, lines = [], []
    for r in raw_summary.to_dict("records"):
        if r["prev_nps"] is None or r["nps"] is None or min(r["base"], r["prev_base"]) < config.MIN_BASE:
            continue
        change = r["nps"] - r["prev_nps"]
        margin = (r["margin"] ** 2 + r["prev_margin"] ** 2) ** 0.5
        if abs(change) > margin:
            big.append(f"{r['brand']} {change:+.1f} (more than the ±{margin:.0f} that sampling explains)")
        if r["brand"] == config.BRANDS[0][0]:
            lines.append(f"{r['brand']} moved {change:+.1f}; anything within ±{margin:.0f} can be sampling alone")
    if big:
        return Check("Month-on-month movement", WARN, "Unusually large NPS changes: " + "; ".join(big) + ".",
                     "Either something real happened or the data is wrong. Look before sending, "
                     "and have an explanation ready for the client.")
    return Check("Month-on-month movement", PASS,
                 "No NPS change is larger than sampling alone would produce. " + " ".join(lines) + ".")


def check_against_sent(clean, month):
    """Recalculate last month and compare with the workbook the client actually received."""
    prev = metrics.shift_month(month, -1)
    name = f"Corvale NPS Tracker - {pd.Timestamp(year=prev // 100, month=prev % 100, day=1):%b %Y} (sent to client).xlsx"
    path = config.INPUTS_DIR / name
    if not path.exists():
        return Check("Last month as sent", PASS, f"No sent workbook for {_ml(prev)} in inputs/ to compare with (skipped).")
    ws = openpyxl.load_workbook(path, data_only=True)["Summary"]
    sent = {ws.cell(r, 1).value: ws.cell(r, 6).value for r in range(5, 11)}
    recalculated = metrics.summary(clean, prev).set_index("Brand")["NPS"]
    diffs = [f"{b} sent {sent[b]}, now {recalculated[b]}" for b in recalculated.index
             if isinstance(sent.get(b), (int, float)) and isinstance(recalculated[b], float)
             and abs(sent[b] - recalculated[b]) > 0.1]
    if diffs:
        return Check("Last month as sent", WARN,
                     f"{_ml(prev)} NPS recalculated from this file does not match what the client was sent: "
                     + "; ".join(diffs) + ".",
                     "The client will see history change. Agree with the account director how to explain "
                     "it before this report goes out.")
    return Check("Last month as sent", PASS, f"{_ml(prev)} recalculated from this file matches the workbook the client received.")


# ---- run them all -----------------------------------------------------------------------
def run_data_checks(raw, clean, labels, valid_codes, log, month):
    first = check_columns(raw, valid_codes)
    if first.status == FAIL:
        return [first]
    present = check_month_present(clean, month)
    if present.status == FAIL:
        return [first, present]
    return [
        first, present,
        check_key_blanks(clean, month),
        check_duplicates(raw, clean, log, month),
        check_codes(clean, labels, valid_codes, log, month),
        check_dates(clean, month),
        check_sample_size(clean, month),
        check_weights(clean, month),
        check_brands_present(clean, month),
        check_dont_know(clean, month),
    ]


def run_figure_checks(raw_summary, clean, month):
    return [
        check_arithmetic(raw_summary, clean, month),
        check_small_bases(raw_summary),
        check_movement(raw_summary, month),
        check_against_sent(clean, month),
    ]


def format_report(checks, month, heading=""):
    """Plain-text check report for the console and the output file."""
    worst = FAIL if any(c.status == FAIL for c in checks) else WARN if any(c.status == WARN for c in checks) else PASS
    verdict = {FAIL: "NOT BUILT. Fix the failed checks first.",
               WARN: "Built. Read the warnings before it goes to the client.",
               PASS: "Built. All checks passed."}[worst]
    lines = [f"Corvale NPS Tracker checks: {_ml(month)}{heading}", f"Result: {verdict}", ""]
    for c in checks:
        lines.append(f"[{c.status}] {c.name}: {c.message}")
        if c.action and c.status != PASS:
            lines.append(f"       Next step: {c.action}")
    counts = {s: sum(c.status == s for c in checks) for s in (PASS, WARN, FAIL)}
    lines += ["", f"{counts[PASS]} passed, {counts[WARN]} warnings, {counts[FAIL]} failed."]
    return "\n".join(lines)
