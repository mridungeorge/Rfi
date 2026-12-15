"""Read the SPSS file and clean it. No figures are calculated here."""
from dataclasses import dataclass, field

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
    df, meta = pyreadstat.read_sav(str(path), user_missing=True)
    df["int_date"] = pd.to_datetime(df["int_date"], errors="coerce")
    return df, meta.variable_value_labels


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
