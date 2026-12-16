"""Read the supplier file (SPSS, or the same columns as CSV or Excel) and clean it. No figures are calculated here."""
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pyreadstat

from . import config


@dataclass
class CleaningLog:
    """What the cleaning step changed, so the checks can report it in plain words."""
    duplicates_removed: pd.DataFrame = field(default_factory=pd.DataFrame)  # the dropped rows
    recodes_applied: list = field(default_factory=list)  # (variable, from, to, rows, months)


def load_raw(path=config.DATA_FILE):
    """Return the file exactly as delivered, plus the value labels stored inside it.

    user_missing=True keeps "Don't know" as the number 99 rather than letting the reader
    silently blank it. We want to see every code the supplier sent and deal with it on purpose.
    """
    if Path(path).suffix.lower() not in (".csv", ".xlsx", ".xls"):
        df, meta = pyreadstat.read_sav(str(path), user_missing=True)
        df["int_date"] = pd.to_datetime(df["int_date"], errors="coerce")
        return df, meta.variable_value_labels
    # The same columns as a CSV or Excel export. Its value labels come from the data dictionary, and a column
    # exported as text ("Corvale Bank", "Don't know") is turned back into the dictionary's codes. Text the
    # dictionary does not know becomes blank, so the checks stop the report and say which field.
    df = pd.read_csv(path) if Path(path).suffix.lower() == ".csv" else pd.read_excel(path)
    labels = dictionary_labels()
    for var, codes in labels.items():
        if var in df.columns and not pd.api.types.is_numeric_dtype(df[var]):
            by_text = {str(lab).strip().lower(): code for code, lab in codes.items()}
            text = df[var].astype(str).str.strip().str.lower()
            df[var] = pd.to_numeric(df[var], errors="coerce").fillna(text.map(by_text))
    for col in df.columns:
        if col != "int_date" and not pd.api.types.is_numeric_dtype(df[col]):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["int_date"] = pd.to_datetime(df["int_date"], errors="coerce")
    return df, labels


def dictionary_labels(path=config.DICTIONARY):
    """Value labels from the data dictionary, in the shape pyreadstat gives: {variable: {code: label}}."""
    d = pd.read_csv(path)
    d = d[d["code"].notna() & d["code_label"].notna()]
    return {var: {float(r.code): r.code_label for r in g.itertuples()} for var, g in d.groupby("variable")}


def load_dictionary(path=config.DICTIONARY):
    """Valid codes per variable from the data dictionary: {variable: {codes}}."""
    d = pd.read_csv(path)
    d = d[d["code"].notna()]
    return {var: set(g["code"].astype(float)) for var, g in d.groupby("variable")}


def clean(raw, apply_fixes=True):
    """Apply the two fixes we are allowed to make ourselves. Returns (clean data, log).

    1. Drop rows that are exact copies of another row (same respondent, same answers).
       A resent upload creates these; counting a person twice breaks "each respondent counts once".
    2. Apply the approved recodes in config.RECODES.

    Anything else (same ID with different answers, an unknown code) is left alone and
    caught by the checks, because it needs a person's decision.
    """
    log = CleaningLog()
    df = raw.copy()
    if not apply_fixes:
        return df, log

    is_copy = df.duplicated(keep="first")
    log.duplicates_removed = df[is_copy]
    df = df[~is_copy].copy()

    for var, mapping in config.RECODES.items():
        for old, new in mapping.items():
            hit = df[var] == old
            if hit.any():
                months = sorted(df.loc[hit, "wave_month"].astype(int).unique())
                log.recodes_applied.append((var, old, new, int(hit.sum()), months))
                df.loc[hit, var] = new
    return df, log
