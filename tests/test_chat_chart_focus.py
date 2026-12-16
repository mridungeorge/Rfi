"""The chat's bank chart highlights the bank the answer is about, not always Corvale."""
from tracker import data
from views import chartkit

RAW, LABELS = data.load_raw()


def highlighted(spec):
    chart, _, _ = chartkit.tracker_chart(spec, RAW, LABELS, "bundled")
    rows = next(iter(chart.to_dict()["datasets"].values()))
    return [r["Brand"] for r in rows if r.get("focus")]


def test_named_bank_is_highlighted():
    assert highlighted({"id": "nps_by_bank", "brand": "Harbourline"}) == ["Harbourline"]


def test_corvale_when_no_bank_named():
    assert highlighted({"id": "nps_by_bank"}) == ["Corvale Bank"]


def test_unknown_bank_falls_back_to_corvale():
    assert highlighted({"id": "nps_by_bank", "brand": "Not a bank"}) == ["Corvale Bank"]
