"""Tests for Grade.mistake_summary."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest

from easysnec.grading import (
    Course,
    Grade,
    InputData,
    ScoreType,
    highlight,
    join_with_and,
    out_of_place_positions,
)

# position 1 is control 32, 2 is 40, 3 is 39, ...
FROG = Course("Frog", False, [32, 40, 39, 38, 35, 34, 36, 37, 31, 33])

START = dt.datetime(2025, 3, 14, 9, 30, 0)
FINISH = dt.datetime(2025, 3, 14, 10, 0, 0)


def summary_for(controls, start=START, finish=FINISH) -> str:
    """Summary for a card that punched `controls`, graded against Frog."""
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


def test_wrong_order_lists_the_punch_order_and_highlights_the_misplaced_number():
    # 2 and 3 swapped
    dash = " - "
    expected = "All found, but wrong order:  \n" + dash.join(
        ["1", highlight(3), "2", "4", "5", "6", "7", "8", "9", "10"]
    )
    assert summary_for([32, 39, 40, 38, 35, 34, 36, 37, 31, 33]) == expected


def test_missed_checkpoints_win_over_wrong_order():
    # swapped 2 and 3, and skipped 10
    assert summary_for([32, 39, 40, 38, 35, 34, 36, 37, 31]) == "Missed 10"


@pytest.mark.parametrize(
    "order, expected",
    [
        ([1, 2, 3, 4, 5], set()),
        ([1, 3, 2, 4, 5], {3}),  # tie: the one that came too early
        ([1, 5, 2, 3, 4], {5}),
        ([3, 1, 2, 4, 5], {3}),
        ([2, 1, 4, 3, 5], {2, 4}),
    ],
)
def test_out_of_place_positions(order, expected):
    assert out_of_place_positions(order) == expected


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


def test_extra_and_early_punches_on_a_correct_run_have_no_summary():
    # Control 38 punched early, then the whole course in order.
    assert summary_for([38] + FROG.stations) == ""
