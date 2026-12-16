# Technical note: October 2026 Corvale tracker

## What I found

| # | Finding | Evidence | Effect |
|---|---|---|---|
| 1 | 40 October interviews are in the file twice | 490 rows for 202610 against 450 in every other month. 40 rows are exact copies, all dated 14 and 15 October, matching the supplier's resend note. 16 of the 40 are Corvale customers, 10 of them detractors. | Corvale draft NPS 4.8. Counted once, same method: 9.7. |
| 2 | Kestrel arrives as `main_bank` = 14 ("Kestrel Bank") | Code 4 has 51 rows in September and 0 in October. Code 14 appears only in October (51 rows, 49 unique). Supplier notes confirm it. | Row was empty. Restored: base 44, NPS 7.8. |
| 3 | The hand-built report does not follow the spec | I can reproduce every September Summary and Trend figure only by keeping "don't know" (99) in the base and treating it as a detractor (detractors = 100 - promoters - passives). Satisfied % is correct. | NPS understated in every row and month, 6.6 points on average. September Corvale: 13.3 sent, 21.1 per spec. Brand order unchanged; some monthly changes differ (Northgate Sep: -0.4 sent, +4.9 per spec). |

Corvale September to October, each respondent once: -3.6 on the old method (13.3 as sent to 9.7), -2.3 on the spec (21.1 to 18.8). The 95% margin on that change is about ±23 points, so neither is a real movement.

## What I changed

- Exact duplicate rows are dropped and reported as a warning. Weights then sum to 450.0, like every other month, so the supplier weighted the 450 unique interviews and no re-weighting is needed.
- `main_bank` 14 is counted as 4 through an approved-recodes table in `tracker/config.py`.
- All figures follow the spec. History is recalculated each run, so it restates.
- 14 checks run before any figure is produced. On the file as delivered, four fail (duplicates, unknown code, sample size, brand missing) and the build exits 1. See `output/checks_2026-10_as_delivered.txt`.

## What I assumed (and would have asked)

- Change vs previous month is the difference of unrounded NPS, rounded once. So displayed figures can differ by 0.1 from arithmetic on displayed values (Corvale: 46.3 - 27.4 shows as 18.8).
- The under-30 rule uses the NPS base for the whole row. Change is starred if either month is under 30.
- Rounding is half away from zero, as Excel does.
- The Kestrel row keeps its template name, with a footnote. Naming is the account director's call.

## Needs someone else's decision

1. Decided: the client sees the spec definition, with September restated (Corvale 13.3 as sent, 21.1 by the spec).
2. Supplier: corrected October file, and which Kestrel code they will send in future.

## With more time

- Significance markers in the report, so a 2-point move is not read as news.
- A file contract with the supplier (rows, codes, weights), checked on arrival.
- An audit trail per run (check report, input file hash), workbook layout tests and CI.
