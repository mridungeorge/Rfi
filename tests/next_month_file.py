"""Builds a realistic 'next month' supplier file for tests: same columns, labels and codes as the bundled
October 2026 file, but the oldest month dropped and a new November 2026 month added with different scores."""
import numpy as np
import pandas as pd
import pyreadstat

from tracker import data


def build(path, new_month=202611, seed=7, nudge_share=0.3):
    raw, labels = data.load_raw()
    raw = raw.drop_duplicates()                                    # this supplier fixed the copies
    last = int(raw["wave_month"].max())
    new = raw[raw["wave_month"] == last].copy()
    rng = np.random.default_rng(seed)
    new["resp_id"] = raw["resp_id"].max() + 1 + np.arange(len(new))
    new["wave_month"] = new_month
    new["int_date"] = new["int_date"] + pd.DateOffset(months=1)
    scored = new["nps_rec"].between(0, 10) & (rng.random(len(new)) < nudge_share)
    new.loc[scored, "nps_rec"] = (new.loc[scored, "nps_rec"] + rng.choice([-2, -1, 1, 2], scored.sum())).clip(0, 10)
    out = pd.concat([raw[raw["wave_month"] != raw["wave_month"].min()], new], ignore_index=True)
    out["int_date"] = out["int_date"].dt.date                    # stored as an SPSS date, as the supplier does
    pyreadstat.write_sav(out, str(path), variable_value_labels=labels, variable_format={"int_date": "DATE11"})
    return path
