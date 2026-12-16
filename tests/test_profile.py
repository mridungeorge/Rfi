"""Any-file analysis: read, find problems, clean, and report, on small hand-checkable frames."""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import profile


def survey():
    return pd.DataFrame({
        "resp_id": [1, 2, 3, 3, 4, 5],
        "region": ["North", "north ", "South", "South", "South", None],
        "score": [10, 9, 3, 3, 99, 7],
        "weight": [1.0, 1.0, 2.0, 2.0, 1.0, 1.0],
    })


META = {"value_labels": {"score": {99: "Don't know"}}, "column_labels": {}, "missing_values": {}}


def kinds(issues):
    return {(i["kind"], i["column"]) for i in issues}


def test_load_csv_reads_rows_and_columns():
    df, meta = profile.load(b"a,b\n1,x\n2,y\n", "file.csv")
    assert df.shape == (2, 2) and meta["value_labels"] == {}


def test_load_rejects_an_unknown_file_type():
    with pytest.raises(ValueError):
        profile.load(b"hello", "notes.docx")


def test_finds_exact_duplicate_rows():
    i = {x["kind"]: x for x in profile.find_issues(survey(), META)}["duplicate_rows"]
    assert i["count"] == 1


def test_finds_special_codes_from_value_labels():
    assert ("special_code", "score") in kinds(profile.find_issues(survey(), META))


def test_finds_missing_values_and_untidy_text():
    found = kinds(profile.find_issues(survey(), META))
    assert ("missing", "region") in found
    assert ("untidy_text", "region") in found


def test_finds_values_outside_a_0_to_10_scale_without_labels():
    df = pd.DataFrame({"rating": [0, 5, 10, 11, 7, 8, 9, 3, 2, 1]})
    found = {x["kind"]: x for x in profile.find_issues(df, {"value_labels": {}, "column_labels": {}, "missing_values": {}})}
    assert found["out_of_range"]["count"] == 1


def test_clean_applies_only_the_chosen_fixes_and_logs_them():
    df = survey()
    issues = profile.find_issues(df, META)
    dup = next(i["id"] for i in issues if i["kind"] == "duplicate_rows")
    clean, log = profile.clean(df, META, issues, [dup])
    assert len(clean) == 5
    assert log == [{"fix": dup, "what": "Removed exact copies of earlier rows", "rows_changed": 1}]
    assert 99 in clean["score"].values  # not chosen, so left alone


def test_clean_special_codes_become_missing_not_zero():
    df = survey()
    issues = profile.find_issues(df, META)
    sc = next(i["id"] for i in issues if i["kind"] == "special_code")
    clean, _ = profile.clean(df, META, issues, [sc])
    assert clean["score"].isna().sum() == 1 and 99 not in clean["score"].values


def test_scale_columns_detects_0_to_10():
    assert profile.scale_columns(survey().replace({99: None}), META) == ["score"]


def test_nps_is_weighted_and_ignores_missing():
    # promoters 10, 9 (w 1+1); detractor 3 (w 2); passive 7 (w 1); missing ignored -> 2/5*100 - 2/5*100 = 0
    s = pd.Series([10, 9, 3, None, 7]); w = pd.Series([1, 1, 2, 1, 1])
    assert profile.nps(s, w) == {"base": 4, "promoters": 40.0, "passives": 20.0, "detractors": 40.0, "nps": 0.0}


def test_group_table_reports_base_and_mean_per_group():
    df = pd.DataFrame({"g": ["a", "a", "b"], "x": [2.0, 4.0, 10.0]})
    t = profile.group_table(df, "x", "g", None)
    assert t.set_index("group").loc["a", "mean"] == 3.0 and t.set_index("group").loc["b", "base"] == 1


def test_profile_facts_cover_rows_and_each_issue():
    df = survey()
    issues = profile.find_issues(df, META)
    facts = profile.facts(df, META, issues, "survey.csv")
    ids = {f["id"] for f in facts}
    assert "file.rows" in ids and all(f"issue.{i['id']}" in ids for i in issues)


def test_flags_a_code_that_first_appears_in_the_latest_period_and_offers_the_similar_old_code():
    df = pd.DataFrame({"month": [1] * 6 + [2] * 6,
                       "bank": [1, 1, 4, 4, 4, 1, 1, 1, 14, 14, 14, 1]})
    meta = {"value_labels": {"bank": {1: "Corvale Bank", 4: "Kestrel Mutual", 14: "Kestrel Bank"}},
            "column_labels": {}, "missing_values": {}}
    i = {x["kind"]: x for x in profile.find_issues(df, meta)}["new_code"]
    assert i["count"] == 3 and "Kestrel Mutual" in i["message"]
    clean, log = profile.clean(df, meta, [i], [i["id"]])
    assert (clean["bank"] == 14).sum() == 0 and (clean["bank"] == 4).sum() == 6


def test_scale_with_only_end_points_labelled_is_not_unknown_codes():
    df = pd.DataFrame({"rec": [0, 3, 5, 8, 10, 99]})
    meta = {"value_labels": {"rec": {0: "Not at all likely", 10: "Extremely likely", 99: "Don't know"}},
            "column_labels": {}, "missing_values": {}}
    assert "unknown_code" not in {x["kind"] for x in profile.find_issues(df, meta)}


def test_a_real_answer_that_mentions_prefer_not_is_kept():
    df = pd.DataFrame({"gender": [1, 2, 3, 1]})
    meta = {"value_labels": {"gender": {1: "Woman", 2: "Man", 3: "Another term / prefer not to say"}},
            "column_labels": {}, "missing_values": {}}
    assert "special_code" not in {x["kind"] for x in profile.find_issues(df, meta)}


def test_an_answer_naming_the_0_to_10_scale_can_be_verified():
    """Saying "0-10 scores" is not a made-up figure: the scale is a fact the answer can cite."""
    from tracker import grounding
    df = survey()
    issues = profile.find_issues(df, META)
    clean, log = profile.clean(df, META, issues, [i["id"] for i in issues])
    facts = profile.facts(clean, META, issues, "survey.csv", log)
    scale = [f for f in facts if f["id"] == "scale.score"]
    assert scale, "each 0 to 10 column gets a scale fact"
    answer = "99 is a \"Don't know\" code; left in, it would be averaged as if it were a real 0‑10 score."
    dk = [f["id"] for f in facts if f["id"].startswith("issue.") and "99" in f["label"]]
    assert grounding.verify(answer, ["scale.score"] + dk, facts)["ok"]
