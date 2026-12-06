"""Passengers waiting, boarding, riding and getting off.

Every passenger on a platform is a tiny "agent" with a position and a state.
Passengers on board are only counted (``train.passengers``).

What makes them interesting for the driver:

* getting on and off takes time - closing the doors early leaves people behind;
* if the doors close while somebody is squeezing in, they get stuck and the
  doors have to reopen.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .doors import Doors, DoorState
from .line import Station
from .stage import Bubble
from .train import Train
from .units import approach

#: Seconds between two passengers stepping through the same door.
DOOR_INTERVAL = 0.75
#: Seconds a passenger spends in the doorway.
STEP_TIME = 0.45
#: Passengers further than this from their door give up when the buzzer sounds.
RUSH_DISTANCE = 6.0
#: Chance that somebody tries to squeeze in while the doors are closing.
SQUEEZE_CHANCE = 0.65
#: Average number of waiting passengers per car at an average station.
PEOPLE_PER_CAR = 4.5
#: Average number of latecomers per second while the doors are open.
LATECOMER_RATE = 0.07


@dataclass
class Passenger:
    """One person on a platform.

    ``state`` is one of ``"waiting"``, ``"to_door"``, ``"boarding"``,
    ``"alighting"``, ``"leaving"`` or ``"gone"``.
    """

    x: float
    depth: float
    look: int
    station: int
    state: str = "waiting"
    wants_to_board: bool = True
    #: Arrived on the platform after the doors had opened.
    late: bool = False
    door: int = -1
    target_x: float = 0.0
    speed: float = 1.3
    timer: float = 0.0
    rushing: bool = False
    facing: int = 1
    moving: bool = False
    mood: str = "neutral"
    bubble: Bubble | None = field(default=None, repr=False)

    def say(self, text: str, duration: float | None = None, style: str = "speech") -> Bubble:
        """Show a speech bubble above this passenger."""
        self.bubble = Bubble(text, duration, style)
        return self.bubble


class PassengerManager:
    """Looks after all passengers.

    Useful attributes for extensions:

    ``people``
        The passengers currently standing or walking on platforms.
    ``onboard``
        How many passengers ride on the train.
    ``waiting``
        How many people on the current platform still want to get on.
    """

    def __init__(self, train: Train, rng: random.Random, demand: float = 1.0) -> None:
        self.train = train
        self.rng = rng
        #: Multiplier for the number of passengers (1.0 = normal day).
        self.demand = demand
        self.people: list[Passenger] = []
        #: The station where passengers are being exchanged (doors were opened).
        self.station: Station | None = None
        self.exchange_active = False
        self.boarded = 0
        self.alighted = 0
        self.left_behind = 0
        self.total_carried = 0
        self._alight_queue: dict[int, int] = {}
        self._door_timer: dict[int, float] = {}
        self._finished_announced = False
        self._blocker: Passenger | None = None
        self._last_stop = False

    # ------------------------------------------------------------------ views
    @property
    def onboard(self) -> int:
        return self.train.passengers

    @property
    def waiting(self) -> int:
        """People at the current station who still want to board."""
        if self.station is None:
            return 0
        return sum(
            1
            for person in self.people
            if person.station == self.station.index
            and person.wants_to_board
            and person.state in ("waiting", "to_door", "boarding")
        )

    @property
    def left_waiting(self) -> int:
        """Like :attr:`waiting`, but without the latecomers (they were not on time)."""
        if self.station is None:
            return 0
        return sum(
            1
            for person in self.people
            if person.station == self.station.index
            and person.wants_to_board
            and not person.late
            and person.state in ("waiting", "to_door", "boarding")
        )

    @property
    def boarding_done(self) -> bool:
        """``True`` when nobody is getting on or off any more."""
        if not self.exchange_active:
            return True
        if any(self._alight_queue.values()):
            return False
        return not any(
            person.state in ("to_door", "boarding", "alighting")
            for person in self.people
            if self.station is not None and person.station == self.station.index
        )

    def at_station(self, station: Station) -> list[Passenger]:
        """All passengers on the platform of ``station``."""
        return [person for person in self.people if person.station == station.index]

    def random_person(self, near: float | None = None, radius: float = 25.0) -> Passenger | None:
        """Pick a random passenger, preferably within ``radius`` metres of ``near``."""
        candidates = [person for person in self.people if person.state != "gone"]
        if near is not None:
            close = [person for person in candidates if abs(person.x - near) <= radius]
            candidates = close or []
        return self.rng.choice(candidates) if candidates else None

    # --------------------------------------------------------------- spawning
    def prepare(self, station: Station, is_last: bool = False) -> None:
        """Put waiting passengers on the platform of ``station``."""
        if any(person.station == station.index for person in self.people):
            return
        spec = self.train.spec
        mean = PEOPLE_PER_CAR * spec.cars * station.popularity * self.demand
        count = max(0, round(self.rng.gauss(mean, mean * 0.3)))
        count = min(count, 70)
        if is_last:
            count = max(2, count // 4)  # a few people waiting for the train back
        stop = station.position
        for _ in range(count):
            self.people.append(
                Passenger(
                    x=self.rng.uniform(
                        max(station.platform_start + 1.0, stop - spec.length + 0.5), stop - 0.5
                    ),
                    depth=self.rng.uniform(0.12, 0.8),
                    look=self.rng.randrange(1_000_000),
                    station=station.index,
                    wants_to_board=not is_last,
                    facing=self.rng.choice((-1, 1)),
                    speed=self.rng.uniform(1.1, 1.6),
                )
            )

    def add_person(self, station: Station, x: float, **settings: object) -> Passenger:
        """Add one passenger by hand (used by extensions and tests)."""
        person = Passenger(
            x=x,
            depth=float(settings.pop("depth", 0.5)),  # type: ignore[arg-type]
            look=int(settings.pop("look", self.rng.randrange(1_000_000))),  # type: ignore[call-overload]
            station=station.index,
            **settings,  # type: ignore[arg-type]
        )
        self.people.append(person)
        if self.exchange_active and self.station is station and person.wants_to_board:
            self._send_to_door(person)
        return person

    # ------------------------------------------------------------- door hooks
    def begin_exchange(self, station: Station, is_last: bool = False) -> None:
        """The doors have opened at ``station``: people get off, then on."""
        self.station = station
        self.exchange_active = True
        self._last_stop = is_last
        self.boarded = self.alighted = self.left_behind = 0
        self._finished_announced = False
        self._blocker = None
        doors = range(len(self.train.spec.door_offsets()))
        self._alight_queue = dict.fromkeys(doors, 0)
        self._door_timer = {door: self.rng.uniform(0.0, 0.5) for door in doors}

        if is_last:
            leaving = self.train.passengers
        else:
            share = self.rng.uniform(0.12, 0.34) * min(1.6, station.popularity)
            leaving = round(self.train.passengers * min(0.9, share))
        for _ in range(leaving):
            self._alight_queue[self.rng.choice(doors)] += 1

        for person in self.at_station(station):
            if person.wants_to_board and person.state == "waiting":
                self._send_to_door(person)

    def resume_exchange(self) -> None:
        """The doors opened again at the same station."""
        if self.station is None:
            return
        self.exchange_active = True
        self._finished_announced = False
        for person in self.at_station(self.station):
            if person.wants_to_board and person.state == "waiting":
                self._send_to_door(person)

    def begin_closing(self) -> None:
        """The buzzer sounds: close people hurry, far away people give up."""
        if self.station is None:
            return
        for person in self.at_station(self.station):
            if person.state != "to_door":
                continue
            if abs(person.x - person.target_x) > RUSH_DISTANCE:
                self._give_up(person)
            else:
                person.rushing = True

    def doors_shutting(self) -> None:
        """The door leaves start to move: maybe somebody squeezes in."""
        if self.station is None:
            return
        hopefuls = [
            person
            for person in self.at_station(self.station)
            if person.state == "to_door" and abs(person.x - person.target_x) < 2.5
        ]
        if hopefuls and self.rng.random() < SQUEEZE_CHANCE:
            self._blocker = self.rng.choice(hopefuls)
            self._blocker.state = "boarding"
            self._blocker.timer = 1.4  # slow enough to get caught
            self._blocker.depth = 1.0
        for person in self.at_station(self.station):
            if person.state == "to_door":
                self._give_up(person)

    def doors_closed(self) -> None:
        self.exchange_active = False
        self._blocker = None

    def _send_to_door(self, person: Passenger) -> None:
        positions = self.train.door_positions()
        door = min(range(len(positions)), key=lambda index: abs(positions[index] - person.x))
        person.door = door
        person.target_x = positions[door] + self.rng.uniform(-0.5, 0.5)
        person.state = "to_door"
        person.rushing = False

    def _give_up(self, person: Passenger) -> None:
        person.state = "waiting"
        person.moving = False
        person.rushing = False
        person.mood = "angry"
        self.left_behind += 1

    # ----------------------------------------------------------------- update
    def update(self, dt: float, doors: Doors) -> list[str]:
        """Advance all passengers.  Returns ``"blocked"`` / ``"boarding_finished"`` notes."""
        notes: list[str] = []
        station = self.station
        if self.exchange_active and station is not None:
            if doors.can_board:
                self._work_doors(dt, station)
            if doors.state is DoorState.OPEN and not self._last_stop:
                self._maybe_latecomer(dt, station)
            if (
                self._blocker is not None
                and self._blocker.state == "boarding"
                and doors.state is DoorState.CLOSING
                and doors.progress <= 0.6
            ):
                notes.append("blocked")
                self._blocker = None

        for person in self.people:
            self._update_person(person, dt)
        self.people = [person for person in self.people if person.state != "gone"]

        if self.exchange_active and not self._finished_announced and self.boarding_done:
            self._finished_announced = True
            notes.append("boarding_finished")
        return notes

    def _work_doors(self, dt: float, station: Station) -> None:
        positions = self.train.door_positions()
        for door, x in enumerate(positions):
            self._door_timer[door] = self._door_timer.get(door, 0.0) - dt
            if self._door_timer[door] > 0.0:
                continue
            if self._alight_queue.get(door, 0) > 0:
                self._alight_queue[door] -= 1
                self.train.passengers = max(0, self.train.passengers - 1)
                self.alighted += 1
                self.people.append(
                    Passenger(
                        x=x + self.rng.uniform(-0.3, 0.3),
                        depth=1.0,
                        look=self.rng.randrange(1_000_000),
                        station=station.index,
                        state="alighting",
                        wants_to_board=False,
                        timer=STEP_TIME,
                        speed=self.rng.uniform(1.2, 1.8),
                        target_x=self._exit_for(station, x),
                    )
                )
                self._door_timer[door] = DOOR_INTERVAL
                continue
            if self.train.is_full:
                continue
            for person in self.people:
                if (
                    person.state == "to_door"
                    and person.door == door
                    and person.station == station.index
                    and abs(person.x - person.target_x) < 0.25
                    and person.depth >= 0.93
                ):
                    person.state = "boarding"
                    person.timer = STEP_TIME
                    self._door_timer[door] = DOOR_INTERVAL
                    break

    def _maybe_latecomer(self, dt: float, station: Station) -> None:
        """Now and then somebody comes running down the stairs."""
        if self.rng.random() >= LATECOMER_RATE * station.popularity * self.demand * dt:
            return
        entrance = self._exit_for(station, self.rng.choice(self.train.door_positions()))
        person = Passenger(
            x=entrance,
            depth=0.1,
            look=self.rng.randrange(1_000_000),
            station=station.index,
            late=True,
            speed=self.rng.uniform(1.6, 2.4),
        )
        self.people.append(person)
        self._send_to_door(person)

    def _exit_for(self, station: Station, x: float) -> float:
        """Where a passenger leaving the train at ``x`` walks to."""
        length = station.platform_length
        exits = [station.platform_start + length * 0.22, station.platform_start + length * 0.78]
        nearest = min(exits, key=lambda exit_x: abs(exit_x - x))
        return nearest + self.rng.uniform(-1.5, 1.5)

    def _update_person(self, person: Passenger, dt: float) -> None:
        if person.bubble is not None:
            person.bubble.age += dt
            if person.bubble.expired:
                person.bubble = None
        person.moving = False

        if person.state == "to_door":
            speed = person.speed * (1.9 if person.rushing else 1.0)
            distance = person.target_x - person.x
            if abs(distance) > 0.05:
                person.facing = 1 if distance > 0 else -1
                person.x = approach(person.x, person.target_x, speed * dt)
                person.moving = True
            if abs(distance) < 3.0:
                if person.depth < 1.0:
                    person.moving = True
                person.depth = approach(person.depth, 1.0, 0.9 * dt)
        elif person.state == "boarding":
            person.timer -= dt
            if person.timer <= 0.0:
                self.train.passengers += 1
                self.boarded += 1
                self.total_carried += 1
                person.state = "gone"
        elif person.state == "alighting":
            person.timer -= dt
            if person.timer <= 0.0:
                person.state = "leaving"
        elif person.state == "leaving":
            distance = person.target_x - person.x
            person.facing = 1 if distance > 0 else -1
            person.x = approach(person.x, person.target_x, person.speed * dt)
            person.depth = approach(person.depth, 0.2, 0.35 * dt)
            person.moving = True
            if abs(distance) < 0.1:
                person.state = "gone"

    def forget_stations_before(self, index: int) -> None:
        """Remove the people of stations the train has left behind."""
        self.people = [person for person in self.people if person.station >= index]
