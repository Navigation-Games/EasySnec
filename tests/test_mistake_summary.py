"""Tests for the one-line mistake summary on the result screen (Grade.mistake_summary)."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest

from easysnec.grading import Course, Grade, InputData, ScoreType, join_with_and

# Frog's course, so the expected numbers are easy to follow:
# checkpoint 1 is control 32, 2 is 40, 3 is 39, and so on.
FROG = Course("Frog", False, [32, 40, 39, 38, 35, 34, 36, 37, 31, 33])

START = dt.datetime(2025, 3, 14, 9, 30, 0)
FINISH = dt.datetime(2025, 3, 14, 10, 0, 0)


def summary_for(controls, start=START, finish=FINISH) -> str:
    """Grade a card that punched these controls, in this order, against Frog."""
    punches = [
        (control, START + dt.timedelta(minutes=i + 1)) for i, control in enumerate(controls)
    ]
    card = InputData(
        card_id=123,
        start_time=start,
        finish_time=finish,
        punches=punches,
        reading_id=uuid.uuid4(),
    )
    return Grade(card, FROG, ScoreType.ANIMAL_O).mistake_summary


def test_clean_run_has_no_summary():
    assert summary_for(FROG.stations) == ""


def test_one_missed_checkpoint():
    # Skips control 40, the 2nd checkpoint.
    assert summary_for([32, 39, 38, 35, 34, 36, 37, 31, 33]) == "Missed 2"


def test_several_missed_checkpoints_use_course_position():
    # Skips controls 40, 35 and 36: the 2nd, 5th and 7th checkpoints.
    assert summary_for([32, 39, 38, 34, 37, 31, 33]) == "Missed 2, 5 and 7"


def test_missed_start_and_finish_go_in_the_same_line():
    assert (
        summary_for([32, 40, 38, 35, 34, 36, 37, 31, 33], start=None, finish=None)
        == "Missed the start, 3 and the finish"
    )


def test_out_of_order_when_nothing_is_missed():
    # Every checkpoint punched, but 1 and 2 swapped.
    assert summary_for([40, 32, 39, 38, 35, 34, 36, 37, 31, 33]) == "Out of order"


@pytest.mark.parametrize(
    "items, expected",
    [
        ([], ""),
        (["2"], "2"),
        (["2", "5"], "2 and 5"),
        (["2", "5", "7"], "2, 5 and 7"),
    ],
)
def test_join_with_and(items, expected):
    assert join_with_and(items) == expected
