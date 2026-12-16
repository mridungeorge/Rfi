"""Independent check of every figure the site and the app show.

Written from inputs/report_spec.md, not from the tracker package: it reads the supplier's .sav and last
month's workbook itself and recalculates everything, then compares it with web/public/data/site.json,
which both the React site and the chat read. Run: python tests/verify_site.py   (exit code 1 on any mismatch)
"""
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import openpyxl
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parent.parent
SITE = json.loads((ROOT / "web/public/data/site.json").read_text())
raw, meta = pyreadstat.read_sav(str(ROOT / "data/Corvale Consumer Pulse Oct26.sav"), user_missing=True)
BRANDS = [("Corvale Bank", 1), ("Northgate Bank", 2), ("Harbourline", 3), ("Kestrel Mutual", 4),
          ("Copperfield Bank", 5), ("Total market", None)]
OCT, SEP, AUG = 202610, 202609, 202608

problems, checked = [], 0


def r1(x):
    """The spec's one decimal place, rounding halves away from zero."""
    return None if x is None else float(Decimal(repr(float(x))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def same(where, shown, truth):
    global checked
    checked += 1
    if isinstance(truth, float) and isinstance(shown, (int, float)):
        ok = abs(shown - truth) < 1e-9
    else:
        ok = shown == truth
    if not ok:
        problems.append(f"{where}: shown {shown!r}, recalculated {truth!r}")


# ---- the file as sent, and the corrected file ------------------------------------------------------
dup = raw.duplicated()
clean = raw[~dup].copy()
clean["main_bank"] = clean["main_bank"].replace({14: 4})
month = lambda d, m: d[d["wave_month"] == m]
bank = lambda d, code: d if code is None else d[d["main_bank"] == code]


def stats(d):
    """Weighted shares and NPS among people who scored 0 to 10; base is a plain count."""
    scored = d[d["nps_rec"].between(0, 10)]
    w, s = scored["weight"], scored["nps_rec"]
    if not len(scored):
        return None
    p = w[s >= 9].sum() / w.sum() * 100
    pa = w[s.between(7, 8)].sum() / w.sum() * 100
    de = w[s <= 6].sum() / w.sum() * 100
    sat = d[d["sat_overall"].between(1, 5)]
    sp = sat["weight"][sat["sat_overall"] >= 4].sum() / sat["weight"].sum() * 100 if len(sat) else None
    return dict(base=len(scored), p=p, pa=pa, de=de, nps=p - de, sat=sp)


def old_way(d):
    """The September report's method: 'don't know' left in the base and counted as a detractor."""
    if not len(d):
        return None
    w, s = d["weight"], d["nps_rec"]
    p = w[s.between(9, 10)].sum() / w.sum() * 100
    pa = w[s.between(7, 8)].sum() / w.sum() * 100
    return p - (100 - p - pa)


# ---- headline ----------------------------------------------------------------------------------
h = SITE["headline"]
corv_c = lambda m: stats(bank(month(clean, m), 1))
same("headline.total_rows", h["total_rows"], len(raw))
same("headline.oct_rows", h["oct_rows"], len(month(raw, OCT)))
same("headline.duplicates", h["duplicates"], int(dup.sum()))
same("headline.corvale_duplicates", h["corvale_duplicates"], int((dup & (raw["main_bank"] == 1)).sum()))
same("headline.kestrel_new_code", h["kestrel_new_code"], int((raw["main_bank"] == 14).sum()))
same("headline.kestrel_recovered", h["kestrel_recovered"], int(((raw["main_bank"] == 14) & ~dup).sum()))
same("headline.corvale_draft", h["corvale_draft"], r1(old_way(bank(month(raw, OCT), 1))))
same("headline.corvale_correct", h["corvale_correct"], r1(corv_c(OCT)["nps"]))
same("headline.corvale_change", h["corvale_change"], r1(corv_c(OCT)["nps"] - corv_c(SEP)["nps"]))
same("headline.corvale_sep_correct", h["corvale_sep_correct"], r1(corv_c(SEP)["nps"]))
sep_corv = bank(month(clean, SEP), 1)
same("headline.sep_dont_know", h["sep_dont_know"], int((sep_corv["nps_rec"] == 99).sum()))
same("headline.sep_people", h["sep_people"], len(sep_corv))
same("headline.oct_dont_know_draft", h["oct_dont_know_draft"], int((bank(month(raw, OCT), 1)["nps_rec"] == 99).sum()))
same("headline.oct_dont_know", h["oct_dont_know"], int((bank(month(clean, OCT), 1)["nps_rec"] == 99).sum()))

# ---- September as sent, from the workbook itself ------------------------------------------------
ws = openpyxl.load_workbook(ROOT / "inputs/Corvale NPS Tracker - Sep 2026 (sent to client).xlsx", data_only=True)["Summary"]
heads = [ws.cell(4, c).value for c in range(1, 9)]
nps_col = heads.index("NPS") + 1
sent = {ws.cell(r, 1).value: ws.cell(r, nps_col).value for r in range(5, 11)}
same("headline.corvale_sep_sent", h["corvale_sep_sent"], sent["Corvale Bank"])

# The September workbook's NPS should be reproducible by the old method (proves we read the mistake right).
for name, code in BRANDS:
    same(f"September workbook reproduces by the old method, {name}", r1(old_way(bank(month(raw, SEP), code))), sent[name])

for row in SITE["nps_compare"]:
    code = dict(BRANDS)[row["brand"]]
    sc, oc = stats(bank(month(clean, SEP), code)), stats(bank(month(clean, OCT), code))
    same(f"compare {row['brand']} sep_sent", row["sep_sent"], sent[row["brand"]])
    same(f"compare {row['brand']} sep_correct", row["sep_correct"], r1(sc["nps"]))
    same(f"compare {row['brand']} oct_draft", row["oct_draft"], r1(old_way(bank(month(raw, OCT), code))))
    same(f"compare {row['brand']} oct_correct", row["oct_correct"], r1(oc["nps"]))
    same(f"compare {row['brand']} change", row["change"], r1(oc["nps"] - sc["nps"]))

# ---- September: old report vs correct, Corvale -------------------------------------------------
sr = bank(month(raw, SEP), 1)
w, sc = sr["weight"], sr["nps_rec"]
tot = w.sum()
old = dict(promoters=w[sc.between(9, 10)].sum() / tot * 100, passives=w[sc.between(7, 8)].sum() / tot * 100,
           detractors=w[sc <= 6].sum() / tot * 100, dont_know=w[sc == 99].sum() / tot * 100)
cor = stats(sr)
ss = SITE["september_sums"]
same("september old promoters", ss["old"]["promoters"], r1(old["promoters"]))
same("september old detractors", ss["old"]["detractors"], r1(old["detractors"]))
same("september old dont_know", ss["old"]["dont_know"], r1(old["dont_know"]))
same("september old counted_against", ss["old"]["counted_against"], r1(old["detractors"] + old["dont_know"]))
same("september old nps", ss["old"]["nps"], r1(old_way(sr)))
same("september correct promoters", ss["correct"]["promoters"], r1(cor["p"]))
same("september correct detractors", ss["correct"]["detractors"], r1(cor["de"]))
same("september correct nps", ss["correct"]["nps"], r1(cor["nps"]))
people = {"Promoters": int(sc.between(9, 10).sum()), "Passives": int(sc.between(7, 8).sum()),
          "Detractors": int((sc <= 6).sum()), "Don't know": int((sc == 99).sum())}
pct = {("Old report", "Promoters"): old["promoters"], ("Old report", "Passives"): old["passives"],
       ("Old report", "Detractors"): old["detractors"], ("Old report", "Don't know"): old["dont_know"],
       ("Correct", "Promoters"): cor["p"], ("Correct", "Passives"): cor["pa"], ("Correct", "Detractors"): cor["de"]}
for r in SITE["september"]:
    same(f"september {r['method']} {r['group']} people", r["people"], people[r["group"]])
    same(f"september {r['method']} {r['group']} pct", r["pct"], r1(pct[(r["method"], r["group"])]))

# ---- the fix, step by step ---------------------------------------------------------------------
step1 = raw[~dup]
step3_corv = stats(bank(month(clean, OCT), 1))["nps"]
expect = [(raw, 0, old_way(bank(month(raw, OCT), 1)), 0),
          (step1, len(raw) - len(step1), old_way(bank(month(step1, OCT), 1)), 0),
          (clean, int((step1["main_bank"] == 14).sum()), old_way(bank(month(clean, OCT), 1)), None),
          (clean, 0, step3_corv, None)]
for row, (d, changed, nps, _) in zip(SITE["fix_steps"], expect):
    same(f"fix step {row['step']} rows", row["rows"], len(d))
    same(f"fix step {row['step']} oct_rows", row["oct_rows"], len(month(d, OCT)))
    same(f"fix step {row['step']} kestrel", row["kestrel"], len(bank(month(d, OCT), 4)))
    same(f"fix step {row['step']} changed", row["changed"], changed)
    same(f"fix step {row['step']} corvale_nps", row["corvale_nps"], r1(nps))

# ---- the raw file: codes, days, months, the duplicate list --------------------------------------
for r in SITE["bank_codes"]:
    for key, m in (("aug", AUG), ("sep", SEP), ("oct", OCT)):
        same(f"bank code {r['code']} {key}", r[key], int((month(raw, m)["main_bank"] == r["code"]).sum()))
oct_raw = month(raw, OCT)
dd = pd.to_datetime(oct_raw["int_date"]).dt.day
for r in SITE["oct_days"]:
    same(f"October day {r['day']} rows", r["rows"], int((dd == r["day"]).sum()))
    same(f"October day {r['day']} resent", r["resent"], bool((dup[oct_raw.index] & (dd == r["day"])).any()))
for r in SITE["months"]:
    same(f"month {r['month']} rows", r["rows"], len(month(raw, r["month"])))
copies = raw[dup]
same("duplicate list length", len(SITE["duplicates"]), len(copies))
for r in SITE["duplicates"]:
    rows = raw.index[raw["resp_id"] == r["resp_id"]].tolist()
    same(f"duplicate {r['resp_id']} rows", [r["first_row"], r["copy_row"]], [i + 1 for i in rows])
    first = raw.loc[rows[0]]
    same(f"duplicate {r['resp_id']} score", r["score"], "Don't know" if first["nps_rec"] == 99 else int(first["nps_rec"]))
    same(f"duplicate {r['resp_id']} date", r["date"], str(pd.to_datetime(first["int_date"]).date()))

# ---- every month's summary table and trend -------------------------------------------------------
months = sorted(int(m) for m in SITE["report"])
for m in months:
    rep = SITE["report"][str(m)]
    prev = months[months.index(m) - 1] if months.index(m) else None
    for row in rep["summary"]:
        code = dict(BRANDS)[row["Brand"]]
        st = stats(bank(month(clean, m), code))
        where = f"{m} {row['Brand']}"
        same(where + " base", row["Base (n)"], st["base"])
        small = st["base"] < 30
        for col, val in (("Promoters %", st["p"]), ("Passives %", st["pa"]), ("Detractors %", st["de"]),
                         ("NPS", st["nps"]), ("Satisfied %", st["sat"])):
            same(f"{where} {col}", row[col], "*" if small else r1(val))
        if prev is None:
            same(where + " change", row["Change vs previous month"], "n/a")
        else:
            pst = stats(bank(month(clean, prev), code))
            same(where + " change", row["Change vs previous month"],
                 "*" if small or pst["base"] < 30 else r1(st["nps"] - pst["nps"]))
    # Trend: each period pools its end month and the two before it.
    lab = {pd.Timestamp(str(x) + "01").strftime("%b-%y"): x for x in months}
    for row in rep["trend"]:
        code = dict(BRANDS)[row["Brand"]]
        for col, val in row.items():
            if col == "Brand":
                continue
            end = lab.get(col.replace("3m to ", ""))
            i = months.index(end) if end else -1
            if i < 2:
                same(f"{m} trend {row['Brand']} {col}", val, "n/a")
                continue
            pool = clean[clean["wave_month"].isin(months[i - 2:i + 1])]
            st = stats(bank(pool, code))
            same(f"{m} trend {row['Brand']} {col}", val, "*" if st["base"] < 30 else r1(st["nps"]))

bank_bases = [stats(bank(month(clean, m), code))["base"] for m in months for _, code in BRANDS if code]
same("bank base range", SITE["bank_base_range"], [min(bank_bases), max(bank_bases)])

# ---- the chat's ranking facts: order and values from the recalculation --------------------------
for f in SITE["assistant"]["facts"]:
    mm = re.match(r"^m(\d{6})\.ranking\.(.+)$", f["id"])
    if not mm:
        continue
    m, col = int(mm.group(1)), mm.group(2)
    rows = [(name, stats(bank(month(clean, m), code))) for name, code in BRANDS if code]
    key = {"NPS": "nps", "Promoters %": "p", "Detractors %": "de", "Satisfied %": "sat", "Base (n)": "base"}[col]
    val = lambda st: st["base"] if col == "Base (n)" else r1(st[key])
    shown = sorted([(n, val(st)) for n, st in rows if col == "Base (n)" or st["base"] >= 30], key=lambda x: -x[1])
    hidden = [n for n, st in rows if col != "Base (n)" and st["base"] < 30]
    unit = "%" if "%" in col else ""
    expect = ", ".join(f"{n} {v}{unit}" for n, v in shown) + (f" (not shown, base under 30: {', '.join(hidden)})" if hidden else "")
    same(f"chat fact {f['id']}", f["value"], expect)

# ---- September to October against sampling, and Corvale by the old definition ------------------
def nps_margin(d):
    """95% margin of a weighted NPS: each person scored +100 (9-10), 0 (7-8) or -100 (0-6); 1.96 x the standard
    error of the weighted mean."""
    sc = d[d["nps_rec"].between(0, 10)]
    w, s = sc["weight"], sc["nps_rec"]
    x = (s >= 9) * 100.0 - (s <= 6) * 100.0
    mean = (w * x).sum() / w.sum()
    return 1.96 * ((w ** 2 * (x - mean) ** 2).sum() ** 0.5) / w.sum()

for row in SITE["movement"]:
    code = dict(BRANDS)[row["brand"]]
    sd, od = bank(month(clean, 202609), code), bank(month(clean, 202610), code)
    s, o = stats(sd), stats(od)
    chg, mar = o["nps"] - s["nps"], (nps_margin(sd) ** 2 + nps_margin(od) ** 2) ** 0.5
    for k, v in dict(sep_nps=r1(s["nps"]), oct_nps=r1(o["nps"]), change=r1(chg), margin=r1(mar),
                     within_sampling=abs(chg) <= mar, sep_base=s["base"], oct_base=o["base"],
                     share_of_margin=round(abs(chg) / mar, 2)).items():
        same(f"movement {row['brand']} {k}", row[k], v)
    for k, v in dict(change=r1(chg), margin=r1(mar), bases=f"{s['base']} and {o['base']}",
                     within_sampling="no, larger than sampling alone explains" if abs(chg) > mar else
                     "yes, well within normal sampling variation: not evidence of a real rise or fall" if round(abs(chg) / mar, 2) < 0.5 else
                     "yes, within normal sampling variation, though not by much: not evidence of a real rise or fall").items():
        lookup_extra = SITE["assistant"]["facts"]
        f = next(x for x in lookup_extra if x["id"] == f"movement.{row['brand'].lower().replace(' ', '_')}.{k}")
        same(f"chat fact {f['id']}", f["value"], v)

ws_sent = openpyxl.load_workbook(ROOT / "inputs/Corvale NPS Tracker - Sep 2026 (sent to client).xlsx", data_only=True)["Summary"]
sent13 = next(ws_sent.cell(r, 6).value for r in range(5, 11) if ws_sent.cell(r, 1).value == "Corvale Bank")
# ---- every month against the month before (the report's change colouring) -----------------------
all_months = sorted(int(m) for m in clean["wave_month"].unique())
for m in all_months:
    prev = m - 1 if m % 100 > 1 else m - 89
    if prev not in all_months:
        assert str(m) not in SITE["movement_by_month"], f"margins for {m} with no month before it"
        continue
    shown = {r["brand"]: r for r in SITE["movement_by_month"][str(m)]}
    for brand, code in BRANDS:
        pd_, md = bank(month(clean, prev), code), bank(month(clean, m), code)
        s, o = stats(pd_), stats(md)
        chg, mar = o["nps"] - s["nps"], (nps_margin(pd_) ** 2 + nps_margin(md) ** 2) ** 0.5
        for k, v in dict(prev_nps=r1(s["nps"]), nps=r1(o["nps"]), change=r1(chg), margin=r1(mar),
                         within_sampling=abs(chg) <= mar, prev_base=s["base"], base=o["base"]).items():
            same(f"movement {m} {brand} {k}", shown[brand][k], v)


def old_margin(d):
    """Old method: everyone counts; 9-10 is +100, 7-8 is 0, anything else (don't know too) is -100."""
    w, s = d["weight"], d["nps_rec"]
    x = s.isin(range(9, 11)) * 100.0 - (~s.isin(range(7, 11))) * 100.0
    mean = (w * x).sum() / w.sum()
    return 1.96 * ((w ** 2 * (x - mean) ** 2).sum() ** 0.5) / w.sum()

corv = lambda m: bank(month(clean, m), 1)
old_oct = old_way(corv(202610))
same("old method September recalculated = sent", r1(old_way(corv(202609))), sent13)
omar = (old_margin(corv(202609)) ** 2 + old_margin(corv(202610)) ** 2) ** 0.5
od = SITE["old_definition"]
for k, v in dict(oct_old=r1(old_oct), sep_sent=sent13, change=r1(old_oct - sent13), margin=r1(omar)).items():
    same(f"old_definition {k}", od[k], v)
    f = next(x for x in SITE["assistant"]["facts"] if x["id"] == f"old_definition.{k}")
    same(f"chat fact {f['id']}", f["value"], v)
same("old_definition within_sampling", od["within_sampling"], abs(old_oct - sent13) <= omar)
same("old_definition share_of_margin", od["share_of_margin"], round(abs(old_oct - sent13) / omar, 2))

# ---- Corvale's October rows, from the bank-code table to the report base ----------------------
cv = (raw["wave_month"] == 202610) & (raw["main_bank"] == 1)
kept = raw[cv & ~raw.duplicated()]
expect = dict(all_rows=int(cv.sum()), copies=int((cv & raw.duplicated()).sum()), after_copies=len(kept),
              dont_know=int((kept["nps_rec"] == 99).sum()), scored=int(kept["nps_rec"].between(0, 10).sum()))
for k, v in expect.items():
    same(f"corvale_oct_rows {k}", SITE["corvale_oct_rows"][k], v)
same("corvale_oct_rows all_rows = bank-code table", SITE["corvale_oct_rows"]["all_rows"],
     next(b["oct"] for b in SITE["bank_codes"] if b["code"] == 1))
same("corvale_oct_rows scored = report base", SITE["corvale_oct_rows"]["scored"],
     next(r["Base (n)"] for r in SITE["report"]["202610"]["summary"] if r["Brand"] == "Corvale Bank"))

# ---- the chat's fact list: each fact must equal the figure shown elsewhere -----------------------
slug = lambda b: b.lower().replace(" ", "_")
lookup = {f"headline.{k}": v for k, v in h.items()}
for r in SITE["nps_compare"]:
    for k in ("sep_sent", "sep_correct", "oct_draft", "oct_correct", "change"):
        lookup[f"compare.{slug(r['brand'])}.{k}"] = r[k]
for k, v in ss["old"].items():
    lookup[f"september.old.{k}"] = v
for k, v in ss["correct"].items():
    lookup[f"september.correct.{k}"] = v
for r in SITE["fix_steps"]:
    lookup[f"fix.step{r['step']}"] = r["corvale_nps"]
for part in ("old", "correct"):
    for k, v in ss[part].items():
        lookup[f"sepsum.{part}.{k}"] = v
lookup["coverage.months"] = f"{pd.Timestamp(str(months[0]) + '01'):%B %Y} to {pd.Timestamp(str(months[-1]) + '01'):%B %Y}, {len(months)} months"
for m in months:
    for row in SITE["report"][str(m)]["summary"]:
        for col, v in row.items():
            lookup[f"m{m}.{slug(row['Brand'])}.{col}"] = v
unmatched = []
for f in SITE["assistant"]["facts"]:
    if f["value"] == "" or ".check." in f["id"] or ".ranking." in f["id"] or f["id"].startswith(("movement.", "old_definition.")):
        continue
    if f["id"] in lookup:
        same(f"chat fact {f['id']}", f["value"], lookup[f["id"]])
    else:
        unmatched.append(f["id"])

# ---- the October checks' own wording ------------------------------------------------------------
msgs = {c["name"]: c["message"] for c in SITE["report"][str(OCT)]["checks"]}
oct_copies = raw[dup & (raw["wave_month"] == OCT)]
copy_days = sorted({f"{pd.Timestamp(d).day} Oct 2026" for d in oct_copies["int_date"]})
same("check text: copies", msgs["One row per respondent"],
     f"{len(raw[dup])} interviews were in the file twice ({len(oct_copies)} in October 2026; interview dates "
     f"{', '.join(copy_days)}). The second copies were identical and have been removed.")
same("check text: recode", msgs["Answer codes"],
     f"Approved recodes were applied: main_bank code 14 counted as code 4 on {int(((raw['main_bank'] == 14) & ~dup).sum())} interviews.")
for name, code in BRANDS:
    st_ = stats(bank(month(clean, SEP), code))
    sv = sent[name]
    piece = f"{name} sent {sv:g}, now {r1(st_['nps']):.1f}"
    same(f"check text: last month as sent, {name}", piece in msgs["Last month as sent"], True)

print(f"{checked} figures checked, {len(problems)} wrong")
for p in problems:
    print("  WRONG", p)
if unmatched:
    print("Chat facts not matched to a shown figure (check by hand):", unmatched)
sys.exit(1 if problems else 0)
