"""Build the tracker for one month:   python build.py 2026-10

Runs the checks, writes the check report, and writes the workbook only if nothing failed.
Exit code 0 = built, 1 = a check failed (nothing is written except the check report).
"""
import argparse
import sys

from pathlib import Path

import pandas as pd

from tracker import checks, config, pipeline, workbook


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the Corvale Brand NPS Tracker for one month.")
    p.add_argument("month", help="report month, e.g. 2026-10")
    p.add_argument("--data", default=str(config.DATA_FILE), help="SPSS file to read")
    p.add_argument("--out", default=str(config.OUTPUT_DIR), help="folder for the workbook and check report")
    p.add_argument("--no-fixes", action="store_true",
                   help="check the file exactly as delivered (no de-duplication, no recodes)")
    args = p.parse_args(argv)

    try:
        month = pipeline.parse_month(args.month)
    except ValueError as e:
        p.error(str(e))

    result = pipeline.run(month, args.data, apply_fixes=not args.no_fixes)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{month // 100}-{month % 100:02d}" + ("_as_delivered" if args.no_fixes else "")
    heading = "  (file as delivered, no fixes applied)" if args.no_fixes else ""
    report = checks.format_report(result.checks, month, heading)
    (out / f"checks_{tag}.txt").write_text(report + "\n", encoding="utf-8")
    print(report)

    if not result.ok:
        print(f"\nERROR: checks failed, no workbook written for {tag}.", file=sys.stderr)
        return 1
    if args.no_fixes:
        return 0
    name = f"Corvale NPS Tracker - {pd.Timestamp(year=month // 100, month=month % 100, day=1):%b %Y}.xlsx"
    print(f"\nWorkbook written: {workbook.write(result, out / name)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
