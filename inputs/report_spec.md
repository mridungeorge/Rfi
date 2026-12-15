# Corvale Bank Brand NPS Tracker: report spec

Monthly Excel workbook, two sheets. The layout is in `Corvale NPS Tracker - TEMPLATE.xlsx`.

## General rules

- Every month is recalculated from the current data file. Nothing is copied from last month's workbook.
- One row per respondent. Each respondent counts once.
- Percentages and NPS are **weighted** by `weight`. Bases are **unweighted** counts of respondents.
- Figures are rounded to one decimal place.
- Any row with a base under 30 shows `*` in place of every figure except the base.
- The front of each sheet carries the data month (for example "Data month: October 2026"), never the date
  the report was built.

## Rows (both sheets)

| Row | Who is in it |
|---|---|
| Corvale Bank | `main_bank` = 1 |
| Northgate Bank | `main_bank` = 2 |
| Harbourline | `main_bank` = 3 |
| Kestrel Mutual | `main_bank` = 4 |
| Copperfield Bank | `main_bank` = 5 |
| Total market | Everyone, including "Other" |

## Sheet 1: Summary

Respondents whose `wave_month` is the report month.

| Column | Definition |
|---|---|
| Base (n) | Respondents who gave a score from 0 to 10 at `nps_rec`. "Don't know" (99) is left out of the base and of every NPS figure. |
| Promoters % | Score 9 or 10, as a share of the base. |
| Passives % | Score 7 or 8, as a share of the base. |
| Detractors % | Score 0 to 6, as a share of the base. |
| NPS | Promoters % minus Detractors %. |
| Change vs previous month | This month's NPS minus the previous month's NPS, both calculated the same way. |
| Satisfied % | `sat_overall` 4 or 5, as a share of those who answered 1 to 5. "Don't know" (99) is left out. |

## Sheet 2: Trend

NPS on a three-month rolling basis: for each period, pool the respondents of the period's end month and the
two months before it, then calculate NPS as above. Show 13 periods, the last one ending in the report month.
