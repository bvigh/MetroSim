"""Helpers for testing extensions without opening a window.

The most useful one is :class:`Playtest`: a robot player that can drive the
train, press buttons and walk around, so a test reads like a little story::

    from metrosim.testing import Playtest
    from my_extension import HungryCat

    def test_feeding_the_cat_gives_points():
        play = Playtest()
        play.drive_to_next_station()
        scenario = play.start_scenario(HungryCat)
        play.leave_cab()
        play.walk_to(scenario.cat)
        play.press("action")
        play.run(5)
        assert scenario.outcome == "success"

Run the tests with ``pytest``.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from .api.game import Game
from .api.loader import ExtensionManager
from .api.scenario import Scenario
from .core.autopilot import AutoDriver
from .core.events import Event
from .core.line import Line, build_line, load_line
from .core.sim import Simulation
from .core.stage import _position_of

#: Simulated seconds per step - the same as the real game at 60 frames per second.
STEP = 1.0 / 60.0

TEST_STATION_NAMES = ["Alfa", "Béta tér", "Gamma utca", "Delta", "Epszilon", "Zéta", "Éta", "Théta"]


def make_line(
    stations: int = 5,
    distance: float = 600.0,
    *,
    cars: int = 3,
    speed_limit: float = 70.0,
    restrictions: list[dict] | None = None,
    **train: Any,
) -> Line:
    """Build a small made-up line for tests.

    ``stations``
        How many stations (2 to 8).
    ``distance``
        Metres between neighbouring stations.
    ``cars``
        Length of the train in cars (short trains make tests fast).
    ``train``
        Any other train setting, e.g. ``max_brake=1.5``.
    """
    if not 2 <= stations <= len(TEST_STATION_NAMES):
        raise ValueError(f"A test line has 2 to {len(TEST_STATION_NAMES)} stations.")
    data = {
        "id": "testline",
        "name": "T1",
        "city": "Testville",
        "color": "#3366CC",
        "speed_limit": speed_limit,
        "train": {"id": "tester", "name": "Test train", "cars": cars, "car_length": 16.0, **train},
        "stations": [
            {"name": name, "distance": 0.0 if index == 0 else distance}
            for index, name in enumerate(TEST_STATION_NAMES[:stations])
        ],
        "restrictions": restrictions or [],
    }
    return build_line(data)


def make_game(
    line: Line | str | None = None,
    *,
    reverse: bool = False,
    start: str | int | None = None,
    end: str | int | None = None,
    seed: int = 1,
    level: str = "off",
    scenarios: list[type[Scenario]] | tuple[type[Scenario], ...] = (),
    modules: list[ModuleType] | tuple[ModuleType, ...] = (),
    extensions: list[str | Path] | tuple[str | Path, ...] = (),
    builtin: bool = False,
    strict: bool = True,
) -> Game:
    """Create a game without a window.

    ``line``
        A :class:`Line`, the name of a line that ships with the game
        (``"budapest_m2"``) or nothing for a small test line.
    ``reverse`` / ``start`` / ``end``
        For a line that ships with the game: drive it in the other
        direction, or only from one station to another.
    ``level``
        How often random scenarios start: ``"off"`` (default), ``"calm"``,
        ``"normal"`` or ``"chaos"``.
    ``scenarios`` / ``modules``
        Scenario classes and extension modules to load.
    ``extensions``
        Extension files (or folders full of them) to load, e.g.
        ``["extensions/party_train.py"]``.
    ``builtin``
        Also load the example extensions that ship with the game.
    ``strict``
        ``True`` (default): a mistake in an extension fails the test.
    """
    if line is None:
        line = make_line()
    elif isinstance(line, str):
        line = load_line(line, reverse=reverse, start=start, end=end)
    game = Game(Simulation(line, seed=seed), level=level)
    game.strict = strict
    manager = ExtensionManager(game)
    game.extensions = manager  # type: ignore[attr-defined]
    if builtin:
        manager.load_builtin()
    for module in modules:
        manager.load_module(module)
    for path in extensions:
        if Path(path).is_dir():
            manager.load_directory(path)
        else:
            manager.load_file(path)
    if strict and game.errors:
        raise AssertionError(f"An extension could not be loaded: {game.errors[0]}")
    for scenario in scenarios:
        game.director.register(scenario)
    return game


class Playtest:
    """A robot player for tests.

    All the arguments are passed on to :func:`make_game`.  The game is
    available as ``play.game``.
    """

    def __init__(self, line: Line | str | None = None, **options: Any) -> None:
        self.game = make_game(line, **options)
        self.sim = self.game.sim
        self._auto = AutoDriver(self.sim)
        #: Every event that happened, oldest first.
        self.events: list[Event] = []
        #: Every text that appeared in a speech bubble, oldest first.
        self.said: list[str] = []
        self._seen_bubbles: dict[int, Any] = {}
        self.game.events.subscribe("*", self.events.append)
        self.game.start()

    # ----------------------------------------------------------------- views
    @property
    def messages(self) -> list[str]:
        """The texts of all radio messages so far."""
        return [message.text for message in self.game.stage.message_log]

    def events_named(self, name: str) -> list[Event]:
        """All events with this name that have happened so far."""
        return [event for event in self.events if event.name == name]

    def happened(self, name: str) -> bool:
        """Has an event with this name happened?"""
        return any(event.name == name for event in self.events)

    # ---------------------------------------------------------------- time
    def step(self, autopilot: bool = False) -> None:
        """Advance the game by one frame."""
        if autopilot:
            self._auto.update(STEP)
        self.game.update(STEP)
        self._collect_bubbles()

    def run(self, seconds: float, lever: float | None = None) -> None:
        """Let ``seconds`` pass.  ``lever`` (-1..+1) is held if given."""
        if lever is not None:
            self.sim.controls.lever = lever
        for _ in range(max(1, round(seconds / STEP))):
            self.step()

    def run_until(
        self, condition: Callable[[], bool], timeout: float = 120.0, autopilot: bool = False
    ) -> bool:
        """Advance until ``condition()`` is true.  Returns ``False`` on timeout."""
        for _ in range(round(timeout / STEP)):
            if condition():
                return True
            self.step(autopilot)
        return bool(condition())

    # -------------------------------------------------------------- driving
    def drive(self, seconds: float) -> None:
        """Let the computer drive (doors included) for ``seconds``."""
        for _ in range(max(1, round(seconds / STEP))):
            self.step(autopilot=True)

    def drive_until(self, condition: Callable[[], bool], timeout: float = 900.0) -> bool:
        """Let the computer drive until ``condition()`` is true."""
        return self.run_until(condition, timeout, autopilot=True)

    def drive_to_next_station(self, open_doors: bool = True) -> None:
        """Let the computer drive to the next station.

        With ``open_doors=False`` the train stops at the platform but the
        doors stay closed.
        """
        sim = self.sim
        target = sim.next_stop
        if target is not None and sim.at_station is target:
            # Standing at a station that has not been served yet (the start of the run).
            following = target.index + 1
            target = sim.line.stations[following] if following < len(sim.line.stations) else None
        if target is None:
            raise AssertionError("The train is already at the last station.")

        def arrived() -> bool:
            if sim.at_station is not target:
                return False
            return sim.doors.is_open if open_doors else sim.train.is_stopped

        self._auto.keep_doors_closed_at = None if open_doors else target.index
        try:
            if not self.drive_until(arrived):
                raise AssertionError(f"The train never reached {target.name}.")
        finally:
            self._auto.keep_doors_closed_at = None
        sim.controls.lever = -0.5

    def stop(self, timeout: float = 60.0) -> None:
        """Brake until the train stands still."""
        self.sim.controls.lever = -0.8
        self.run_until(lambda: self.sim.train.is_stopped, timeout)

    # -------------------------------------------------------------- actions
    def press(self, button: str) -> None:
        """Press a button of the driver's desk (see ``metrosim.core.sim.BUTTONS``)."""
        self.game.press(button)
        self._collect_bubbles()

    def answer(self, choice: int | str) -> None:
        """Answer the open dialog: a number (1-4) or the text of an answer."""
        dialog = self.game.stage.dialog
        if dialog is None:
            raise AssertionError("There is no dialog to answer.")
        if isinstance(choice, str):
            if choice not in dialog.choices:
                raise AssertionError(f"{choice!r} is not one of {dialog.choices}.")
            choice = dialog.choices.index(choice) + 1
        self.press(f"choice_{choice}")

    def leave_cab(self) -> None:
        """Step out of the cab (the train must stand still)."""
        if self.game.driver.in_cab:
            self.press("cab")
        if self.game.driver.in_cab:
            raise AssertionError("The driver could not leave the cab - is the train moving?")

    def enter_cab(self) -> None:
        """Walk back to the cab and climb in."""
        if self.game.driver.in_cab:
            return
        self.walk_to(self.sim.cab_door_x)
        self.press("cab")
        if not self.game.driver.in_cab:
            raise AssertionError("The driver could not get back into the cab.")

    def walk_to(self, target: Any, reach: float = 0.3, timeout: float = 120.0) -> None:
        """Walk (outside the cab) to an actor or a position."""
        driver = self.game.driver
        if driver.in_cab:
            raise AssertionError("Call leave_cab() before walk_to().")
        for _ in range(round(timeout / STEP)):
            distance = _position_of(target) - driver.x
            if abs(distance) <= reach:
                break
            self.sim.controls.walk = 1.0 if distance > 0 else -1.0
            self.step()
        self.sim.controls.walk = 0.0
        self.step()

    def hold_action(self, seconds: float) -> None:
        """Hold the action button down for ``seconds``."""
        self.sim.controls.action = True
        self.press("action")
        self.run(seconds)
        self.sim.controls.action = False
        self.step()

    # ------------------------------------------------------------- scenarios
    def start_scenario(self, scenario: type[Scenario] | str) -> Scenario:
        """Start a scenario right now and return it."""
        if isinstance(scenario, type) and scenario not in self.game.director.scenarios:
            self.game.director.register(scenario)
        started = self.game.director.start(scenario)
        assert started is not None
        self._collect_bubbles()
        return started

    # -------------------------------------------------------------- internals
    def _collect_bubbles(self) -> None:
        sim = self.sim
        speakers: list[Any] = [sim.driver, *sim.stage.actors, *sim.passengers.people]
        bubbles = [speaker.bubble for speaker in speakers if speaker.bubble is not None]
        bubbles.extend(voice.bubble for voice in sim.stage.voices)
        for bubble in bubbles:
            if id(bubble) not in self._seen_bubbles:
                # Keeping the bubble itself makes sure its id is never used again.
                self._seen_bubbles[id(bubble)] = bubble
                self.said.append(bubble.text)
        if len(self._seen_bubbles) > 5000:  # pragma: no cover - very long tests
            self._seen_bubbles = {id(bubble): bubble for bubble in bubbles}
