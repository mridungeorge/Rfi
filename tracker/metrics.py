"""Every figure in the report is calculated here and nowhere else.

The workbook and the Streamlit app both call summary() and trend(), so a number
cannot differ between them.
"""
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from . import config

NA = "n/a"          # not enough months in the file to calculate
SUPPRESSED = "*"    # base under 30


# ---- months -----------------------------------------------------------------------------
def shift_month(yyyymm, n):
    """202601 shifted by -1 is 202512."""
    y, m = divmod(int(yyyymm), 100)
    k = y * 12 + (m - 1) + n
    return (k // 12) * 100 + (k % 12) + 1


def month_label(yyyymm, short=False):
    d = pd.Timestamp(year=int(yyyymm) // 100, month=int(yyyymm) % 100, day=1)
    return d.strftime("%b-%y") if short else d.strftime("%B %Y")


def round1(x):
    """One decimal place, halves rounded away from zero like Excel (Python's round() does not)."""
    return float(Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


# ---- the calculations -------------------------------------------------------------------
def nps_stats(d):
    """Unrounded NPS figures for a set of respondents.

    Base = respondents who scored 0 to 10. "Don't know" (99) and blanks are out of the base
    and out of every percentage. Percentages are weighted; the base is a plain count.
    """
    scored = d[d["nps_rec"].between(0, 10)]
    base = len(scored)
    if base == 0:
        return dict(base=0, promoters=None, passives=None, detractors=None, nps=None, margin=None)
    w, s = scored["weight"], scored["nps_rec"]
    total = w.sum()
    promoters = w[s >= 9].sum() / total * 100
    detractors = w[s <= 6].sum() / total * 100
    passives = w[(s >= 7) & (s <= 8)].sum() / total * 100
    nps = promoters - detractors
    # Sampling error of a weighted NPS: score each person +100 / 0 / -100 and take the
    # standard error of the weighted mean. margin = the 95% "plus or minus".
    x = (s >= 9).astype(float) * 100 - (s <= 6).astype(float) * 100
    se = ((w**2 * (x - nps) ** 2).sum() ** 0.5) / total
    return dict(base=base, promoters=promoters, passives=passives, detractors=detractors,
                nps=nps, margin=1.96 * se)


def satisfied_pct(d):
    """Weighted share scoring 4 or 5, among those who answered 1 to 5."""
    answered = d[d["sat_overall"].between(1, 5)]
    if len(answered) == 0:
        return None
    w = answered["weight"]
    return w[answered["sat_overall"] >= 4].sum() / w.sum() * 100


def _brand_subset(d, code):
    return d if code is None else d[d["main_bank"] == code]


def summary_raw(df, month):
    """Unrounded Summary figures, one row per report row. Used by the checks and by summary()."""
    this = df[df["wave_month"] == month]
    prev_month = shift_month(month, -1)
    prev = df[df["wave_month"] == prev_month]
    has_prev = len(prev) > 0
    rows = []
    for label, code in config.BRANDS:
        cur = nps_stats(_brand_subset(this, code))
        prv = nps_stats(_brand_subset(prev, code)) if has_prev else None
        rows.append(dict(
            brand=label, **cur,
            satisfied=satisfied_pct(_brand_subset(this, code)),
            respondents=len(_brand_subset(this, code)),
            prev_base=prv["base"] if prv else None,
            prev_nps=prv["nps"] if prv else None,
            prev_margin=prv["margin"] if prv else None,
        ))
    return pd.DataFrame(rows)


def summary(df, month):
    """Summary sheet as shown: rounded, with * for small bases. Columns match the template."""
    out = []
    for r in summary_raw(df, month).to_dict("records"):
        small = r["base"] < config.MIN_BASE
        if r["prev_base"] is None:
            change = NA                       # no previous month in the file
        elif small or r["prev_base"] < config.MIN_BASE:
            change = SUPPRESSED               # one of the two months is too small to show
        else:
            change = round1(r["nps"] - r["prev_nps"])   # difference first, round once
        show = (lambda v: SUPPRESSED if small or v is None else round1(v))
        out.append({
            "Brand": r["brand"],
            "Base (n)": r["base"],
            "Promoters %": show(r["promoters"]),
            "Passives %": show(r["passives"]),
            "Detractors %": show(r["detractors"]),
            "NPS": show(r["nps"]),
            "Change vs previous month": change,
            "Satisfied %": show(r["satisfied"]),
        })
    return pd.DataFrame(out)


def trend_periods(month):
    """End months of the 13 rolling periods, oldest first, the last one ending in the report month."""
    return [shift_month(month, -i) for i in range(config.TREND_PERIODS - 1, -1, -1)]


def trend(df, month):
    """Trend sheet: NPS with three months of respondents pooled, 13 periods.

    Pooled means the three months' respondents are put together and NPS is calculated once,
    not that three monthly NPS figures are averaged.
    """
    in_file = set(df["wave_month"].astype(int).unique())
    table = {"Brand": [label for label, _ in config.BRANDS]}
    for end in trend_periods(month):
        months = [shift_month(end, -i) for i in range(config.ROLLING_MONTHS)]
        col = []
        for _, code in config.BRANDS:
            if not all(m in in_file for m in months):
                col.append(NA)
                continue
            s = nps_stats(_brand_subset(df[df["wave_month"].isin(months)], code))
            col.append(SUPPRESSED if s["base"] < config.MIN_BASE else round1(s["nps"]))
        table[f"3m to {month_label(end, short=True)}"] = col
    return pd.DataFrame(table)
