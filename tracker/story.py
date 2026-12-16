"""The investigation, as data: what went wrong, how it was fixed, and the code that did it.

Used by the Streamlit app (directly) and the React site (through export_site.py), so both
show the same figures. NPS itself is still only calculated in metrics.py.
"""
import inspect
import re

import openpyxl
import pandas as pd

from . import checks, config, data, metrics

OCT, SEP, CORVALE = 202610, 202609, 1

# Plain-English column guide, shown by the React site and the Streamlit app.
COLUMNS = [
    ("file_row", "The row's position in the supplier's file, counting from 1."),
    ("problem", "Added by us, not in the supplier's file: copy (a second copy of an earlier row), code 14 (Kestrel's new code), don't know (score 99). Blank means the row is fine."),
    ("resp_id", "Person's ID number. Each person should appear once."),
    ("wave_month", "The month the interview counts towards (YYYYMM)."),
    ("int_date", "The day they were interviewed."),
    ("main_bank", "Their main bank, as a code: 1 Corvale, 2 Northgate, 3 Harbourline, 4 Kestrel, 5 Copperfield, 97 other."),
    ("nps_rec", "How likely they are to recommend their bank, 0 to 10. 99 means \"don't know\"."),
    ("sat_overall", "Satisfaction, 1 (very dissatisfied) to 5 (very satisfied). 99 means \"don't know\"."),
    ("weight", "How many people this person stands for, so the sample matches the population."),
]


def _r(x):
    return None if x is None or pd.isna(x) else metrics.round1(x)


def old_nps(d):
    """How the hand-built report worked it out: everyone in the base, 'don't know' as a detractor."""
    if not len(d):
        return None
    w, s = d["weight"], d["nps_rec"]
    promoters = w[s.between(9, 10)].sum() / w.sum() * 100
    passives = w[s.between(7, 8)].sum() / w.sum() * 100
    return promoters - (100 - promoters - passives)


def old_margin(d):
    """95% sampling margin of old_nps: everyone in the base, each scored +100 (9-10), 0 (7-8) or -100 (anything
    else, "don't know" included); 1.96 x the standard error of the weighted mean, as metrics.nps_stats does."""
    w, s = d["weight"], d["nps_rec"]
    x = s.between(9, 10).astype(float) * 100 - (~s.between(7, 10)).astype(float) * 100
    mean = (w * x).sum() / w.sum()
    return 1.96 * ((w ** 2 * (x - mean) ** 2).sum() ** 0.5) / w.sum()


def bank_name(labels, code):
    return labels.get("main_bank", {}).get(float(code), str(int(code)))


# ---- problem 1: duplicates ---------------------------------------------------------------
def months_count(raw):
    g = raw.groupby(raw["wave_month"].astype(int)).size()
    return [dict(month=int(m), label=metrics.month_label(m, short=True), rows=int(n)) for m, n in g.items()]


def oct_days(raw):
    o = raw[raw["wave_month"] == OCT]
    by_day = o["int_date"].dt.day.value_counts()
    return [dict(day=d, rows=int(by_day.get(d, 0)), resent=d in (14, 15)) for d in range(1, 32)]


def duplicate_pairs(raw, labels):
    copies = raw.duplicated(keep="first")
    firsts = raw[raw.duplicated(keep="last") & ~copies]
    first_row = {tuple(r.drop("int_date")): i + 1 for i, r in firsts.iterrows()}
    out = []
    for i, r in raw[copies].iterrows():
        out.append(dict(resp_id=int(r.resp_id), bank=bank_name(labels, r.main_bank),
                        date=r.int_date.strftime("%Y-%m-%d"),
                        score="Don't know" if r.nps_rec == 99 else int(r.nps_rec),
                        first_row=first_row[tuple(r.drop("int_date"))], copy_row=i + 1))
    return sorted(out, key=lambda x: (x["bank"] != "Corvale Bank", x["first_row"]))


# ---- problem 2: Kestrel -----------------------------------------------------------------
def bank_codes(raw, labels):
    valid = data.load_dictionary()["main_bank"]
    rows = []
    for code in sorted(labels["main_bank"]):
        c = lambda m: int(((raw["wave_month"] == m) & (raw["main_bank"] == code)).sum())
        rows.append(dict(code=int(code), bank=labels["main_bank"][code], aug=c(202608), sep=c(SEP), oct=c(OCT),
                         in_dictionary=code in valid))
    return rows


def corvale_oct_rows(raw):
    """From Corvale's October rows in the file as sent (the bank-code table) to the report's base, step by step."""
    corv = (raw["wave_month"] == OCT) & (raw["main_bank"] == CORVALE)
    all_rows = int(corv.sum())
    copies = int((corv & raw.duplicated()).sum())
    kept = raw[corv & ~raw.duplicated()]
    dont_know = int((kept["nps_rec"] == 99).sum())
    out = dict(all_rows=all_rows, copies=copies, after_copies=all_rows - copies, dont_know=dont_know,
               scored=all_rows - copies - dont_know)
    clean, _ = data.clean(raw)
    base = metrics.summary(clean, OCT).set_index("Brand").loc["Corvale Bank", "Base (n)"]
    assert out["scored"] == base, f"Corvale October rows do not reconcile: {out} against a report base of {base}"
    return out


# ---- problem 3: don't know --------------------------------------------------------------
def september_breakdown(raw):
    s = raw[(raw["wave_month"] == SEP) & (raw["main_bank"] == CORVALE)]
    scored = s[s["nps_rec"].between(0, 10)]
    groups = [("Promoters", lambda x: x.between(9, 10)), ("Passives", lambda x: x.between(7, 8)),
              ("Detractors", lambda x: x <= 6), ("Don't know", lambda x: x == 99)]
    out = []
    for method, d in (("Old report", s), ("Correct", scored)):
        for name, test in groups:
            if method == "Correct" and name == "Don't know":
                continue
            m = test(d["nps_rec"])
            out.append(dict(method=method, group=name, people=int(m.sum()),
                            pct=_r(d.loc[m, "weight"].sum() / d["weight"].sum() * 100)))
    return out


def september_sums(raw):
    """The two sums behind September's Corvale NPS, in the pieces the site writes out in words."""
    s = raw[(raw["wave_month"] == SEP) & (raw["main_bank"] == CORVALE)]
    w, x = s["weight"], s["nps_rec"]
    share = lambda m: w[m].sum() / w.sum() * 100
    good = metrics.nps_stats(s)
    return dict(
        old=dict(promoters=_r(share(x.between(9, 10))), detractors=_r(share(x <= 6)), dont_know=_r(share(x == 99)),
                 counted_against=_r(share((x <= 6) | (x == 99))), nps=_r(old_nps(s))),
        correct=dict(promoters=_r(good["promoters"]), detractors=_r(good["detractors"]), nps=_r(good["nps"])),
    )


def row_flags(raw):
    """A plain-English problem label for each row of the file as sent ('' when the row is fine)."""
    copy = raw.duplicated(keep="first")
    flags = [[] for _ in range(len(raw))]
    for i, (c, bank, score) in enumerate(zip(copy, raw["main_bank"], raw["nps_rec"])):
        if c:
            flags[i].append("copy")
        if bank == 14:
            flags[i].append("code 14")
        if score == 99:
            flags[i].append("don't know")
    return ["; ".join(f) for f in flags]


def september_as_sent():
    path = config.INPUTS_DIR / "Corvale NPS Tracker - Sep 2026 (sent to client).xlsx"
    ws = openpyxl.load_workbook(path, data_only=True)["Summary"]
    return {ws.cell(r, 1).value: ws.cell(r, 6).value for r in range(5, 11)}


def nps_compare(raw):
    clean, _ = data.clean(raw)
    sent = september_as_sent()
    pick = lambda d, m, code: d[(d["wave_month"] == m) & ((d["main_bank"] == code) if code else True)]
    out = []
    for brand, code in config.BRANDS:
        sep_c = metrics.nps_stats(pick(clean, SEP, code))["nps"]
        oct_c = metrics.nps_stats(pick(clean, OCT, code))["nps"]
        out.append(dict(brand=brand, sep_sent=sent.get(brand), sep_correct=_r(sep_c),
                        oct_draft=_r(old_nps(pick(raw, OCT, code))), oct_correct=_r(oct_c),
                        change=_r(oct_c - sep_c)))
    return out


# ---- is October's move real? ------------------------------------------------------------
def movement_between(raw, prev, month):
    """Each report row's change from one month to another, against the 95% sampling margin of the change.

    The same method as checks.check_movement: the change's margin is sqrt(m_prev^2 + m_month^2), each m
    from metrics.nps_stats on the cleaned file. within_sampling is decided on the unrounded figures.
    A row with nobody scoring in either month is left out: there is no change to judge.
    """
    clean, _ = data.clean(raw)
    out = []
    for brand, code in config.BRANDS:
        pick = lambda m: clean[(clean["wave_month"] == m) & ((clean["main_bank"] == code) if code else True)]
        s, o = metrics.nps_stats(pick(prev)), metrics.nps_stats(pick(month))
        if s["nps"] is None or o["nps"] is None:
            continue
        change = o["nps"] - s["nps"]
        margin = (s["margin"] ** 2 + o["margin"] ** 2) ** 0.5
        out.append(dict(brand=brand, prev_month=int(prev), month=int(month), prev_nps=_r(s["nps"]), nps=_r(o["nps"]),
                        change=_r(change), margin=_r(margin), within_sampling=bool(abs(change) <= margin),
                        share_of_margin=round(abs(change) / margin, 2), prev_base=int(s["base"]), base=int(o["base"])))
    return out


def previous_month(month, months):
    """The calendar month before `month`, if the file has it (the report's "Change vs previous month")."""
    prev = int(month) - 1 if month % 100 > 1 else int(month) - 89
    return prev if prev in months else None


def movement(raw):
    """September to October 2026 (the investigation), in the names the story pages and the site use."""
    return [dict(brand=r["brand"], sep_nps=r["prev_nps"], oct_nps=r["nps"], change=r["change"], margin=r["margin"],
                 within_sampling=r["within_sampling"], share_of_margin=r["share_of_margin"],
                 sep_base=r["prev_base"], oct_base=r["base"]) for r in movement_between(raw, SEP, OCT)]


def old_definition(raw):
    """Corvale's October NPS by the old method ("don't know" counted as a detractor) on the fixed file,
    and its change on the September figure the client was sent. Rounded once, at the end."""
    clean, _ = data.clean(raw)
    corv = lambda m: clean[(clean["wave_month"] == m) & (clean["main_bank"] == CORVALE)]
    oct_old = old_nps(corv(OCT))
    sent = september_as_sent()["Corvale Bank"]
    change = oct_old - sent
    # September's old figure, recalculated from the file, rounds to what was sent; its margin is the September half.
    margin = (old_margin(corv(SEP)) ** 2 + old_margin(corv(OCT)) ** 2) ** 0.5
    return dict(brand="Corvale Bank", oct_old=_r(oct_old), sep_sent=sent, change=_r(change), margin=_r(margin),
                within_sampling=bool(abs(change) <= margin), share_of_margin=round(abs(change) / margin, 2))


# ---- the fix, step by step --------------------------------------------------------------
def fix_steps(raw):
    step1 = raw[~raw.duplicated(keep="first")]
    step2, _ = data.clean(raw)
    corv = lambda d: d[(d["wave_month"] == OCT) & (d["main_bank"] == CORVALE)]
    octn = lambda d: int((d["wave_month"] == OCT).sum())
    kes = lambda d: int(((d["wave_month"] == OCT) & (d["main_bank"] == 4)).sum())
    row = lambda step, label, what, d, changed, nps: dict(step=step, label=label, what=what, rows=len(d),
                                                          oct_rows=octn(d), kestrel=kes(d), changed=changed,
                                                          corvale_nps=_r(nps))
    return [
        row(0, "As sent", "The file as the supplier sent it", raw, 0, old_nps(corv(raw))),
        row(1, "1. Copies out", "Remove rows that appear twice", step1, len(raw) - len(step1), old_nps(corv(step1))),
        row(2, "2. Kestrel back", "Count Kestrel Bank (14) as Kestrel (4)", step2,
            int((step1["main_bank"] == 14).sum()), old_nps(corv(step2))),
        row(3, "3. Don't know out", "Leave \"don't know\" out of the score", step2, 0,
            metrics.nps_stats(corv(step2))["nps"]),
    ]


def code_steps(printed):
    """The code behind each step, read from the project's own files, with what it printed."""
    src = (config.ROOT / "clean_data.py").read_text()

    def block(start, end):
        a = src.index(start)
        return inspect.cleandoc(src[a:src.index(end, a)].rstrip())

    parts = re.split(r"\n(?=STEP |RESULT)", printed.strip())
    out_for = lambda tag: next((p.strip() for p in parts if p.startswith(tag)), "")
    return [
        dict(id="load", tab="0. Load", title="Open the supplier's file",
             plain="Read the SPSS file into a table. user_missing=True keeps \"don't know\" as the number 99, "
                   "so we can see it and decide what to do with it, instead of the reader quietly blanking it.",
             methods=["pyreadstat.read_sav", "pd.to_datetime"],
             code=inspect.getsource(data.load_raw), output=out_for("STEP 0")),
        dict(id="dupes", tab="1. Copies", title="Find and remove rows that appear twice",
             plain="duplicated() marks every row identical to an earlier row in every column. We keep the first, drop "
                   "the copy and log each one. Only exact copies are removed: the same ID with different answers "
                   "stops the build for a person to decide.",
             methods=["df.duplicated(keep='first')", "df[~mask]", "weights summed per month"],
             code=block("    # ---- Step 1", "    # ---- Step 2"), output=out_for("STEP 1")),
        dict(id="kestrel", tab="2. Kestrel", title="Put Kestrel back under its usual code",
             plain="A lookup table in the config says code 14 is the same bank as code 4, and df.loc changes those "
                   "rows. A code that is in neither the data dictionary nor this table stops the build, so nothing "
                   "is guessed.",
             methods=["df.loc[mask, col] = new", "config.RECODES"],
             code=inspect.getsource(data.clean) + "\n# tracker/config.py\nRECODES = {\"main_bank\": {14: 4}}",
             output=out_for("STEP 2")),
        dict(id="dontknow", tab="3. Don't know", title="Leave \"don't know\" out of the score",
             plain="No rows change. between(0, 10) picks the people who gave a real score, and NPS is worked out "
                   "from them alone, each counted by their weight. This is the only place NPS is calculated.",
             methods=["series.between(0, 10)", "w[mask].sum() / w.sum()"],
             code=inspect.getsource(metrics.nps_stats), output=out_for("STEP 3")),
        dict(id="save", tab="4. Save", title="Save the fixed file",
             plain="Write the cleaned table in the supplier's SPSS format, keeping labels and the \"don't know\" "
                   "setting, plus a CSV copy and a log of every row changed.",
             methods=["pyreadstat.write_sav", "df.to_csv"],
             code=block("    # ---- Write the fixed file", "    say(f\"\\nWritten"), output=out_for("RESULT")),
        dict(id="checks", tab="5. Checks", title="Check the file before any number is shown",
             plain="Fourteen checks run every month before the report is built. This one compares interviews with "
                   "the agreed 450. Any failed check stops the build with a plain message and a next step.",
             methods=["boolean counts", "PASS / WARN / FAIL messages"],
             code=inspect.getsource(checks.check_sample_size),
             output="On the file as sent:\n[FAIL] Sample size: October 2026 has 490 interviews. The agreed target "
                    "is 450, so this is +40 (+9%).\n\nOn the fixed file:\n[PASS] Sample size: October 2026 has 450 "
                    "interviews against a target of 450."),
    ]


def kestrel_counts(raw):
    """Rows that arrived under the unknown code 14, and the interviews among them once exact copies are removed."""
    k = raw["main_bank"] == 14
    return dict(kestrel_new_code=int(k.sum()), kestrel_recovered=int((k & ~raw.duplicated()).sum()))


def _oct_dont_know(raw):
    """Corvale's October "don't know" answers: in the first draft (file as sent) and once the file is fixed."""
    clean, _ = data.clean(raw)
    corv = lambda d: d[(d["wave_month"] == OCT) & (d["main_bank"] == CORVALE)]
    return dict(oct_dont_know_draft=int((corv(raw)["nps_rec"] == 99).sum()),
                oct_dont_know=int((corv(clean)["nps_rec"] == 99).sum()))


def headline(raw):
    comp = {r["brand"]: r for r in nps_compare(raw)}
    c = comp["Corvale Bank"]
    dk = raw[(raw["wave_month"] == SEP) & (raw["main_bank"] == CORVALE)]
    return dict(total_rows=len(raw), oct_rows=int((raw["wave_month"] == OCT).sum()),
                duplicates=int(raw.duplicated().sum()),
                corvale_duplicates=int((raw.duplicated() & (raw["main_bank"] == CORVALE)).sum()),
                **kestrel_counts(raw),
                corvale_draft=c["oct_draft"], corvale_correct=c["oct_correct"], corvale_change=c["change"],
                corvale_sep_sent=c["sep_sent"], corvale_sep_correct=c["sep_correct"],
                sep_dont_know=int((dk["nps_rec"] == 99).sum()), sep_people=len(dk),
                **_oct_dont_know(raw))
