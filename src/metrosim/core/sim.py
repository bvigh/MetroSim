"""The simulation: one metro run from the first station to the last.

:class:`Simulation` owns all the parts (train, doors, passengers, signals,
score ...) and moves them forward in small time steps.  It knows nothing
about the screen, the keyboard or sound: the player's wishes arrive through
:attr:`Simulation.controls` and :meth:`Simulation.press`, and everything that
happens is announced through :attr:`Simulation.events`.
"""

from __future__ import annotations

import random

from .doors import Doors
from .driver import Driver
from .events import EventBus
from .line import Line, Station
from .passengers import PassengerManager
from .rules import Rules
from .schedule import Timetable, build_timetable
from .scoring import ScoreBoard
from .stage import Stage
from .train import Train
from .units import clamp, format_clock

#: The cab door is this far behind the front of the train, metres.
CAB_DOOR_OFFSET = 1.3
#: "station_approaching" is announced this far before the stop marker, metres.
APPROACH_DISTANCE = 250.0
#: How close the driver must be to the cab door to climb back in, metres.
CAB_REACH = 2.5
#: How close the driver must be to something to use the action button on it.
ACTION_REACH = 2.5

#: All the buttons of the driver's desk.  ``game.ask_button`` accepts these names.
BUTTONS = (
    "doors_open",
    "doors_close",
    "emergency_brake",
    "horn",
    "cab",
    "action",
    "call_control",
    "call_police",
    "call_fire",
    "call_ambulance",
    "announce",
    "choice_1",
    "choice_2",
    "choice_3",
    "choice_4",
)


class Controls:
    """What the player (or the autopilot) is doing with the controls right now."""

    def __init__(self) -> None:
        #: ``+1`` full traction ... ``0`` coasting ... ``-1`` full service brake.
        self.lever = 0.0
        #: Walking direction while outside the cab: ``-1`` back, ``+1`` forward.
        self.walk = 0.0
        #: Is the action button held down?
        self.action = False


class Simulation:
    """One run along a line.

    ``seed`` makes the random parts (how many passengers, which events)
    repeatable - handy for tests.
    """

    def __init__(self, line: Line, seed: int | None = None, demand: float = 1.0) -> None:
        self.line = line
        self.rng = random.Random(seed)
        self.time = 0.0
        self.events = EventBus()
        self.events.clock = lambda: self.time

        self.train = Train(line.train, position=line.origin.position)
        self.doors = Doors()
        self.driver = Driver()
        self.driver.x = self.cab_door_x
        self.stage = Stage()
        self.controls = Controls()
        self.score = ScoreBoard(self.events, lambda: self.time)
        self.timetable: Timetable = build_timetable(line)
        self.passengers = PassengerManager(
            self.train, self.rng, demand * float(line.meta.get("demand", 1.0))
        )
        self.rules = Rules(self)

        #: Index of the next station that has not been served or passed yet.
        self.station_index = 0
        #: The station the train is standing at right now (or ``None``).
        self.at_station: Station | None = line.origin
        #: Indexes of the stations where the doors have been opened.
        self.served: set[int] = set()
        #: Number of upcoming stations the train should run through without stopping.
        self.express_stations = 0
        #: Reasons why the train must not move (set by extensions).
        self.holds: set[str] = set()
        self.finished = False
        self.finish_reason = ""
        #: ``True`` once :meth:`start` has been called.
        self.started = False
        #: When the train stopped at / left each station (seconds).
        self.arrival_times: dict[int, float] = {0: 0.0}
        self.departure_times: dict[int, float] = {}

        self._arrived: set[int] = {0}
        self._approach_announced = 0
        self._was_stopped = True
        self._departure_pending: Station | None = None
        self._refused_traction = False
        self._terminus_timer = 0.0
        self.passengers.prepare(line.origin)
        if len(line.stations) > 1:
            self.passengers.prepare(line.stations[1], is_last=len(line.stations) == 2)

    # ------------------------------------------------------------------ views
    @property
    def next_stop(self) -> Station | None:
        """The next station that still has to be served (``None`` at the end)."""
        if self.station_index < len(self.line.stations):
            return self.line.stations[self.station_index]
        return None

    @property
    def distance_to_stop(self) -> float | None:
        """Metres from the front of the train to the next stop marker."""
        target = self.next_stop
        if target is None:
            return None
        return target.position - self.train.position

    @property
    def cab_door_x(self) -> float:
        """Where the door of the driver's cab is right now."""
        return self.train.position - CAB_DOOR_OFFSET

    @property
    def clock(self) -> float:
        """Time of day in seconds since midnight."""
        hours, _, minutes = self.line.start_time.partition(":")
        return int(hours) * 3600 + int(minutes or 0) * 60 + self.time

    @property
    def clock_text(self) -> str:
        """Time of day as ``HH:MM:SS``."""
        return format_clock(self.clock)

    @property
    def speed_limit_kmh(self) -> float:
        """The speed limit where the front of the train is."""
        return self.line.speed_limit_kmh_at(self.train.position)

    @property
    def paused(self) -> bool:
        """``True`` while a dialog that pauses the game is open."""
        dialog = self.stage.dialog
        return dialog is not None and dialog.pause

    @property
    def is_last_stop(self) -> bool:
        """Is the train standing at the terminus?"""
        return self.at_station is not None and self.at_station is self.line.terminus

    @property
    def ready_to_depart(self) -> bool:
        """Doors open long enough, everybody on board and it is (almost) time?"""
        station = self.at_station
        if station is None or station is self.line.terminus:
            return False
        closing_time = self.doors.warning_time + self.doors.close_time + 1.0
        return (
            self.doors.open_duration >= station.min_dwell
            and self.passengers.boarding_done
            and self.time >= self.timetable.departure(station.index) - closing_time
        )

    def schedule_delta(self) -> tuple[str, float]:
        """How the train is doing against the timetable.

        Returns ``("departure", seconds)`` while standing at a station (negative
        means there is still time) or ``("arrival", seconds)`` on the way.
        """
        station = self.at_station
        standing = station is not None and (station.index in self.served or self.train.is_stopped)
        if station is not None and standing and station is not self.line.terminus:
            return "departure", self.time - self.timetable.departure(station.index)
        target = self.next_stop
        if target is None:
            return "arrival", 0.0
        return "arrival", self.time - self.timetable.arrival(target.index)

    def door_permission(self) -> tuple[bool, str]:
        """May the doors be opened right now?  Returns ``(allowed, reason)``."""
        if not self.driver.in_cab:
            return False, "driver_outside"
        if not self.train.is_stopped:
            return False, "moving"
        if self.at_station is None:
            return False, "no_platform"
        return True, ""

    def walk_range(self) -> tuple[float, float]:
        """How far the driver may walk: ``(lowest x, highest x)``."""
        station = self.line.station_at(self.driver.x)
        if station is not None:
            return station.platform_start + 0.6, station.platform_end - 0.4
        low = max(0.0, self.train.rear_position - 25.0)
        high = min(self.line.length, self.train.position + 80.0)
        return low, high

    # ---------------------------------------------------------------- control
    def start(self) -> None:
        """Announce the start of the run.  Call once, after subscribing to events."""
        if not self.started:
            self.started = True
            self.events.emit("game_started", line=self.line)

    def press(self, button: str) -> None:
        """The player pressed a button of the driver's desk (or an action key)."""
        if self.finished:
            return
        dialog = self.stage.dialog
        if button.startswith("choice_") and dialog is not None:
            index = int(button.rsplit("_", 1)[1]) - 1
            if dialog.choose(index):
                self.events.emit(
                    "dialog_answered", dialog=dialog, choice=index, text=dialog.answer_text
                )
        elif dialog is not None and dialog.press(button):
            self.events.emit("dialog_answered", dialog=dialog, choice=0, text=button)

        if button == "doors_open":
            self._open_doors()
        elif button == "doors_close":
            self._close_doors()
        elif button == "emergency_brake":
            if self.train.is_moving and not self.train.emergency:
                self.events.emit("emergency_brake", by="driver", speed_kmh=self.train.speed_kmh)
            self.train.apply_emergency_brake()
        elif button == "cab":
            self._toggle_cab()
        elif button == "action":
            self._action()
        elif button == "horn" and self.driver.in_cab:
            self.events.emit("horn", speed_kmh=self.train.speed_kmh)
        self.events.emit("button_pressed", button=button, in_cab=self.driver.in_cab)

    def finish(self, reason: str = "terminus") -> None:
        """End the run."""
        if self.finished:
            return
        self.finished = True
        self.finish_reason = reason
        self.train.set_lever(-1.0)
        self.events.emit("run_finished", reason=reason, score=self.score.total)

    # ----------------------------------------------------------------- update
    def update(self, dt: float) -> None:
        """Move the whole world forward by ``dt`` seconds."""
        if self.paused:
            return
        if self.finished:
            # Let the train roll to a halt and the effects play out.
            self.train.set_lever(-1.0)
            self.train.update(dt)
            self.stage.update(dt, self.train.position)
            return
        self.time += dt

        self._update_driver(dt)
        self._update_interlocks()
        previous_position = self.train.position
        self.train.update(dt)
        self._check_signals(previous_position)
        self._check_obstacles(previous_position)
        self._update_stations(dt)

        for name in self.doors.update(dt):
            self._door_event(name)
        for note in self.passengers.update(dt, self.doors):
            if note == "blocked" and self.doors.block():
                self.passengers.resume_exchange()
                self.events.emit("doors_blocked", station=self.at_station)
            elif note == "boarding_finished":
                self.events.emit(
                    "boarding_finished",
                    station=self.passengers.station,
                    boarded=self.passengers.boarded,
                    alighted=self.passengers.alighted,
                )

        dialog = self.stage.dialog
        self.stage.update(dt, self.train.position)
        if dialog is not None and dialog.timed_out and dialog is not self.stage.dialog:
            self.events.emit("dialog_timed_out", dialog=dialog)
        self.rules.update(dt)

    # ------------------------------------------------------------ the driver
    def _update_driver(self, dt: float) -> None:
        driver = self.driver
        driver.update(dt)
        driver.using = self.controls.action and driver.is_outside
        if driver.in_cab:
            driver.x = self.cab_door_x
            driver.moving = False
            return
        walk = clamp(self.controls.walk, -1.0, 1.0)
        driver.moving = abs(walk) > 0.05
        if driver.moving:
            driver.facing = 1 if walk > 0 else -1
            low, high = self.walk_range()
            driver.x = clamp(driver.x + walk * driver.walk_speed * dt, low, high)

    def _toggle_cab(self) -> None:
        driver = self.driver
        if driver.in_cab:
            if self.train.is_moving:
                self.events.emit("cab_refused", reason="moving")
                return
            driver.in_cab = False
            driver.x = self.cab_door_x
            driver.facing = -1
            self.events.emit("driver_left_cab", x=driver.x, station=self.at_station)
        elif abs(driver.x - self.cab_door_x) <= CAB_REACH:
            driver.in_cab = True
            driver.x = self.cab_door_x
            self.events.emit("driver_entered_cab")
        else:
            self.events.emit("cab_refused", reason="too_far")

    def _action(self) -> None:
        driver = self.driver
        target = None
        if driver.is_outside:
            target = self.stage.nearest_actor(driver.x, ACTION_REACH)
        self.events.emit("driver_action", target=target, item=driver.item, in_cab=driver.in_cab)

    # ------------------------------------------------------------- the train
    def _update_interlocks(self) -> None:
        train = self.train
        if not self.doors.is_closed:
            lock = "doors"
        elif not self.driver.in_cab:
            lock = "driver"
        elif self.holds:
            lock = sorted(self.holds)[0]
        else:
            lock = ""
        train.traction_lock = lock

        if self.driver.in_cab:
            train.set_lever(self.controls.lever)
        else:
            train.set_lever(-1.0)  # the parking brake holds the train

        wants_to_go = train.lever > 0.1 and bool(lock) and train.is_stopped
        if wants_to_go and not self._refused_traction:
            self.events.emit("traction_refused", reason=lock)
        self._refused_traction = wants_to_go

    def _check_signals(self, previous_position: float) -> None:
        for signal in self.line.signals_between(previous_position, self.train.position):
            self.events.emit("signal_passed", signal=signal, aspect=signal.aspect)
            if signal.is_red:
                self.train.apply_emergency_brake()
                self.events.emit(
                    "signal_passed_at_danger", signal=signal, speed_kmh=self.train.speed_kmh
                )

    def _check_obstacles(self, previous_position: float) -> None:
        train = self.train
        for actor in self.stage.actors:
            if not (actor.solid and actor.alive and actor.lane == "track"):
                continue
            if previous_position <= actor.x <= train.position:
                self._crash(actor.x, actor.label or actor.kind, actor)
                return
        if train.position >= self.line.length - 1.0:
            self._crash(self.line.length - 1.0, "the buffer stop", None)
            self.finish("crash")

    def _crash(self, position: float, what: str, actor: object) -> None:
        train = self.train
        speed = train.speed_kmh
        train.position = position - 0.05
        train.speed = 0.0
        train.acceleration = 0.0
        train.apply_emergency_brake()
        self.events.emit("collision", what=what, actor=actor, speed_kmh=speed)

    # -------------------------------------------------------------- stations
    def _update_stations(self, dt: float) -> None:
        train = self.train
        front = train.position
        stopped = train.is_stopped

        if stopped and not self._was_stopped:
            self.events.emit("train_stopped", position=front, station=self.line.station_at(front))
        elif not stopped and self._was_stopped:
            self._started_moving()
        self._was_stopped = stopped

        self.at_station = self._station_here() if stopped else None
        station = self.at_station
        if station is not None and station.index not in self._arrived:
            self._arrived.add(station.index)
            self.arrival_times[station.index] = self.time
            self.events.emit(
                "station_arrived",
                station=station,
                stop_error=front - station.position,
                delay=self.time - self.timetable.arrival(station.index),
            )

        target = self.next_stop
        if target is not None:
            distance = target.position - front
            if self._approach_announced < target.index and 0.0 < distance <= APPROACH_DISTANCE:
                self._approach_announced = target.index
                self.events.emit("station_approaching", station=target, distance=distance)
            _low, high = target.stop_window(train.length)
            if front > high + 0.3:
                self._passed_station(target)

        if self.is_last_stop and self.line.terminus.index in self.served:
            self._terminus_timer += dt
            if self._terminus_timer > 3.0 and self.passengers.boarding_done:
                self.finish("terminus")

    def _station_here(self) -> Station | None:
        """The station whose platform the whole train is standing at."""
        front = self.train.position
        for station in self.line.stations:
            low, high = station.stop_window(self.train.length)
            if low - 0.02 <= front <= high + 0.02:
                return station
        return None

    def _started_moving(self) -> None:
        station = self._departure_pending
        if station is None:
            return
        self._departure_pending = None
        self.departure_times[station.index] = self.time
        self.events.emit(
            "train_departed",
            station=station,
            delay=self.time - self.timetable.departure(station.index),
            open_duration=self.doors.open_duration,
            left_behind=self.passengers.left_waiting,
            passengers=self.train.passengers,
        )
        self.doors.reset_stop()
        self.passengers.forget_stations_before(station.index)

    def _passed_station(self, station: Station) -> None:
        """The front of the train went past the platform without serving it."""
        self.station_index = station.index + 1
        if self.express_stations > 0 and station is not self.line.terminus:
            self.express_stations -= 1
            self.events.emit("station_passed", station=station, speed_kmh=self.train.speed_kmh)
        else:
            self.events.emit("station_missed", station=station, speed_kmh=self.train.speed_kmh)
        self._prepare_next_platform()
        if station is self.line.terminus:
            self.finish("overrun")

    def _prepare_next_platform(self) -> None:
        target = self.next_stop
        if target is not None:
            self.passengers.prepare(target, is_last=target is self.line.terminus)

    # ----------------------------------------------------------------- doors
    def _open_doors(self) -> None:
        allowed, reason = self.door_permission()
        if not allowed:
            self.events.emit("doors_refused", reason=reason)
            return
        if self.doors.open():
            self.events.emit("doors_opening", station=self.at_station)

    def _close_doors(self) -> None:
        if not self.driver.in_cab:
            self.events.emit("doors_refused", reason="driver_outside")
            return
        if self.doors.close():
            self.passengers.begin_closing()
            self.events.emit(
                "doors_closing",
                station=self.at_station,
                open_duration=self.doors.open_duration,
                waiting=self.passengers.waiting,
            )

    def _door_event(self, name: str) -> None:
        station = self.at_station
        if name == "doors_opened":
            if station is None:  # cannot normally happen: the train cannot move
                return
            first_time = station.index not in self.served
            if first_time:
                self.served.add(station.index)
                self.station_index = max(self.station_index, station.index + 1)
                self._departure_pending = None if station is self.line.terminus else station
                self.passengers.begin_exchange(station, is_last=station is self.line.terminus)
                self._prepare_next_platform()
            else:
                self.passengers.resume_exchange()
            self.events.emit(
                "doors_opened",
                station=station,
                stop_error=self.train.position - station.position,
                first_time=first_time,
            )
        elif name == "doors_closing":
            self.passengers.doors_shutting()
        elif name == "doors_closed":
            self.passengers.doors_closed()
            self.events.emit("doors_closed", station=station)

    def __repr__(self) -> str:
        return f"<Simulation {self.line.name} t={self.time:.1f}s {self.train!r}>"
