"""The chat's fact search: names in the question pull in their facts, rankings come with 'which is highest'."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import retrieval

MONTHS = [202601, 202602, 202603, 202609, 202610]
BANKS = ["corvale_bank", "northgate_bank", "harbourline", "kestrel_mutual", "copperfield_bank", "total_market"]
COLS = ["Base (n)", "Promoters %", "Detractors %", "NPS", "Satisfied %"]
FACTS = ([{"id": "definition.nps", "label": "NPS definition", "value": "", "unit": ""},
          {"id": "headline.corvale_correct", "label": "Corvale October NPS corrected", "value": 18.8, "unit": ""}]
         + [{"id": f"m{m}.{b}.{c}", "label": f"{b.replace('_', ' ').title()}, {m}: {c}", "value": 1.0, "unit": ""}
            for m in MONTHS for b in BANKS for c in COLS]
         + [{"id": f"m{m}.ranking.{c}", "label": f"{m}: banks ranked by {c}", "value": "x", "unit": ""}
            for m in MONTHS for c in COLS])


def pick(question, history=()):
    return {f["id"] for f in retrieval.select(question, list(history), FACTS, MONTHS, 202610)["facts"]}


def test_a_named_bank_and_month_bring_that_whole_row():
    ids = pick("What was Northgate's satisfaction in March 2026?")
    assert {f"m202603.northgate_bank.{c}" for c in COLS} <= ids


def test_a_month_without_a_year_means_its_latest_occurrence():
    assert retrieval.entities("How was September?", MONTHS, 202610)["months"] == [202609]


def test_last_month_brings_both_readings_so_the_answer_can_name_one():
    assert set(retrieval.entities("Who led last month?", MONTHS, 202610)["months"]) == {202610, 202609}


def test_which_is_highest_brings_the_ranking_fact():
    ids = pick("Which bank had the most detractors in October?")
    assert "m202610.ranking.Detractors %" in ids


def test_core_facts_always_come():
    ids = pick("Hello")
    assert {"definition.nps", "headline.corvale_correct"} <= ids


def test_a_follow_up_keeps_the_month_of_the_question_before():
    ids = pick("And Corvale?", ["What was Northgate's satisfaction in March 2026?"])
    assert "m202603.corvale_bank.Satisfied %" in ids


def test_a_bank_with_no_month_brings_its_nps_every_month():
    ids = pick("How has Harbourline moved over time?")
    assert {f"m{m}.harbourline.NPS" for m in MONTHS} <= ids
