"""Another supplier file with the same structure: the report, the sampling margins and the chat's facts all
follow it. The file is the bundled one moved on a month (tests/next_month_file.py), with different scores."""
import pandas as pd
import pytest

from tests.next_month_file import build
from tracker import data, grounding, pipeline, story

NOV, OCT = 202611, 202610


@pytest.fixture(scope="module")
def nov(tmp_path_factory):
    path = build(tmp_path_factory.mktemp("files") / "Corvale Consumer Pulse Nov26.sav")
    raw, labels = data.load_raw(path)
    return path, raw, labels


def own_nps(raw, month, code):
    """Weighted NPS worked out here from the file, independently of tracker.metrics."""
    d = raw.drop_duplicates()
    d = d[(d["wave_month"] == month) & d["nps_rec"].between(0, 10)]
    d = d[d["main_bank"].replace({14: 4}) == code]
    w = d["weight"]
    return (w[d["nps_rec"] >= 9].sum() - w[d["nps_rec"] <= 6].sum()) / w.sum() * 100


def test_the_new_latest_month_builds(nov):
    _, raw, labels = nov
    r = pipeline.run_on(raw, labels, NOV)
    assert r.ok
    corvale = r.summary.set_index("Brand").loc["Corvale Bank"]
    assert corvale["NPS"] == round(own_nps(raw, NOV, 1), 1)


def test_margins_cover_the_latest_month_and_match_the_report_change(nov):
    _, raw, labels = nov
    summary = pipeline.run_on(raw, labels, NOV).summary.set_index("Brand")
    rows = story.movement_between(raw, OCT, NOV)
    assert {r["brand"] for r in rows} == set(summary.index)
    for r in rows:
        assert r["change"] == summary.loc[r["brand"], "Change vs previous month"]
        assert r["within_sampling"] == (abs(r["change"]) <= r["margin"])


def test_chat_facts_are_about_this_file_not_the_october_story(nov):
    _, raw, labels = nov
    facts = {f["id"]: f for f in grounding.month_facts(raw, labels, every_month=True)}
    assert not [k for k in facts if k.startswith(("headline.", "old_definition.", "compare."))]
    change = facts["movement.corvale_bank.change"]
    assert "October 2026 to November 2026" in change["label"]
    assert change["value"] == facts["m202611.corvale_bank.Change vs previous month"]["value"]


def test_previous_month_crosses_the_year():
    assert story.previous_month(202601, [202512, 202601]) == 202512
    assert story.previous_month(202611, [202609, 202611]) is None


def test_csv_and_excel_copies_give_the_same_report(nov, tmp_path):
    _, raw, labels = nov
    expected = pipeline.run_on(raw, labels, NOV).summary
    raw.to_csv(tmp_path / "codes.csv", index=False)
    raw.to_excel(tmp_path / "codes.xlsx", index=False)
    for name in ("codes.csv", "codes.xlsx"):
        raw2, labels2 = data.load_raw(tmp_path / name)
        pd.testing.assert_frame_equal(pipeline.run_on(raw2, labels2, NOV).summary, expected)


def test_csv_with_text_labels_is_read_back_to_codes(nov, tmp_path):
    _, raw, labels = nov
    expected = pipeline.run_on(raw, labels, NOV).summary
    names = {1: "Corvale Bank", 2: "Northgate Bank", 3: "Harbourline", 4: "Kestrel Mutual", 5: "Copperfield Bank", 97: "Other"}
    text = raw.astype({"main_bank": object, "nps_rec": object})
    text["main_bank"] = [names.get(v, v) for v in raw["main_bank"]]  # code 14 (no dictionary label) stays a number
    text["nps_rec"] = ["Don't know" if v == 99 else v for v in raw["nps_rec"]]
    text.to_csv(tmp_path / "labels.csv", index=False)
    raw2, labels2 = data.load_raw(tmp_path / "labels.csv")
    pd.testing.assert_frame_equal(pipeline.run_on(raw2, labels2, NOV).summary, expected)


def test_a_file_missing_a_column_stops_with_a_plain_check(nov, tmp_path):
    _, raw, labels = nov
    raw.drop(columns=["weight"]).to_csv(tmp_path / "no_weight.csv", index=False)
    raw2, labels2 = data.load_raw(tmp_path / "no_weight.csv")
    r = pipeline.run_on(raw2, labels2, NOV)
    assert not r.ok
    assert any(c.name == "Columns" and c.status == "FAIL" and "weight" in c.message for c in r.checks)
