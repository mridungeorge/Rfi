"""October's moves against their sampling margins, and Corvale under the old definition."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tracker import config, data, story

RAW, _ = data.load_raw()


def test_movement_has_one_row_per_report_row():
    assert [r["brand"] for r in story.movement(RAW)] == [b for b, _ in config.BRANDS]


def test_corvale_october_move_is_within_sampling():
    corvale = next(r for r in story.movement(RAW) if r["brand"] == "Corvale Bank")
    assert corvale["change"] == -2.3
    assert corvale["within_sampling"] is True
    assert corvale["margin"] > abs(corvale["change"])


def test_within_sampling_means_the_change_is_inside_the_margin():
    for r in story.movement(RAW):
        assert r["within_sampling"] == (abs(r["change"]) <= r["margin"]), r


def test_old_definition_gives_corvale_9_7():
    old = story.old_definition(RAW)
    assert old["oct_old"] == 9.7
    assert old["sep_sent"] == story.september_as_sent()["Corvale Bank"]
    assert old["change"] == -3.6
    assert old["within_sampling"] is True
