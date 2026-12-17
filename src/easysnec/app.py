from __future__ import annotations

import asyncio
import logging
import pprint
import random
import sys
import time
from itertools import zip_longest
from pathlib import Path
from typing import Protocol, Self, override

import click
import playsound3
import serial.tools.list_ports
import slint
import slint.models
from serial.tools.list_ports_common import ListPortInfo
from sportident import (
    SIReaderCardChanged,
    SIReaderException,
    SIReaderReadout,
    SIReaderTimeout,
)

from easysnec.courses import Course, CourseManager
from easysnec.grading import Grade, InputData, ScoreType, SuccessStatus

logger = logging.getLogger(__name__)


# Load the slint entry-points and datatypes
# [TODO]: this feels gross. consider using slint to compile to filesystem, and import from files
try:
    loader = slint.loader.easysnec.ui

    AppWindow = loader.app_window.AppWindow
    MockWindow = loader.mock_window.MockSIController
    SlintGrade = loader.app_window.Grade
    SlintMistake = loader.app_window.Mistake
    SlintMistakeType = loader.app_window.MistakeType
    SlintCourseSet = loader.app_window.CourseSet

except slint.CompileError as e:
    print(e.message)
    for d in e.diagnostics:
        print(d)
    print("could not compile!")
    sys.exit(1)


# define the connection to the main window
class AppWindowPy(AppWindow):
    # CONSTRUCTOR
    @classmethod
    def default(cls) -> Self:
        app = cls()

        app._serial_interface = ConcreteSerialInterface()

        app.request_update_ports()
        app.request_update_time()
        app.update_course_sets()

        return app

    @classmethod
    def from_serial_interface(cls, serial_interface: SerialInterface) -> Self:
        app = cls.default()

        app._serial_interface = serial_interface
        # this repeats default but whatever
        app.request_update_ports()
        app.request_update_time()
        app.update_course_sets()
        app.score_mode_options = slint.ListModel(["Animal-O"])  # TODO: un-hardcode

        return app

    # PYTHON-ONLY STATE
    # everything that doesnt have an underscore should be a slint property
    _si_reader: SIReaderReadout | MockSIReader | None = None
    _serial_interface: SerialInterface
    _input: InputData | None = None
    _previous_all_ports: list[ListPortInfo] = []  # noqa: RUF012
    _course_manager: CourseManager = CourseManager()

    # CALLBACKS
    @slint.callback
    def request_decorative_button(self) -> None:
        print("you found the decorative button")

    @slint.callback
    def request_update_time(self) -> None:
        self.time = str(time.strftime("%H:%M:%S", time.localtime()))

    @slint.callback
    def request_update_ports(self) -> None:
        new_ports = self._serial_interface.get_port_list()

        if set(new_ports) == set(self._previous_all_ports):
            return

        self._previous_all_ports = new_ports

        # TODO: str(port) -> port.name
        si_ports = list(filter(lambda port: self._check_port_is_si(str(port)), new_ports))

        old_ports = slint.models.ModelIterator(self.available_ports)

        # TODO: writing to properties always triggers updates in the system, even if nothing has changed. use getters/setters to do some equivalence checking?

        # if iter_not_the_same
        # NOTE: is it cleaner to do this with set equality?
        if any(pair[0] != pair[1] for pair in zip_longest(new_ports, old_ports)):
            # actually do an update
            self.available_ports = slint.ListModel(si_ports)


    def update_course_sets(self) -> None:
        self.course_sets = slint.ListModel([
            {
                "name": course_set.name,
                "enabled": course_set.enabled,
                "courses": slint.ListModel(
                    {
                        "name": x.course_name,
                        "checkpoints": slint.ListModel(x.stations)
                    } for x in course_set.courses)
            }
            for course_set in self._course_manager.course_sets.values()
        ])
    @slint.callback
    def request_update_course_sets(self, course_sets):
        # Rows can be either slint structs or dicts depending on whether slint has written to them.
        def field(obj, name):
            return obj[name] if isinstance(obj, dict) else getattr(obj, name)

        print({
            field(course_set, "name"): field(course_set, "enabled")
            for course_set in course_sets
        })

        for slint_set in course_sets:
            course_set = self._course_manager.course_sets.get(field(slint_set, "name"))
            if course_set is None:
                continue

            old_courses = course_set.courses
            course_set.enabled = field(slint_set, "enabled")
            course_set.courses = [
                Course(
                    field(course, "name"),
                    # is_score_o isn't represented in slint, so carry it over by position
                    old_courses[i].is_score_o if i < len(old_courses) else False,
                    [int(station) for station in field(course, "checkpoints")],
                )
                for i, course in enumerate(field(slint_set, "courses"))
            ]

        # If a scan has apready been performed, lets re-grade it
        if self._input:
            courses = list(self._input.get_courses_sorted(  self._course_manager.get_enabled_courses()  ))
            self.courses = slint.ListModel(x.course_name for x in courses)

            best_guess_course = courses[0]

            self._report_output(self._input, best_guess_course)


    @slint.callback
    def display_course(self, course) -> int:
        out = course.name + " "
        for checkpoint in course.checkpoints:
            out += str(int(checkpoint)) + " "
        return out

    def _check_port_is_si(self, port:str) -> bool:
        print(f"checking port {port}...")
        try:
            reader = self._serial_interface.bind_si_reader(port)
            reader.disconnect()

            print("success!")
            return True
        except (SIReaderException, SIReaderTimeout):
            return False

    @slint.callback
    def request_connect_si(self, port: str) -> None:
        print(f"trying to connect to port {port}...")
        try:
            if self._si_reader is not None:
                self._si_reader.disconnect()
                self._si_reader = None

            self._si_reader = self._serial_interface.bind_si_reader(port)
            self.si_connected = True
            print("success!")
        except (SIReaderException, SIReaderTimeout):
            self.si_connected = False

    @slint.callback
    def request_check_si(self) -> None:
        logger.debug("checking the si reader...")

        if self._si_reader is None:
            return


        try:
            if not self._si_reader.poll_sicard():
                return
        except OSError:
            # print("THIS DOESNT WORK!")
            self.si_connected = False

        try:
            self._input = InputData.from_si_result(self._si_reader.read_sicard())

            # beep
            self._si_reader.ack_sicard()

            courses = list(self._input.get_courses_sorted(  self._course_manager.get_enabled_courses()  ))
            self.courses = slint.ListModel(x.course_name for x in courses)

            best_guess_course = courses[0]

            self._report_output(self._input, best_guess_course)
            self._make_sound(self._input.score_against(best_guess_course))

        except (SIReaderCardChanged, SIReaderException) as e:
            # this exception (card removed too early) can be ignored
            logger.warning(f"exception: {e}")

    def _report_output(self, input: InputData, course: Course):
        runner_grade = input.score_against(
            course,
            ScoreType.ANIMAL_O,  # TODO: un-hardcode
        )

        logger.info("Correctness: " + pprint.pformat(runner_grade.status))

        # Put stuff in the UI
        slint_grade = runner_grade.to_slint(SlintGrade, SlintMistake, SlintMistakeType)
        self.grade = slint_grade

    def _make_sound(self, grade: Grade):
        sound_path = Path(__file__).parent / "ui" / "resources" / "sounds"
        if grade.status == SuccessStatus.SUCCESS:
            sound_path = sound_path / "good"
        elif grade.status == SuccessStatus.INCOMPLETE:
            sound_path = sound_path / "med"
        elif grade.status == SuccessStatus.MISSES:
            sound_path = sound_path / "bad"

        all_sounds = list(sound_path.glob("*.mp3"))
        playsound3.playsound(random.choice(all_sounds), block=False)

    @slint.callback
    def request_regrade(self, course: str):
        course_obj = next(iter(filter(lambda x: x.course_name == course,  self._course_manager.get_enabled_courses())))

        if self._input:
            self._report_output(self._input, course_obj)


    # UTILITY FUNCTIONS
    @slint.callback(global_name="Utils")
    def find(self, array: slint.ListModel, value: str) -> int:
        return array.list.index(value) if value in array.list else -1

    @slint.callback(global_name="Utils")
    def course_to_string(self, checkpoints: slint.ListModel) -> str:
        return ",".join([str(checkpoint) for checkpoint in slint.models.ModelIterator(checkpoints)])

    @slint.callback(global_name="Utils")
    def string_to_course(self, checkpoints: str) -> slint.ListModel:
        return slint.ListModel([int(checkpoint.strip()) for checkpoint in checkpoints.split(",")])

    @slint.callback(global_name="Utils")
    def try_update_course(self, checkpoints: slint.ListModel, update: str) -> slint.ListModel:
        try:
           return slint.ListModel([int(checkpoint.strip()) for checkpoint in update.split(",")])
        except ValueError:
            return checkpoints

# define a serial interface, that can be implemented by bare python or by the datastructure attached to the mock controller window
class SerialInterface(Protocol):
    def get_port_list(self) -> list[ListPortInfo]: ...
    def bind_si_reader(self, port: str) -> SIReaderReadout | MockSIReader: ...


# normal person serial interactions
class ConcreteSerialInterface(SerialInterface):
    @override
    def get_port_list(self) -> list[ListPortInfo]:
        # SI readers are USB devices. Skip ports with no USB vendor id (e.g.
        # macOS's built-in debug-console and Bluetooth ports): probing one
        # blocks for ~10s waiting on a reply that never comes.
        return [
            ListPortInfo(port.device)
            for port in serial.tools.list_ports.comports()
            if port.vid is not None
        ]

    @override
    def bind_si_reader(self, port: str) -> SIReaderReadout:
        return SIReaderReadout(port)


class MockSIReader:
    insert_flag = False

    def poll_sicard(self) -> bool:
        # true on state changes, else false

        if self.insert_flag:
            self.insert_flag = False
            return True
        return False

    def read_sicard(self) -> dict:
        return {
            "card_number": 0,
            "start": 0,
            "finish": 0,
            "check": 0,
            "clear": 0,
            "punches": [(33, "1pm")],  # TODO: pull these from the mock window
        }

    def disconnect(self):
        pass  # noop

    def ack_sicard(self):
        print("beep!")
        # noop


# crazy person serial interactions
class MockWindowPy(MockWindow, SerialInterface):
    # serial interface protocol support
    mock_si_reader = MockSIReader()

    @override
    def get_port_list(self) -> list[ListPortInfo]:
        ports = [ListPortInfo(port.device) for port in serial.tools.list_ports.comports()]

        if self.si_reader_connection_status:
            ports.append(self.si_reader_port) # TODO: this is not a ListPortInfo!!

        return ports

    @override
    def bind_si_reader(self, port: str) -> MockSIReader:
        if port != self.si_reader_port:
            raise SIReaderException()

        return self.mock_si_reader

    @slint.callback
    def si_card_inserted(self):
        print("inserted!")
        self.mock_si_reader.insert_flag = True


@click.command
@click.option("--mock", is_flag=True)
def main(mock: bool):
    logging.basicConfig(level=logging.INFO)

    if mock:
        serial_interface = MockWindowPy()
        serial_interface.show()
    else:
        serial_interface = ConcreteSerialInterface()

    app = AppWindowPy.from_serial_interface(serial_interface)
    app.show()

    # NOTE: you can also define a timer separate from / not owned by the app object
    # def mess_up_ports():
    #     print('messing up the ports')
    #     app.available_ports = slint.ListModel(['1', '/dev/ttyS3'])
    # debug_timer = slint.Timer()
    # debug_timer.single_shot(timedelta(seconds=1), mess_up_ports)

    # NOTE: make a coroutine for polling the SI reader here
    async def main_receiver() -> None:
        result = await asyncio.sleep(0.5, result="hello")
        print(f"{result} from coroutine")

    slint.run_event_loop(main_receiver())
