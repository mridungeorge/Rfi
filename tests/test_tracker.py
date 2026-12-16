"""Small hand-checkable tests. Run with:  python -m pytest -q"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build
import clean_data
from tracker import checks, config, data, metrics, pipeline


def people(scores, weights=None, month=202610, bank=1, sat=4, start_id=1):
    n = len(scores)
    return pd.DataFrame({
        "resp_id": range(start_id, start_id + n), "wave_month": month,
        "int_date": pd.Timestamp(year=month // 100, month=month % 100, day=5),
        "main_bank": bank, "nps_rec": scores, "sat_overall": sat,
        "weight": weights or [1.0] * n,
    })


def test_nps_leaves_dont_know_out_of_the_base():
    # 2 promoters, 1 passive, 1 detractor, 1 don't know -> base 4, NPS = 50 - 25 = 25
    s = metrics.nps_stats(people([10, 9, 7, 3, 99]))
    assert s["base"] == 4
    assert (s["promoters"], s["passives"], s["detractors"], s["nps"]) == (50, 25, 25, 25)


def test_nps_is_weighted_but_base_is_a_count():
    # promoter weight 3, detractor weight 1 -> 75% - 25% = 50, base still 2
    s = metrics.nps_stats(people([10, 0], weights=[3.0, 1.0]))
    assert s["base"] == 2 and s["nps"] == 50


def test_satisfied_leaves_dont_know_out():
    d = people([8, 8, 8, 8])
    d["sat_overall"] = [5, 4, 2, 99]
    assert round(metrics.satisfied_pct(d), 1) == 66.7


def test_small_base_is_starred_but_base_still_shown():
    d = pd.concat([people([10] * 40, bank=1), people([10] * 5, bank=2, start_id=100)])
    s = metrics.summary(d, 202610).set_index("Brand")
    assert s.loc["Northgate Bank", "Base (n)"] == 5
    assert s.loc["Northgate Bank", "NPS"] == "*"
    assert s.loc["Corvale Bank", "NPS"] == 100.0


def test_change_is_this_month_minus_last_month():
    d = pd.concat([people([10] * 20 + [0] * 20, month=202609),              # NPS 0
                   people([10] * 30 + [0] * 10, month=202610, start_id=100)])  # NPS 50
    s = metrics.summary(d, 202610).set_index("Brand")
    assert s.loc["Corvale Bank", "Change vs previous month"] == 50.0
    assert metrics.summary(d, 202609).set_index("Brand").loc["Corvale Bank", "Change vs previous month"] == "n/a"


def test_trend_pools_respondents_rather_than_averaging_months():
    # Aug: 30 people NPS 100. Sep: 30 people NPS 100. Oct: 60 people NPS -100.
    # Pooled = (60 - 60) / 120 = 0.   Average of monthly NPS would be 33.3.
    d = pd.concat([people([10] * 30, month=202608), people([10] * 30, month=202609, start_id=100),
                   people([0] * 60, month=202610, start_id=200)])
    t = metrics.trend(d, 202610).set_index("Brand")
    assert t.loc["Corvale Bank", "3m to Oct-26"] == 0.0
    assert t.loc["Corvale Bank", "3m to Sep-26"] == "n/a"      # July is not in the data
    assert t.shape[1] == config.TREND_PERIODS


def test_month_arithmetic_crosses_the_year():
    assert metrics.shift_month(202601, -1) == 202512
    assert metrics.shift_month(202512, 1) == 202601
    assert metrics.round1(2.25) == 2.3 and metrics.round1(-2.25) == -2.3


def test_cleaning_removes_exact_copies_and_applies_recodes():
    d = people([10, 9, 8], bank=14)
    raw = pd.concat([d, d.iloc[[0]]])
    clean, log = data.clean(raw)
    assert len(clean) == 3 and len(log.duplicates_removed) == 1
    assert set(clean["main_bank"]) == {4}


def test_same_id_with_different_answers_fails_and_is_not_fixed():
    d = people([10, 9, 8])
    clash = d.iloc[[0]].assign(nps_rec=2)
    raw = pd.concat([d, clash])
    clean, log = data.clean(raw)
    c = checks.check_duplicates(raw, clean, log, 202610)
    assert c.status == checks.FAIL and "different answers" in c.message


def test_unknown_code_fails_with_the_label_from_the_file():
    raw = people([10, 9, 8], bank=22)
    clean, log = data.clean(raw)
    c = checks.check_codes(clean, {"main_bank": {22: "Newbank"}}, {"main_bank": {1, 2, 3, 4, 5, 97}}, log, 202610)
    assert c.status == checks.FAIL and "Newbank" in c.message


# ---- the real October file --------------------------------------------------------------
def test_october_file_as_delivered_fails_and_build_exits_1(tmp_path):
    r = pipeline.run(202610, apply_fixes=False)
    failed = {c.name for c in r.checks if c.status == checks.FAIL}
    assert not r.ok and r.summary is None
    assert {"One row per respondent", "Answer codes", "Sample size", "Brands present"} <= failed
    assert build.main(["2026-10", "--no-fixes", "--out", str(tmp_path)]) == 1
    assert not list(tmp_path.glob("*.xlsx"))


def test_october_build_matches_an_independent_calculation(tmp_path):
    assert build.main(["2026-10", "--out", str(tmp_path)]) == 0
    s = pipeline.run(202610).summary.set_index("Brand")
    # Independent: straight from the file with plain pandas, no tracker code.
    raw, _ = data.load_raw()
    d = raw[raw["wave_month"] == 202610].drop_duplicates()
    d = d[d["main_bank"] == 1]
    d = d[d["nps_rec"] <= 10]
    nps = (d.loc[d.nps_rec >= 9, "weight"].sum() - d.loc[d.nps_rec <= 6, "weight"].sum()) / d["weight"].sum() * 100
    assert s.loc["Corvale Bank", "Base (n)"] == len(d) == 123
    assert s.loc["Corvale Bank", "NPS"] == round(nps, 1) == 18.8
    assert s.loc["Kestrel Mutual", "Base (n)"] == 44      # arrives as code 14 in October
    assert s.loc["Total market", "Base (n)"] == 423


def test_fixed_file_passes_every_check_with_no_fixes(tmp_path, monkeypatch):
    monkeypatch.setattr(clean_data, "OUT", tmp_path)
    assert clean_data.main() == 0
    fixed = tmp_path / "Corvale Consumer Pulse Oct26 - CLEANED.sav"
    r = pipeline.run(202610, fixed, apply_fixes=False)
    assert r.ok and not [c for c in r.checks if c.status == checks.FAIL]
    s = r.summary.set_index("Brand")
    assert (s.loc["Corvale Bank", "NPS"], s.loc["Kestrel Mutual", "Base (n)"]) == (18.8, 44)
    log = pd.read_csv(tmp_path / "cleaning_log.csv")
    assert (log.step == 1).sum() == 40 and (log.step == 2).sum() == 49


def test_headline_counts_kestrel_interviews_once_copies_are_removed():
    from tracker import story
    raw = pd.concat([people([9, 9, 3], bank=14), people([9], bank=14, start_id=1)], ignore_index=True)
    raw = pd.concat([raw, people([7, 8], bank=1, start_id=10)], ignore_index=True)
    h = story.kestrel_counts(raw)
    assert h == {"kestrel_new_code": 4, "kestrel_recovered": 3}
