"""Make the fixed version of the supplier's file, one step at a time.

    python clean_data.py

Each step changes one thing and prints what it changed, with Corvale's October NPS
after the step, so you can see which fix moved the number and by how much.

Writes to output/:
  Corvale Consumer Pulse Oct26 - CLEANED.sav   same format as the supplier's file
  Corvale Consumer Pulse Oct26 - CLEANED.csv   the same data, for Excel
  cleaning_log.csv                             every row removed or changed, and why
  cleaning_steps.txt                           the printout below

The fixes themselves live in tracker/ (data.clean and metrics.nps_stats), the same code the
report uses, so the cleaned file and the report can never disagree.
"""
import sys
from pathlib import Path

import pandas as pd
import pyreadstat

from tracker import config, data, metrics

OUT = config.OUTPUT_DIR
MONTH, CORVALE = 202610, 1
lines = []


def say(text=""):
    print(text)
    lines.append(text)


def old_nps(d):
    """How the hand-built report did it: everyone in the base, 'don't know' counted as a detractor."""
    w, s = d["weight"], d["nps_rec"]
    promoters = w[s.between(9, 10)].sum() / w.sum() * 100
    passives = w[s.between(7, 8)].sum() / w.sum() * 100
    return promoters - (100 - promoters - passives)


def corvale_oct(d, method):
    c = d[(d["wave_month"] == MONTH) & (d["main_bank"] == CORVALE)]
    return metrics.round1(old_nps(c) if method == "old" else metrics.nps_stats(c)["nps"])


def kestrel_oct(d):
    return int(((d["wave_month"] == MONTH) & (d["main_bank"] == 4)).sum())


def status(d, method):
    oct_rows = int((d["wave_month"] == MONTH).sum())
    say(f"   File now: {len(d):,} rows | October: {oct_rows} | Kestrel (code 4) in October: {kestrel_oct(d)}")
    say(f"   Corvale October NPS: {corvale_oct(d, method)}")


def main():
    raw, meta = pyreadstat.read_sav(str(config.DATA_FILE), user_missing=True)
    raw["int_date"] = pd.to_datetime(raw["int_date"])
    log = []

    say("STEP 0  The file as the supplier sent it")
    status(raw, "old")
    say("   (NPS worked out the old way. This is the 4.8 in the first draft.)")

    # ---- Step 1: remove exact copies -----------------------------------------------------
    say("\nSTEP 1  Remove interviews that appear twice")
    copies = raw.duplicated(keep="first")
    firsts = raw[raw.duplicated(keep="last") & ~copies]
    first_row = {tuple(r): i + 1 for i, r in zip(firsts.index, firsts.drop(columns="int_date").itertuples(index=False))}
    for i, r in raw[copies].iterrows():
        key = tuple(r.drop("int_date"))
        log.append(dict(step=1, action="removed", file_row=i + 1, resp_id=int(r.resp_id),
                        wave_month=int(r.wave_month), int_date=r.int_date.date(), main_bank=int(r.main_bank),
                        nps_rec=int(r.nps_rec),
                        reason=f"Exact copy of file row {first_row.get(key, '?')} (supplier resent 14-15 Oct)"))
    step1 = raw[~copies]
    say(f"   Found {int(copies.sum())} rows that are exact copies of an earlier row (same ID, date and answers).")
    say(f"   Dates: {', '.join(sorted(raw[copies].int_date.dt.strftime('%d %b').unique()))}. Kept the first, removed the copy.")
    say(f"   Weights in October now add up to {step1.loc[step1.wave_month == MONTH, 'weight'].sum():.1f}, "
        "like every other month, so no re-weighting is needed.")
    status(step1, "old")

    # ---- Step 2: put Kestrel back under its usual code -------------------------------------
    say("\nSTEP 2  Count Kestrel Bank (code 14) as Kestrel (code 4)")
    hit = step1["main_bank"] == 14
    for i, r in step1[hit].iterrows():
        log.append(dict(step=2, action="changed main_bank 14 -> 4", file_row=i + 1, resp_id=int(r.resp_id),
                        wave_month=int(r.wave_month), int_date=r.int_date.date(), main_bank=14,
                        nps_rec=int(r.nps_rec), reason="Kestrel Mutual renamed Kestrel Bank on 1 Oct; same bank"))
    step2, _ = data.clean(raw)          # the report's own cleaning: step 1 plus approved recodes
    assert len(step2) == len(step1) and not (step2["main_bank"] == 14).any()
    say(f"   Changed {int(hit.sum())} October rows from code 14 to code 4.")
    status(step2, "old")
    say("   (Corvale does not move here. This step brings back the Kestrel row.)")

    # ---- Step 3: leave "don't know" out of the NPS -----------------------------------------
    say("\nSTEP 3  Leave 'don't know' (99) out of the NPS, as the report spec says")
    dk = (step2["wave_month"] == MONTH) & (step2["main_bank"] == CORVALE) & (step2["nps_rec"] == 99)
    say(f"   No rows change: 99 is a real answer and stays in the file, marked as missing in SPSS.")
    say(f"   What changes is the sum: the {int(dk.sum())} Corvale 'don't know' answers in October "
        "are no longer counted as detractors.")
    status(step2, "spec")

    # ---- Result ----------------------------------------------------------------------------
    sep = metrics.round1(metrics.nps_stats(step2[(step2.wave_month == 202609) & (step2.main_bank == 1)])["nps"])
    say(f"\nRESULT  Corvale October NPS {corvale_oct(step2, 'spec')}, September {sep}: "
        f"a change of {metrics.round1(corvale_oct(step2, 'spec') - sep):+}.")
    say(f"        {len(raw):,} rows in, {len(step2):,} rows out. {len(log)} rows logged in cleaning_log.csv.")

    # ---- Write the fixed file --------------------------------------------------------------
    OUT.mkdir(parents=True, exist_ok=True)
    labels = {k: v for k, v in meta.variable_value_labels.items()}
    labels["main_bank"] = {k: v for k, v in labels["main_bank"].items() if k != 14}   # code 14 no longer used
    # Plain dates, as the supplier's file holds them (pandas timestamps are written to SPSS wrongly).
    clean = step2.reset_index(drop=True).assign(int_date=lambda d: d["int_date"].dt.date)
    sav = OUT / "Corvale Consumer Pulse Oct26 - CLEANED.sav"
    pyreadstat.write_sav(clean, str(sav), column_labels=meta.column_names_to_labels,
                         variable_value_labels=labels, missing_ranges=meta.missing_ranges)
    codes = [c for c in clean.columns if c not in ("int_date", "weight")]
    clean.astype({c: int for c in codes}).to_csv(OUT / "Corvale Consumer Pulse Oct26 - CLEANED.csv", index=False)
    pd.DataFrame(log).to_csv(OUT / "cleaning_log.csv", index=False)
    (OUT / "cleaning_steps.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"\nWritten: {sav.name}, the .csv copy, cleaning_log.csv, cleaning_steps.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
