"""Everything that is a decision rather than a calculation lives here.

If the supplier changes a code, a brand is renamed or the sample target moves,
this is the only file that should need editing.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "Corvale Consumer Pulse Oct26.sav"
TEMPLATE = ROOT / "inputs" / "Corvale NPS Tracker - TEMPLATE.xlsx"
DICTIONARY = ROOT / "inputs" / "data_dictionary.csv"
INPUTS_DIR = ROOT / "inputs"      # last month's "(sent to client)" workbook is looked for here
OUTPUT_DIR = ROOT / "output"

# Report rows, in template order: (label, main_bank code). None = everyone, including "Other".
BRANDS = [
    ("Corvale Bank", 1),
    ("Northgate Bank", 2),
    ("Harbourline", 3),
    ("Kestrel Mutual", 4),
    ("Copperfield Bank", 5),
    ("Total market", None),
]

# Approved recodes, applied before anything is calculated: {variable: {code in file: code we report}}.
# A code that is in neither the data dictionary nor this table FAILS the build, so a person decides.
RECODES = {
    # Fieldline notes, Oct 2026: Kestrel Mutual began trading as Kestrel Bank on 1 October and
    # arrived as a new code 14. Same brand, so it continues the Kestrel row (code 4).
    "main_bank": {14: 4},
}

# Footnotes added under the Summary table from a given month onwards: (first month YYYYMM, text).
FOOTNOTES = [
    (202610, "Kestrel Mutual has traded as Kestrel Bank since 1 October 2026. The row continues the same series."),
]

MIN_BASE = 30              # rows with a base below this show * (report spec)
TREND_PERIODS = 13         # rolling periods on the Trend sheet
ROLLING_MONTHS = 3         # months pooled per period

# Check thresholds
TARGET_INTERVIEWS = 450    # completed interviews per month agreed with the supplier
SAMPLE_TOLERANCE = 0.05    # fail if the month is more than 5% away from target
WEIGHT_MEAN_TOLERANCE = 0.01   # weights should average 1.00 within each month
MAX_WEIGHT = 5.0           # warn above this: one respondent counting as 5+ people
DK_RATE_WARN = 0.10        # warn if more than 10% answer "Don't know" at the NPS question
BASE_DROP_WARN = 0.5       # warn if a brand's base halves against its previous-three-month average
