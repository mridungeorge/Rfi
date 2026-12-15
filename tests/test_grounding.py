"""The chat's guard rails: facts carry sources, replies are parsed strictly, and every number is checked."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import data, grounding

FACTS = [
    grounding.fact("corvale_oct", "Corvale Bank NPS, October 2026, corrected", 18.8, "tracker.story.headline"),
    grounding.fact("corvale_change", "Corvale Bank NPS change on September 2026", -2.3, "tracker.story.headline"),
    grounding.fact("corvale_promoters", "Corvale Bank promoters %, October 2026", 46.3, "pipeline summary", unit="%"),
]


def test_numbers_in_reads_decimals_percentages_commas_and_real_minus():
    assert grounding.numbers_in("NPS is 18.8, down −2.3; 46.3% of 7,240 rows") == [18.8, -2.3, 46.3, 7240]


def test_numbers_in_skips_markdown_list_markers():
    assert grounding.numbers_in("1. First point\n2. Second point") == []


def test_verify_accepts_numbers_found_in_the_cited_facts():
    result = grounding.verify("Corvale's October NPS is 18.8, 2.3 below September.", ["corvale_oct", "corvale_change"], FACTS)
    assert result["ok"] and result["unsupported"] == []


def test_verify_flags_a_number_that_is_in_no_cited_fact():
    result = grounding.verify("Corvale's October NPS is 21.4.", ["corvale_oct"], FACTS)
    assert not result["ok"]
    assert result["unsupported"] == [21.4]


def test_verify_does_not_accept_a_number_from_a_fact_that_was_not_cited():
    result = grounding.verify("Promoters were 46.3%.", ["corvale_oct"], FACTS)
    assert result["unsupported"] == [46.3]


def test_verify_flags_source_ids_that_do_not_exist():
    result = grounding.verify("NPS is 18.8.", ["corvale_oct", "made_up"], FACTS)
    assert result["unknown_sources"] == ["made_up"]
    assert not result["ok"]


def test_verify_allows_numbers_the_user_asked_about():
    result = grounding.verify("There is no figure for 2019 in the data.", [], FACTS, question="What was NPS in 2019?")
    assert result["ok"]


def test_parse_reply_reads_json_wrapped_in_a_code_fence():
    text = '```json\n{"answer": "NPS is 18.8.", "sources": ["corvale_oct"], "chart": {"id": "nps_by_bank"}}\n```'
    r = grounding.parse_reply(text, chart_ids={"nps_by_bank"})
    assert r["answer"] == "NPS is 18.8." and r["sources"] == ["corvale_oct"] and r["chart"] == {"id": "nps_by_bank"}


def test_parse_reply_drops_a_chart_that_is_not_in_the_catalogue():
    r = grounding.parse_reply('{"answer": "x", "sources": [], "chart": {"id": "rm -rf"}}', chart_ids={"nps_by_bank"})
    assert r["chart"] is None


def test_parse_reply_falls_back_to_plain_text_when_not_json():
    r = grounding.parse_reply("Sorry, I can't tell.", chart_ids=set())
    assert r["answer"] == "Sorry, I can't tell." and r["sources"] == []


def test_tracker_facts_have_unique_ids_sources_and_the_headline_figure():
    raw, labels = data.load_raw()
    facts = grounding.tracker_facts(raw, labels)
    ids = [f["id"] for f in facts]
    assert len(ids) == len(set(ids))
    assert all(f["source"] for f in facts)
    by_id = {f["id"]: f for f in facts}
    assert by_id["headline.corvale_correct"]["value"] == 18.8
    assert by_id["headline.corvale_draft"]["value"] == 4.8
