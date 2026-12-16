"""A question that ranks banks or asks how a bank is doing, with no month named, is unclear: the chat asks back."""
from tracker import retrieval

MONTHS = [202508, 202509, 202510, 202608, 202609, 202610]


def missing(q, history=()):
    return retrieval.entities(" \n ".join(list(history)[-1:] + [q]), MONTHS, 202610)["period_missing"]


def test_best_bank_with_no_month_is_unclear():
    assert missing("Which bank performed the best ?")


def test_how_a_bank_is_doing_with_no_month_is_unclear():
    assert missing("How is Kestrel doing?")


def test_named_month_is_clear():
    assert not missing("Which bank had the highest NPS in October 2026?")


def test_latest_is_clear():
    assert not missing("Who is top this month?")


def test_movement_question_is_clear():
    assert not missing("Why did Northgate drop 16.8?")


def test_reply_naming_the_month_settles_it():
    assert not missing("October", history=["Which bank performed the best ?"])


NAMES = {"kestrel_mutual": "Kestrel Mutual"}


def test_asked_back_for_all_banks_offers_highest_by_month():
    q = "Which bank performed the best ?"
    back = retrieval.which_period(q, retrieval.entities(q, MONTHS, 202610), MONTHS, NAMES)
    assert back["answer"] == ("Which period do you mean: October 2026 (the latest month), a different month, "
                              "or how the banks have moved month by month?")
    assert back["followups"][0] == "Which bank had the highest NPS in October 2026?"
    assert back["chart"] is None


def test_asked_back_for_worst_offers_lowest():
    q = "Which bank is the worst?"
    assert retrieval.which_period(q, retrieval.entities(q, MONTHS, 202610), MONTHS, NAMES)["followups"][1] == \
        "Which bank had the lowest NPS in September 2026?"


def test_asked_back_for_one_bank_is_about_that_bank():
    q = "How is Kestrel doing?"
    back = retrieval.which_period(q, retrieval.entities(q, MONTHS, 202610), MONTHS, NAMES)
    assert back["followups"] == ["How did Kestrel Mutual do in October 2026?", "How did Kestrel Mutual do in September 2026?",
                                 "How has Kestrel Mutual's NPS moved month by month?"]
