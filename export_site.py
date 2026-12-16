"""Export every figure the React site shows into one JSON file.

    python export_site.py

Run it whenever the data file changes. The site does no calculation of its own: it only
displays what this script writes, which comes from the same code as the workbook and Streamlit.

Writes:
  web/public/data/site.json                         all figures, checks, steps and code
  web/public/data/corvale_raw.csv                   the supplier's file, as a table (for the data explorer)
  web/public/data/corvale_cleaned.csv               the fixed file
"""
import json
import shutil
import sys
from dataclasses import asdict
from datetime import datetime, timezone

import pandas as pd

import clean_data
from tracker import retrieval, assistant, config, data, grounding, metrics, pipeline, story

WEB = config.ROOT / "web" / "public" / "data"



def records(df):
    return None if df is None else json.loads(df.to_json(orient="records"))



def _base_range(report):
    bases = [r["Base (n)"] for rep in report.values() for r in rep["summary"] if r["Brand"] != "Total market"]
    return [min(bases), max(bases)]

def main():
    clean_data.main()                                   # refreshes output/cleaning_steps.txt and the fixed file
    raw, labels = data.load_raw()
    months = sorted(raw["wave_month"].dropna().astype(int).unique())

    report = {}
    for m in months:
        r = pipeline.run_on(raw, labels, m)
        report[str(m)] = dict(label=metrics.month_label(m), ok=r.ok, checks=[asdict(c) for c in r.checks],
                              summary=records(r.summary), trend=records(r.trend))
    as_sent = pipeline.run_on(raw, labels, story.OCT, apply_fixes=False)

    site = dict(
        generated=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        headline=story.headline(raw),
        columns=[dict(name=n, meaning=t) for n, t in story.COLUMNS],
        months=story.months_count(raw),
        oct_days=story.oct_days(raw),
        duplicates=story.duplicate_pairs(raw, labels),
        bank_codes=story.bank_codes(raw, labels),
        september=story.september_breakdown(raw),
        september_sums=story.september_sums(raw),
        nps_compare=story.nps_compare(raw),
        movement=story.movement(raw),
        corvale_oct_rows=story.corvale_oct_rows(raw),
        movement_month=str(story.OCT),   # the report month the movement margins belong to
        # Every month against the month before, with sampling margins, for the report's change colouring.
        movement_by_month={str(m): story.movement_between(raw, story.previous_month(m, months), m)
                           for m in months if story.previous_month(m, months)},
        old_definition=story.old_definition(raw),
        fix_steps=story.fix_steps(raw),
        code_steps=story.code_steps((config.OUTPUT_DIR / "cleaning_steps.txt").read_text()),
        as_sent_checks=[asdict(c) for c in as_sent.checks],
        report=report,
        latest_month=str(months[-1]),
        min_base=config.MIN_BASE,
        # Smallest and largest single-month base of any bank row, for the chart notes.
        bank_base_range=_base_range(report),
        # The chat (web/api/chat.js) answers only from these facts, under the same rules as the Streamlit app.
        assistant=dict(rules=assistant.RULES, models=assistant.MODELS, charts=grounding.TRACKER_CHARTS,
                       facts=grounding.tracker_facts(raw, labels, every_month=True)),
    )
    WEB.mkdir(parents=True, exist_ok=True)
    (WEB / "site.json").write_text(json.dumps(site, ensure_ascii=False, indent=1), encoding="utf-8")
    vectors = retrieval.fact_vectors(site["assistant"]["facts"])
    if vectors:
        (WEB / "fact_vectors.json").write_text(json.dumps(vectors), encoding="utf-8")
        print(f"Embedded {len(vectors['ids'])} chat facts for retrieval")
    else:
        print("No NVIDIA key here: fact_vectors.json not rebuilt (the chat falls back to keyword search)")

    out = raw.copy()
    out.insert(0, "file_row", range(1, len(out) + 1))
    codes = [c for c in out.columns if c not in ("int_date", "weight")]
    out["problem"] = story.row_flags(raw)                # the explorer highlights from this, it works nothing out
    out.astype({c: int for c in codes}).assign(int_date=out["int_date"].dt.date).to_csv(WEB / "corvale_raw.csv", index=False)
    shutil.copy(config.OUTPUT_DIR / "Corvale Consumer Pulse Oct26 - CLEANED.csv", WEB / "corvale_cleaned.csv")
    print(f"\nExported {len(report)} months to {WEB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
