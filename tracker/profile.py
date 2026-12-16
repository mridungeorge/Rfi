"""Any survey-style file (SPSS .sav, .csv, .xlsx): read it, find what is wrong, clean it, report it.

Nothing is changed silently. find_issues() lists every problem in plain words; clean() applies only
the fixes a person ticks, and returns a log of exactly what each one changed. All figures for the
"Analyse any file" page are calculated here, never in the page itself.
"""
import io
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 500_000
SPECIAL = re.compile(r"don.?t know|\bdk\b|refused|not applicable|\bn/?a\b|no answer|prefer not|not stated|missing|unsure|can.?t say",
                     re.I)
ID_NAME = re.compile(r"(^|_)(id|resp|respondent|record|case|uuid)(_|$)|^serial", re.I)
REAL_ANSWER = re.compile(r"another|other|\bterm\b", re.I)  # "Another term / prefer not to say" is an answer
PERIOD_NAME = re.compile(r"month|wave|period|quarter|date|year", re.I)
WEIGHT_NAME = re.compile(r"^(weight|wt|wgt|w8|weighting)(_|\b|$)", re.I)


def r1(x):
    return None if x is None or pd.isna(x) else float(round(float(x) + 0.0, 1))


# ---- reading --------------------------------------------------------------------------------
def load(content, name):
    """Read an uploaded file. Returns (frame, meta). Raises ValueError with a plain message."""
    if len(content) > MAX_BYTES:
        raise ValueError("The file is over 50 MB. Split it or send a smaller extract.")
    ext = Path(name).suffix.lower()
    meta = {"value_labels": {}, "column_labels": {}, "missing_values": {}}
    if ext == ".sav":
        with tempfile.NamedTemporaryFile(suffix=".sav", delete=False) as f:
            f.write(content)
            path = f.name
        try:
            df, m = pyreadstat.read_sav(path, user_missing=True)
        finally:
            Path(path).unlink(missing_ok=True)
        meta["value_labels"] = {k: {float(c): str(l) for c, l in v.items() if _is_num(c)}
                                for k, v in m.variable_value_labels.items()}
        meta["column_labels"] = {k: v for k, v in zip(m.column_names, m.column_labels) if v}
        meta["missing_values"] = m.missing_user_values or {}
    elif ext == ".csv":
        df = pd.read_csv(io.BytesIO(content), sep=None, engine="python", nrows=MAX_ROWS + 1)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(io.BytesIO(content), nrows=MAX_ROWS + 1)
    else:
        raise ValueError("Upload an SPSS (.sav), CSV (.csv) or Excel (.xlsx) file.")
    if len(df) > MAX_ROWS:
        raise ValueError(f"The file has more than {MAX_ROWS:,} rows. Send a smaller extract.")
    if df.empty:
        raise ValueError("The file has no rows.")
    df.columns = [str(c).strip() or f"column_{i + 1}" for i, c in enumerate(df.columns)]
    return df, meta


def _is_num(x):
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False


# ---- what kind of column is this -----------------------------------------------------------
def as_number(s):
    """The column as numbers when every filled value is a number (pandas may hold them as objects); else None."""
    if pd.api.types.is_bool_dtype(s):
        return None
    if pd.api.types.is_numeric_dtype(s):
        return s
    v = s.dropna()
    n = pd.to_numeric(v, errors="coerce")
    if len(v) and n.notna().all() and not pd.api.types.is_string_dtype(s):
        return pd.to_numeric(s, errors="coerce")
    return None


def weight_column(df):
    for c in df.columns:
        if WEIGHT_NAME.search(c) and pd.api.types.is_numeric_dtype(df[c]):
            return c
    return None


def is_id(df, col):
    return bool(ID_NAME.search(col)) and df[col].nunique(dropna=True) > 0.8 * df[col].notna().sum()


def scale_columns(df, meta):
    """Numeric columns that hold 0 to 10 scores (special codes such as 99 must already be missing)."""
    out = []
    for c in df.columns:
        s = as_number(df[c])
        if s is None or is_id(df, c) or c == weight_column(df):
            continue
        v = s.dropna()
        if len(v) and (v % 1 == 0).all() and v.min() >= 0 and v.max() == 10 and v.nunique() >= 3:
            out.append(c)
    return out


def kind(df, meta, col):
    s = df[col]
    if col == weight_column(df):
        return "weight"
    if is_id(df, col):
        return "id"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    if pd.api.types.is_numeric_dtype(s):
        if meta["value_labels"].get(col) and s.nunique() <= 30:
            return "category"
        v = s.dropna()
        if len(v) and (v % 1 == 0).all() and v.nunique() <= 12:
            return "category"
        return "number"
    if s.nunique(dropna=True) <= 30:
        return "category"
    return "text"


def labelled(df, meta, col):
    """The column with value labels applied, for display (codes without a label stay as they are)."""
    labels = meta["value_labels"].get(col)
    if not labels:
        return df[col]
    return df[col].map(lambda v: labels.get(float(v), v) if _is_num(v) and not pd.isna(v) else v)


# ---- finding problems -------------------------------------------------------------------------
def _special_codes(df, meta, col):
    codes = {float(c) for c, l in meta["value_labels"].get(col, {}).items() if SPECIAL.search(l) and not REAL_ANSWER.search(l)}
    codes |= {float(v) for v in meta["missing_values"].get(col, []) if _is_num(v)}
    return codes


def _canonical(series):
    """Map each text value to the most common spelling among values that differ only by case or spaces."""
    s = series.dropna().astype(str)
    key = s.str.strip().str.lower().str.replace(r"\s+", " ", regex=True)
    best = s.groupby(key).agg(lambda x: x.str.strip().value_counts().index[0])
    return {v: best[k] for v, k in zip(s, key)}


def period_column(df):
    """The column that says when each interview happened (wave, month, date), if there is one."""
    for c in df.columns:
        if PERIOD_NAME.search(c) and 2 <= df[c].nunique(dropna=True) <= 400:
            s = df[c]
            if pd.api.types.is_datetime64_any_dtype(s):
                return c, s.dt.to_period("M").astype(str)
            if as_number(s) is not None:
                return c, as_number(s)
    return None, None


def find_issues(df, meta):
    issues = []

    def add(kind_, col, count, severity, message, fix, rows, default):
        issues.append({"id": f"{kind_}:{col}" if col else kind_, "kind": kind_, "column": col, "count": int(count),
                       "severity": severity, "message": message, "fix": fix, "rows": [int(i) for i in rows[:20]],
                       "default": default})

    dup = df.duplicated(keep="first")
    if dup.any():
        add("duplicate_rows", None, dup.sum(), "high",
            f"{int(dup.sum()):,} rows are exact copies of an earlier row. Counting them would count those people twice.",
            "Remove the copies, keeping the first", list(np.flatnonzero(dup)), True)
    dedup = df[~dup]
    for c in df.columns:
        s = df[c]
        if is_id(dedup, c) or (ID_NAME.search(c) and dedup[c].duplicated().any()):
            d = dedup[c].dropna().duplicated(keep=False)
            if d.any():
                add("duplicate_id", c, d.sum(), "high",
                    f"{int(d.sum()):,} rows share a {c} with another row but have different answers. "
                    "A person needs to decide which is right.", None, list(dedup[c].dropna()[d].index), False)
        miss = s.isna() | (s.astype(str).str.strip() == "")
        if miss.any():
            add("missing", c, miss.sum(), "low" if miss.mean() < 0.2 else "medium",
                f"{int(miss.sum()):,} rows ({miss.mean():.0%}) have no value for {c}.", None, list(np.flatnonzero(miss)), False)
        if pd.api.types.is_numeric_dtype(s):
            codes = _special_codes(df, meta, c)
            sc = s.isin(codes)
            if sc.any():
                names = ", ".join(f"{int(k) if float(k).is_integer() else k} ({meta['value_labels'].get(c, {}).get(k, 'missing code')})"
                                  for k in sorted(codes) if (s == k).any())
                add("special_code", c, sc.sum(), "high",
                    f"{int(sc.sum()):,} rows in {c} hold a code that is not a real answer: {names}. "
                    "Left in, it would be averaged as if it were a score.", "Treat these codes as no answer",
                    list(np.flatnonzero(sc)), True)
            labels = meta["value_labels"].get(c, {})
            real = [float(k) for k in labels if float(k) not in codes]
            if len(labels) >= 2 and real:
                # Codes between labelled end points (a 0 to 10 scale labelled only at 0 and 10) are real answers.
                unknown = s.notna() & ~s.isin({float(k) for k in labels}) & ~sc & ((s < min(real)) | (s > max(real)))
                if unknown.any():
                    vals = ", ".join(str(int(v)) if float(v).is_integer() else str(v) for v in sorted(s[unknown].unique())[:8])
                    add("unknown_code", c, unknown.sum(), "high",
                        f"{int(unknown.sum()):,} rows in {c} use codes with no label in the file ({vals}). "
                        "Ask the supplier what they mean before reporting them.", "Set these codes to no answer",
                        list(np.flatnonzero(unknown)), False)
            v = s[~sc].dropna()
            inside = v.between(0, 10) & (v % 1 == 0)
            if len(v) >= 5 and not labels and inside.mean() >= 0.9 and v[inside].max() == 10 and (~inside).any() \
                    and not is_id(df, c) and c != weight_column(df):
                bad = s.notna() & ~sc & ~(s.between(0, 10) & (s % 1 == 0))
                add("out_of_range", c, bad.sum(), "medium",
                    f"{c} looks like a 0 to 10 score, but {int(bad.sum()):,} rows are outside that range.",
                    "Set out-of-range values to no answer", list(np.flatnonzero(bad)), False)
        elif not pd.api.types.is_datetime64_any_dtype(s):
            nonnull = s.dropna().astype(str).str.strip()
            nonnull = nonnull[nonnull != ""]
            as_num = pd.to_numeric(nonnull.str.replace(",", ""), errors="coerce")
            if len(nonnull) and as_num.notna().mean() >= 0.95:
                add("numeric_as_text", c, len(nonnull), "low",
                    f"{c} holds numbers stored as text, so it cannot be averaged.", "Convert to numbers",
                    [], True)
            else:
                canon = _canonical(s)
                changed = s.notna() & (s.astype(str).map(lambda x: canon.get(x, x)) != s.astype(str))
                if changed.any():
                    add("untidy_text", c, changed.sum(), "medium",
                        f"{int(changed.sum()):,} values in {c} are the same answer written differently "
                        "(capitals or spaces), which splits one group into several.", "Merge the spellings",
                        list(np.flatnonzero(changed)), True)
        if len(df) > 1 and s.nunique(dropna=True) == 1:
            add("constant", c, len(df), "low", f"Every row has the same value in {c}, so it tells us nothing.",
                None, [], False)
    pc, period = period_column(df)
    if pc is not None:
        latest = period.max()
        when = f"{latest:g}" if isinstance(latest, (int, float, np.number)) else str(latest)
        for c, labels in meta["value_labels"].items():
            if c == pc or c not in df.columns or len(labels) < 2:
                continue
            s = df[c]
            for code in sorted(s.dropna().unique()):
                rows = s == code
                if float(code) in _special_codes(df, meta, c) or not (period[rows] == latest).all() or (period != latest).sum() == 0:
                    continue
                name = labels.get(float(code), str(code))
                first = name.split()[0].lower() if name.split() else ""
                gone = [float(k) for k, l in labels.items() if float(k) != float(code) and l.split() and l.split()[0].lower() == first
                        and (s == float(k)).any() and not ((s == float(k)) & (period == latest)).any()]
                old = f" It looks like a new code for {labels[gone[0]]} ({gone[0]:g}), which has no rows in the latest period." \
                    if len(gone) == 1 else ""
                add("new_code", c, rows.sum(), "high",
                    f"{int(rows.sum()):,} rows in {c} use code {float(code):g} ({name}), which appears only in the "
                    f"latest period ({when}).{old} A person should confirm before the two are joined.",
                    f"Count {name} ({float(code):g}) as {labels[gone[0]]} ({gone[0]:g})" if len(gone) == 1 else None,
                    list(np.flatnonzero(rows)), False)
                if len(gone) == 1:
                    issues[-1]["recode"] = {"from": float(code), "to": gone[0]}
    w = weight_column(df)
    if w:
        s = df[w]
        bad = s.notna() & ((s <= 0) | (s > 5 * s.mean()))
        if bad.any():
            add("weight", w, bad.sum(), "medium",
                f"{int(bad.sum()):,} rows have a weight of zero or less, or more than five times the average.",
                None, list(np.flatnonzero(bad)), False)
    return issues


# ---- cleaning ---------------------------------------------------------------------------------
def clean(df, meta, issues, chosen):
    """Apply only the chosen fixes, in a fixed order. Returns (clean frame, log)."""
    out, log = df.copy(), []
    by_id = {i["id"]: i for i in issues}
    order = ["duplicate_rows", "new_code", "special_code", "unknown_code", "out_of_range", "numeric_as_text", "untidy_text"]
    for k in order:
        for fid in [x for x in chosen if x in by_id and by_id[x]["kind"] == k]:
            i, c = by_id[fid], by_id[fid]["column"]
            before = out.copy()
            if k == "duplicate_rows":
                out = out[~out.duplicated(keep="first")]
                log.append({"fix": fid, "what": "Removed exact copies of earlier rows", "rows_changed": len(before) - len(out)})
                continue
            if k == "new_code":
                if "recode" not in i:
                    continue
                out[c] = out[c].where(out[c] != i["recode"]["from"], i["recode"]["to"])
                what = f"{c}: {i['fix'][6:]}"
            elif k == "special_code":
                out[c] = out[c].where(~out[c].isin(_special_codes(df, meta, c)))
                what = f"{c}: codes that are not real answers set to no answer"
            elif k == "unknown_code":
                labels = set(meta["value_labels"].get(c, {})) | _special_codes(df, meta, c)
                out[c] = out[c].where(out[c].isna() | out[c].isin(labels))
                what = f"{c}: codes with no label set to no answer"
            elif k == "out_of_range":
                out[c] = out[c].where(out[c].isna() | (out[c].between(0, 10) & (out[c] % 1 == 0)))
                what = f"{c}: values outside 0 to 10 set to no answer"
            elif k == "numeric_as_text":
                out[c] = pd.to_numeric(out[c].astype(str).str.replace(",", "").str.strip(), errors="coerce").where(out[c].notna())
                what = f"{c}: converted from text to numbers"
            else:
                canon = _canonical(out[c])
                out[c] = out[c].map(lambda x: canon.get(str(x), x) if pd.notna(x) else x)
                what = f"{c}: spellings merged"
            changed = int((before[c].astype(str) != out[c].astype(str)).sum())
            log.append({"fix": fid, "what": what, "rows_changed": changed})
    return out.reset_index(drop=True), log


# ---- report figures ---------------------------------------------------------------------------
def nps(scores, weights=None):
    s = pd.to_numeric(scores, errors="coerce")
    w = pd.Series(1.0, index=s.index) if weights is None else pd.to_numeric(weights, errors="coerce").reindex(s.index)
    m = s.between(0, 10) & w.notna()
    s, w = s[m], w[m]
    if not len(s) or w.sum() == 0:
        return {"base": 0, "promoters": None, "passives": None, "detractors": None, "nps": None}
    share = lambda k: w[k].sum() / w.sum() * 100
    p, d = share(s >= 9), share(s <= 6)
    return {"base": int(len(s)), "promoters": r1(p), "passives": r1(share(s.between(7, 8))), "detractors": r1(d),
            "nps": r1(p - d)}


def group_table(df, metric, group, weight, meta=None):
    """Base, mean and (for 0 to 10 scores) NPS of one column within each group of another."""
    meta = meta or {"value_labels": {}}
    g = labelled(df, meta, group).astype(object).where(df[group].notna(), "(no answer)")
    g = g.map(lambda v: f"{v:g}" if isinstance(v, float) else v)
    x = pd.to_numeric(df[metric], errors="coerce")
    w = df[weight] if weight else pd.Series(1.0, index=df.index)
    is_scale = metric in scale_columns(df, meta)
    rows = []
    for name, idx in g.groupby(g, sort=False).groups.items():
        xs, ws = x.loc[idx], w.loc[idx]
        m = xs.notna()
        row = {"group": str(name), "base": int(m.sum()),
               "mean": r1((xs[m] * ws[m]).sum() / ws[m].sum()) if m.any() and ws[m].sum() else None}
        if is_scale:
            row.update({k: v for k, v in nps(xs, ws).items() if k != "base"})
        rows.append(row)
    return pd.DataFrame(rows).sort_values("base", ascending=False).reset_index(drop=True)


def shares(df, meta, col, weight=None):
    """Weighted share of each answer in a column, largest first."""
    v = labelled(df, meta, col).astype(object).where(df[col].notna(), "(no answer)").astype(str)
    w = df[weight] if weight else pd.Series(1.0, index=df.index)
    t = w.groupby(v).agg(["sum", "size"])
    return pd.DataFrame({"answer": t.index, "people": t["size"].astype(int).values,
                         "pct": [r1(x) for x in t["sum"] / t["sum"].sum() * 100]}).sort_values("pct", ascending=False).reset_index(drop=True)


def describe(df, meta):
    rows = []
    for c in df.columns:
        k = kind(df, meta, c)
        s = pd.to_numeric(df[c], errors="coerce") if k in ("number", "weight") else None
        rows.append({"column": c, "label": meta["column_labels"].get(c, ""), "kind": k,
                     "filled": int(df[c].notna().sum()), "missing": int(df[c].isna().sum()),
                     "distinct": int(df[c].nunique(dropna=True)),
                     "mean": r1(s.mean()) if s is not None else None,
                     "min": r1(s.min()) if s is not None else None, "max": r1(s.max()) if s is not None else None})
    return pd.DataFrame(rows)


def facts(df, meta, issues, name, log=None):
    """Every figure the chat may quote about an uploaded file, each named after the function that made it."""
    from .grounding import fact
    src = "tracker.profile"
    out = [fact("file.rows", f"Rows in {name}", len(df), f"{src}.load"),
           fact("file.columns", f"Columns in {name}", len(df.columns), f"{src}.load")]
    for i in issues:
        out.append(fact(f"issue.{i['id']}", f"Problem found ({i['severity']}): {i['message']}", i["count"], f"{src}.find_issues"))
    for e in log or []:
        out.append(fact(f"fixed.{e['fix']}", f"Fix applied: {e['what']}; rows changed", e["rows_changed"], f"{src}.clean"))
    w = weight_column(df)
    if w:
        out.append(fact("file.weight", f"Weight column used: {w}", w, f"{src}.weight_column"))
    scales = scale_columns(df, meta)
    cats = [c for c in df.columns if kind(df, meta, c) == "category" and 2 <= df[c].nunique() <= 12][:8]
    for c in scales:
        out.append(fact(f"scale.{c}", f"{c}: answers are scores on a 0 to 10 scale", "0 to 10", f"{src}.scale_columns"))
    for c in df.columns:
        k = kind(df, meta, c)
        if k in ("number",):
            s = pd.to_numeric(df[c], errors="coerce")
            out.append(fact(f"col.{c}.mean", f"{c}: average (unweighted)", r1(s.mean()), f"{src}.describe"))
        if k == "category" and c not in scales:
            for r in shares(df, meta, c, w).head(8).itertuples():
                out.append(fact(f"col.{c}.share.{r.answer}", f"{c}: % answering '{r.answer}' ({r.people} people)",
                                r.pct, f"{src}.shares", unit="%"))
    for c in scales[:4]:
        n = nps(df[c], df[w] if w else None)
        for k, v in n.items():
            out.append(fact(f"nps.{c}.{k}", f"{c} as NPS: {k}", v, f"{src}.nps"))
        for g in cats[:5]:
            if g == c:
                continue
            for r in group_table(df, c, g, w, meta).head(12).itertuples():
                out.append(fact(f"nps.{c}.by.{g}.{r.group}", f"{c} NPS for {g} = '{r.group}' (base {r.base})",
                                getattr(r, "nps", None), f"{src}.group_table"))
    return out
