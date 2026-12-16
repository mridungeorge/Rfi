"""Why the bank-code table shows more Corvale rows for October than the report's base."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import data, metrics, story

RAW, _ = data.load_raw()


def test_rows_reconcile_to_the_report_base():
    r = story.corvale_oct_rows(RAW)
    clean, _ = data.clean(RAW)
    base = metrics.summary(clean, story.OCT).set_index("Brand").loc["Corvale Bank", "Base (n)"]
    assert r["scored"] == base


def test_each_step_follows_from_the_last():
    r = story.corvale_oct_rows(RAW)
    assert r["after_copies"] == r["all_rows"] - r["copies"]
    assert r["scored"] == r["after_copies"] - r["dont_know"]


def test_all_rows_is_the_bank_code_table_figure():
    corvale = next(b for b in story.bank_codes(RAW, data.load_raw()[1]) if b["code"] == 1)
    assert story.corvale_oct_rows(RAW)["all_rows"] == corvale["oct"]
