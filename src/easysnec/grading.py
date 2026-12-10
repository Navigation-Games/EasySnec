from __future__ import annotations

import datetime as dt
import uuid

# from pydantic.dataclasses import dataclass
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pyxdameraulevenshtein import damerau_levenshtein_distance
from collections.abc import Iterable
from easysnec.courses import Course, ANIMAL_MAPPING, EMOJI_MAPPING

import slint


class SuccessStatus(Enum):
    SUCCESS = 1
    INCOMPLETE = 2  # no start/finish time or start >= finish
    MISSES = 3  # or wrong order


class ScoreType(Enum):
    SCORE_O = 1
    CLASSIC_O = 2
    ANIMAL_O = 3


@dataclass(frozen=True)
class InputData:
    card_id: int
    start_time: dt.datetime | None
    finish_time: dt.datetime | None
    punches: list[tuple[int, dt.datetime]]  # TODO: split into punches and times???
    reading_id: (
        uuid.UUID
    )  # TODO: this should be generated internally, and not taken as an arg

    @classmethod
    def from_si_result(self, si_result: dict) -> InputData:
        # TODO: this seems like exactly the sort of thing Pydantic is well suited for
        return InputData(
            card_id=si_result["card_number"],
            start_time=si_result["start"],
            finish_time=si_result["finish"],
            punches=si_result["punches"],
            reading_id=uuid.uuid4(),
            # other keys: 'check' (datetime), 'clear' (usually None)
        )

    @cached_property
    def stations(self) -> list[int]:
        return [punch[0] for punch in self.punches]

    def get_closest_course(self, courses: Iterable[Course]) -> Course:
        # return the course most similar to what the user did, according to damerau_levenshtein
        return min(
            courses,
            key=lambda course: damerau_levenshtein_distance(
                self.stations, course.stations
            ),
        )

    def get_courses_sorted(self, courses: Iterable[Course]) -> Iterable[Course]:
        return sorted(
            courses,
            key=lambda course: damerau_levenshtein_distance(
                self.stations, course.stations
            ),
        )

    def score_against(
        self, course: Course, score_type: ScoreType = ScoreType.ANIMAL_O
    ) -> Grade:
        return Grade(self, course, score_type)


@dataclass(frozen=True)
class Grade:
    input_data: InputData
    course: Course
    score_type: ScoreType

    @cached_property
    def status(self) -> SuccessStatus:
        if (
            not (self.input_data.finish_time and self.input_data.start_time)
            or self.input_data.finish_time < self.input_data.start_time
        ):
            return SuccessStatus.INCOMPLETE
        elif self.course.stations == self.input_data.stations:
            return SuccessStatus.SUCCESS
        elif (
            set(self.course.stations) == set(self.input_data.stations)
            and self.score_type is ScoreType.SCORE_O
        ):
            return SuccessStatus.SUCCESS
        else:
            return SuccessStatus.MISSES

    @cached_property
    def score(self) -> float:
        if self.status is SuccessStatus.INCOMPLETE:
            return 0

        match self.score_type:
            case ScoreType.SCORE_O:
                # return the number of visited stations that are also in the course description
                return len(
                    set(self.course.stations).intersection(
                        set(self.input_data.stations)
                    )
                )
            case ScoreType.CLASSIC_O | ScoreType.ANIMAL_O:
                # we care about order. Score is time if you did the course correctly, else 0
                if self.course.stations == self.input_data.stations:
                    d = self.input_data
                    assert d.finish_time is not None and d.start_time is not None
                    return 1 / (d.finish_time - d.start_time).seconds
                else:
                    # TODO: see triResultatsScore() and getMissed() in ResultatPuce.java from EasyGecNG
                    return 0

        raise ValueError(f"I don't know how to score {self.score_type}")

    @cached_property
    def missed_checkpoints(self) -> list[int]:
        if self.status is SuccessStatus.SUCCESS:
            return []

        # TODO - make sure this is ordered correctly!
        return [
            station
            for station in self.course.stations
            if station not in self.input_data.stations
        ]
        # return [
        #     EMOJI_MAPPING.get(checkpoint, str(checkpoint))
        #     for checkpoint in missed_checkpoints
        # ]

    @cached_property
    def missed_checkpoint_indices(self) -> list[int]:
        return [
            index
            for index, station in enumerate(self.course.stations)
            if station not in self.input_data.stations
        ]

    @cached_property
    def extra_checkpoints(self) -> list[str]:
        if self.status is SuccessStatus.SUCCESS:
            return []
        extra_checkpoints = [
            station
            for station in self.input_data.stations
            if station not in self.course.stations
        ]
        return [
            EMOJI_MAPPING.get(checkpoint, str(checkpoint))
            for checkpoint in extra_checkpoints
        ]

    @cached_property
    def scoring_output(self) -> str:
        match self.status:
            case SuccessStatus.SUCCESS:
                scoring_output = ""
            case SuccessStatus.MISSES:
                scoring_output = ""
                if self.missed_checkpoints:
                    scoring_output += (
                        "Missing checkpoints: "
                        + ", ".join(map(str, self.missed_checkpoints))
                        + "\n"
                    )
                if self.extra_checkpoints:
                    scoring_output += "Extra checkpoints: " + ", ".join(
                        self.extra_checkpoints
                    )
            case SuccessStatus.INCOMPLETE:
                scoring_output = "Missing start or finish checkpoint!"
            case _:
                scoring_output = ""

        return scoring_output

    @cached_property
    def punch_order(self) -> list[int]:
        """The order the runner visited the course's checkpoints, by course position.

        For a course whose checkpoints are 1, 2, 3, 4, 5, a runner who swapped the
        2nd and 3rd gives [1, 3, 2, 4, 5]. Punches at controls that aren't on this
        course are left out, and a checkpoint punched twice counts only the first time.
        """
        order = []
        for station in self.input_data.stations:
            if station in self.course.stations:
                position = self.course.stations.index(station) + 1
                if position not in order:
                    order.append(position)
        return order

    @cached_property
    def mistake_summary(self) -> str:
        """One line for the result screen saying what went wrong.

        Checkpoints are named by their position in the course (1 for the first
        checkpoint, 2 for the second, ...), not by control code, because that's
        how kids count them on their map.

        The line is Markdown, so out-of-place numbers can be highlighted. Examples:
            "Missed 2, 5 and 7"
            "Missed the start, 3 and the finish"
            "All found, but wrong order:  \n1 - **3** - 2 - 4 - 5"
                (two lines; the 3 is highlighted, see highlight())
            ""                                      (a clean run)

        Missed checkpoints come first: if anything was missed, that's the line.
        """
        missed = [str(index + 1) for index in self.missed_checkpoint_indices]
        if not self.input_data.start_time:
            missed.insert(0, "the start")
        if not self.input_data.finish_time:
            missed.append("the finish")
        if missed:
            return "Missed " + join_with_and(missed)

        order = self.punch_order
        if order != sorted(order):
            out_of_place = out_of_place_positions(order)
            numbers = [highlight(n) if n in out_of_place else str(n) for n in order]
            # The sequence goes on its own line: in Markdown, two spaces before a
            # newline mean "line break here".
            # Note: if the sequence itself wraps, a line can start with "- ". Slint's
            # StyledText ignores non-breaking spaces, so there's no easy way to prevent it.
            return "All found, but wrong order:  \n" + " - ".join(numbers)
        return ""

    def to_slint(self, SlintGrade, SlintMistake, SlintMistakeType):
        mistakes = [
            SlintMistake(checkpoint=c + 1, type=SlintMistakeType.missed)
            for c in self.missed_checkpoint_indices
        ]

        if not self.input_data.start_time:
            mistakes.insert(
                0,
                SlintMistake(
                    checkpoint=-1,  # This is a hack. Type should be sufficient but for whatever reason slint is struggling to detect it
                    type=SlintMistakeType.no_start,
                ),
            )
        if not self.input_data.finish_time:
            mistakes.append(
                SlintMistake(
                    checkpoint=-2,  # This is a hack. Type should be sufficient but for whatever reason slint is struggling to detect it
                    type=SlintMistakeType.no_finish,
                )
            )

        if (
            self.status != SuccessStatus.SUCCESS
            and len(self.missed_checkpoint_indices) == 0
            and self.input_data.start_time
            and self.input_data.finish_time
        ):
            mistakes.append(SlintMistake(checkpoint=-3, type=SlintMistakeType.shuffle))

        # TODO: There ought to be some sort of mapping from slint's enums to ours
        if self.status == SuccessStatus.SUCCESS:
            status = "success"
        if self.status == SuccessStatus.INCOMPLETE:
            status = "incomplete"
        if self.status == SuccessStatus.MISSES:
            status = "misses"

        if not self.input_data.start_time or not self.input_data.finish_time:
            time_text = ""
        else:
            time_delta = self.input_data.finish_time - self.input_data.start_time
            minutes = int(time_delta.seconds / 60)
            seconds = time_delta.seconds % 60
            time_text = f"{minutes:02}:{seconds:02}"

        return SlintGrade(
            course=self.course.course_name,
            result=status,
            time=time_text,
            mistakes=slint.ListModel(mistakes),
            # The result screen shows this one line instead of the mistakes list.
            summary=slint.StyledText.from_markdown(self.mistake_summary),
        )


# Color for out-of-place numbers in the wrong-order sequence. A strong red that still
# reads well on the light background.
HIGHLIGHT_COLOR = "#d62d20"


def highlight(number: int) -> str:
    """Markdown for a number shown in bold and red on the result screen."""
    return f'<font color="{HIGHLIGHT_COLOR}">**{number}**</font>'


def out_of_place_positions(order: list[int]) -> set[int]:
    """The numbers to highlight in a wrong-order punch sequence.

    We keep the longest run of numbers that are already in the right order
    (they don't have to be next to each other), and call everything else out of place.
    For 1 - 3 - 2 - 4 - 5 that keeps 1, 2, 4, 5 and highlights the 3.
    For 1 - 5 - 2 - 3 - 4 it keeps 1, 2, 3, 4 and highlights only the 5,
    rather than blaming the 2, 3 and 4 for coming after it.

    When two answers are equally good (2 - 1 - 3: was it the 2 or the 1?), we
    highlight the number that came too early (the 2).
    (Programmers know this as the "longest increasing subsequence".)
    """
    # best_run_ending_at[i] = the longest in-order run that ends with order[i],
    # stored as a list of positions in `order`.
    best_run_ending_at: list[list[int]] = []
    for i, number in enumerate(order):
        best = [i]
        for j in range(i):
            # ">=" so that among equally long runs we keep the later one; that way a
            # number that came too early (the 3 in 1 - 3 - 2) is the one highlighted.
            if order[j] < number and len(best_run_ending_at[j]) + 1 >= len(best):
                best = best_run_ending_at[j] + [i]
        best_run_ending_at.append(best)

    keep = max(best_run_ending_at, key=len, default=[])
    return {number for i, number in enumerate(order) if i not in keep}


def join_with_and(items: list[str]) -> str:
    """Join words the way you'd say them: "2", "2 and 5", "2, 5 and 7"."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


@dataclass(frozen=True)
class OutputData:
    # this is your test result - what you got right, what you got wrong
    course_name: str
    success_status: SuccessStatus
    missed_checkpoints: list[int]

