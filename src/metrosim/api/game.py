"""The :class:`Game` object - an extension's window into the game world.

Every function of an extension receives the game as its first argument::

    @on("doors_opened")
    def greet(game, event):
        game.say("Good morning!")

Everything an extension may read or do is reachable from that one object.
See ``docs/api-reference.md`` for the full list.
"""

from __future__ import annotations

import random
import sys
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from ..core.doors import Doors
from ..core.driver import Driver
from ..core.events import Event, EventBus
from ..core.line import Line, Signal, Station
from ..core.passengers import PassengerManager
from ..core.schedule import Timetable
from ..core.scoring import ScoreBoard
from ..core.sim import BUTTONS, Simulation
from ..core.stage import Actor, Bubble, Dialog, Effect, Objective, RadioMessage, Stage
from ..core.train import Train
from .director import Director

#: The camera shows roughly this many metres behind the front of the train.
VISIBLE_BEHIND = 21.0


@dataclass
class ExtensionError:
    """A mistake in an extension that the game caught."""

    source: str
    message: str
    details: str
    time: float

    def __str__(self) -> str:
        return f"{self.source}: {self.message}"


class Timer:
    """Returned by :meth:`Game.after` and :meth:`Game.every`.  Call ``cancel()`` to stop it."""

    def __init__(
        self,
        due: float,
        callback: Callable[..., None],
        interval: float | None = None,
        owner: object = None,
    ) -> None:
        self.due = due
        self.callback = callback
        self.interval = interval
        self.owner = owner
        self.cancelled = False

    def cancel(self) -> None:
        """Stop the timer; its function will not be called (again)."""
        self.cancelled = True


class Game:
    """Everything an extension can see and do.

    **Things to look at**

    ``game.train``, ``game.doors``, ``game.driver``, ``game.line``,
    ``game.station``, ``game.next_station``, ``game.passengers``,
    ``game.score``, ``game.time``, ``game.random``

    **Things to do**

    ``game.say()``, ``game.radio()``, ``game.announce()``, ``game.dialog()``, ``game.ask_button()``,
    ``game.objective()``, ``game.spawn()``, ``game.effect()``, ``game.sound()``,
    ``game.after()``, ``game.every()``, ``game.on()``, ``game.hold_train()`` ...
    """

    def __init__(self, sim: Simulation, level: str = "normal") -> None:
        #: The simulation behind the game.  Advanced use only.
        self.sim = sim
        #: Starts and stops scenarios.
        self.director = Director(self, level)
        #: Mistakes in extensions that were caught while playing.
        self.errors: list[ExtensionError] = []
        #: ``True`` makes mistakes in extensions crash loudly (used by tests).
        self.strict = False
        #: Text lines written with :meth:`log`, newest last.
        self.log_lines: list[str] = []
        self._timers: list[Timer] = []
        self._owners: list[object] = []
        self._holds: dict[str, object] = {}
        self._temporary_signals: list[tuple[object, Signal]] = []
        self._speed_marker_owner: object = None
        sim.events.error_handler = self._event_error

    # =================================================================== look
    @property
    def train(self) -> Train:
        """The player's train: ``game.train.speed_kmh``, ``game.train.position`` ..."""
        return self.sim.train

    @property
    def doors(self) -> Doors:
        """The passenger doors: ``game.doors.is_open``, ``game.doors.is_closed``."""
        return self.sim.doors

    @property
    def driver(self) -> Driver:
        """The player's character: ``game.driver.is_outside``, ``game.driver.give(...)``."""
        return self.sim.driver

    @property
    def line(self) -> Line:
        """The metro line: ``game.line.name``, ``game.line.stations``."""
        return self.sim.line

    @property
    def passengers(self) -> PassengerManager:
        """The passengers: ``game.passengers.onboard``, ``game.passengers.waiting``."""
        return self.sim.passengers

    @property
    def score(self) -> ScoreBoard:
        """The score sheet: ``game.score.add(50, "Fed the cat")``."""
        return self.sim.score

    @property
    def stage(self) -> Stage:
        """All actors, dialogs and effects that are in the world right now."""
        return self.sim.stage

    @property
    def events(self) -> EventBus:
        """The event system.  Usually :meth:`on` and :meth:`emit` are all you need."""
        return self.sim.events

    @property
    def timetable(self) -> Timetable:
        """Scheduled arrival and departure times."""
        return self.sim.timetable

    @property
    def random(self) -> random.Random:
        """The game's random number generator: ``game.random.choice([...])``.

        Use this instead of the ``random`` module so that tests can repeat a run.
        """
        return self.sim.rng

    @property
    def time(self) -> float:
        """Seconds since the run started."""
        return self.sim.time

    @property
    def clock_text(self) -> str:
        """The time of day in the game, e.g. ``"08:03:27"``."""
        return self.sim.clock_text

    @property
    def station(self) -> Station | None:
        """The station the train is standing at, or ``None`` between stations."""
        return self.sim.at_station

    @property
    def next_station(self) -> Station | None:
        """The next station the train will stop at (``None`` at the end of the line)."""
        return self.sim.next_stop

    @property
    def stations_left(self) -> int:
        """How many stations are still ahead (including the next one)."""
        return len(self.line.stations) - self.sim.station_index

    @property
    def distance_to_next_station(self) -> float:
        """Metres to the stop marker of the next station (0 at the end of the line)."""
        distance = self.sim.distance_to_stop
        return max(0.0, distance) if distance is not None else 0.0

    @property
    def speed_limit(self) -> float:
        """The speed limit at the train's position in km/h."""
        return self.sim.speed_limit_kmh

    @property
    def next_signal(self) -> Signal | None:
        """The first signal ahead of the train."""
        return self.line.next_signal(self.train.position)

    def signals_ahead(self, count: int = 2) -> list[Signal]:
        """The next ``count`` signals ahead of the train, nearest first."""
        ahead = [signal for signal in self.line.signals if signal.position > self.train.position]
        return ahead[:count]

    def nearest_door(self, x: float | Any) -> float:
        """Position (metres) of the train door closest to ``x`` (a position or an actor)."""
        position = x if isinstance(x, (int, float)) else x.x
        return min(self.train.door_positions(), key=lambda door: abs(door - position))

    def chance(self, probability: float) -> bool:
        """``True`` with the given probability: ``if game.chance(0.3): ...``"""
        return self.random.random() < probability

    # ================================================================== speak
    def say(
        self,
        text: str,
        who: Any = None,
        *,
        duration: float | None = None,
        style: str = "speech",
        where: str = "auto",
    ) -> Bubble | None:
        """Show a speech bubble.

        Without ``who`` a random passenger says it: somebody on the platform
        if there is anybody near the camera, otherwise somebody on the train.
        ``who`` can be an actor, a passenger or ``game.driver``.
        ``style`` is ``"speech"``, ``"shout"`` or ``"thought"``.
        ``where`` can force ``"platform"`` or ``"train"``.
        """
        if who is not None:
            return who.say(text, duration, style)
        if where in ("auto", "platform"):
            person = self.passengers.random_person(
                near=self.train.position - VISIBLE_BEHIND / 2, radius=VISIBLE_BEHIND / 2 + 1.0
            )
            if person is not None:
                return person.say(text, duration, style)
            if where == "platform":
                return None
        offset = self.random.uniform(4.0, min(16.0, self.train.length - 2.0))
        return self.stage.add_voice(text, offset, duration, style)

    def radio(
        self, text: str, speaker: str = "Control", duration: float | None = None
    ) -> RadioMessage:
        """Show a message from the control centre (or anybody else) on the cab radio."""
        message = self.stage.add_message(RadioMessage(text, speaker, duration))
        self.events.emit("radio_message", text=text, speaker=speaker)
        return message

    def announce(self, text: str, duration: float | None = None) -> RadioMessage | None:
        """Make an announcement over the loudspeakers of the train.

        An empty text is ignored, so this is safe to combine with
        ``game.line.announcement(...)`` on lines that have no such text.
        """
        if not text:
            return None
        message = RadioMessage(text, "Announcement", duration)
        self.stage.announcement = message
        self.events.emit("announcement", text=text)
        return message

    def dialog(
        self,
        text: str,
        choices: list[str] | tuple[str, ...] = (),
        *,
        title: str = "",
        timeout: float | None = None,
        on_choice: Callable[..., None] | None = None,
        on_timeout: Callable[..., None] | None = None,
        pause: bool = False,
    ) -> Dialog:
        """Ask the player a question with up to four answers (keys 1-4).

        ``on_choice(game, answer)`` is called with the text of the chosen
        answer.  With a ``timeout`` (seconds) a countdown runs and
        ``on_timeout(game)`` is called if the player is too slow.
        ``pause=True`` freezes the game while the dialog is open.
        """
        owner = self._owner
        chosen = list(choices)

        def choice_made(index: int) -> None:
            if on_choice is not None:
                answer = chosen[index] if chosen else None
                self._call(owner, on_choice, self, answer)

        def timed_out() -> None:
            if on_timeout is not None:
                self._call(owner, on_timeout, self)

        dialog = Dialog(
            text,
            chosen,
            title=title,
            timeout=timeout,
            on_choice=choice_made,
            on_timeout=timed_out,
            pause=pause,
            owner=owner,
        )
        self.stage.show_dialog(dialog)
        self.events.emit("dialog_opened", dialog=dialog)
        return dialog

    def ask_button(
        self,
        button: str,
        text: str,
        *,
        title: str = "",
        timeout: float | None = None,
        on_press: Callable[..., None] | None = None,
        on_timeout: Callable[..., None] | None = None,
    ) -> Dialog:
        """Ask the player to press one button of the driver's desk.

        ``button`` is one of ``"call_fire"``, ``"call_police"``,
        ``"call_ambulance"``, ``"call_control"``, ``"horn"``, ``"announce"`` ...
        The game shows which key that is.  ``on_press(game)`` is called when
        the player presses it, ``on_timeout(game)`` when the time runs out.
        """
        if button not in BUTTONS:
            raise ValueError(f"Unknown button {button!r}. Use one of: {', '.join(BUTTONS)}")
        owner = self._owner

        def pressed(_index: int) -> None:
            if on_press is not None:
                self._call(owner, on_press, self)

        def timed_out() -> None:
            if on_timeout is not None:
                self._call(owner, on_timeout, self)

        dialog = Dialog(
            text,
            title=title,
            timeout=timeout,
            on_choice=pressed,
            on_timeout=timed_out,
            button=button,
            owner=owner,
        )
        self.stage.show_dialog(dialog)
        self.events.emit("dialog_opened", dialog=dialog)
        return dialog

    def objective(self, text: str, target: Any = None) -> None:
        """Tell the player what to do.  ``target`` (an actor or a position) gets an arrow."""
        self.stage.objective = Objective(text, target, owner=self._owner)

    def clear_objective(self) -> None:
        """Remove the objective text from the screen."""
        self.stage.objective = None

    def log(self, *things: Any) -> None:
        """Write a line to the terminal and to the in-game debug overlay (F3).

        Works like ``print`` - useful to find out what your extension is doing.
        """
        line = " ".join(str(thing) for thing in things)
        self.log_lines.append(f"[{self.time:6.1f}] {line}")
        del self.log_lines[:-200]
        print(f"[metrosim {self.time:6.1f}s] {line}")

    # ================================================================== world
    def spawn(
        self, kind: str, x: float | None = None, lane: str = "platform", **options: Any
    ) -> Actor:
        """Put something into the world and return it.

        ``kind``
            ``"cat"``, ``"fire"``, ``"police"``, ``"thief"``, ``"firefighter"``,
            ``"worker"``, ``"train"``, ``"person"``, ``"bag"`` ... (see the docs)
        ``x``
            Position along the line in metres.  Left out: a visible spot on
            the platform a few metres behind the driver's cab.
        ``lane``
            ``"platform"``, ``"track"`` or ``"train"``.
        ``options``
            ``label``, ``size``, ``facing``, ``depth``, ``solid``, ``length``,
            ``state`` and anything else you want to remember in ``actor.data``.
        """
        if x is None:
            x = self.train.position - self.random.uniform(7.0, 15.0)
        owner = self._owner
        actor = Actor(kind, x, lane, owner=owner, **options)
        actor._run_callback = lambda callback: self._call(owner, callback, self)
        if lane == "train":
            actor.ride_train(self.train.position - x)
        self.stage.add_actor(actor)
        self.events.emit("actor_spawned", actor=actor)
        return actor

    def effect(
        self,
        kind: str,
        x: float | Any = None,
        *,
        lane: str = "platform",
        duration: float = 1.5,
        on_train: bool = False,
        **data: Any,
    ) -> Effect:
        """Show a visual effect.

        ``kind`` is ``"explosion"``, ``"smoke"``, ``"confetti"``, ``"flash"`` or ``"sparks"``.

        ``x`` is a position or an actor (default: the middle of the first car).
        ``on_train=True`` makes the effect move along with the train.
        """
        if x is None:
            position = self.train.position - 8.0
        elif isinstance(x, (int, float)):
            position = float(x)
        else:
            position = float(x.x)
        effect = Effect(kind, position, lane, duration, owner=self._owner, **data)
        if on_train:
            effect.train_offset = self.train.position - position
        self.stage.add_effect(effect)
        self.events.emit("effect", effect=effect, kind=kind)
        return effect

    def shake(self, strength: float = 1.0, duration: float = 0.6) -> Effect:
        """Shake the screen."""
        return self.effect("shake", duration=duration, strength=strength)

    def sound(self, name: str) -> None:
        """Play a sound effect by name, e.g. ``"alarm"``, ``"meow"``, ``"explosion"``.

        Unknown names are silently ignored, so a missing sound never breaks a scenario.
        """
        self.events.emit("sound", sound=name)

    def speed_marker(self, kmh: float | None, label: str = "") -> None:
        """Highlight a speed on the speedometer (``None`` removes the mark)."""
        if kmh is None:
            self.stage.speed_marker = None
            self._speed_marker_owner = None
        else:
            self.stage.speed_marker = (float(kmh), label)
            self._speed_marker_owner = self._owner

    # =============================================================== the line
    def set_signal(self, signal: Signal | None, aspect: str) -> None:
        """Change a signal to ``"green"``, ``"yellow"`` or ``"red"``."""
        if aspect not in ("green", "yellow", "red"):
            raise ValueError('A signal can be "green", "yellow" or "red".')
        if signal is not None and signal.aspect != aspect:
            signal.aspect = aspect
            self.events.emit("signal_changed", signal=signal, aspect=aspect)

    def add_signal(self, distance: float, aspect: str = "red") -> Signal:
        """Put up a temporary signal ``distance`` metres ahead of the train.

        The signal disappears when the scenario that made it is over.
        """
        signal = Signal(self.train.position + distance, "temporary", aspect, id="temporary")
        self.line.signals.append(signal)
        self.line.signals.sort(key=lambda item: item.position)
        self._temporary_signals.append((self._owner, signal))
        self.events.emit("signal_changed", signal=signal, aspect=aspect)
        return signal

    def remove_signal(self, signal: Signal) -> None:
        """Take down a signal made with :meth:`add_signal`."""
        if signal in self.line.signals:
            self.line.signals.remove(signal)
        self._temporary_signals = [(o, s) for (o, s) in self._temporary_signals if s is not signal]

    def hold_train(self, reason: str) -> None:
        """Stop the train from departing until :meth:`release_train` is called.

        ``reason`` is a short word such as ``"fire"``; it is shown in the cab.
        """
        self.sim.holds.add(reason)
        self._holds[reason] = self._owner

    def release_train(self, reason: str) -> None:
        """Undo :meth:`hold_train`."""
        self.sim.holds.discard(reason)
        self._holds.pop(reason, None)

    def run_express(self, stations: int) -> None:
        """Let the train run through the next ``stations`` stations without stopping."""
        self.sim.express_stations = max(0, int(stations))

    def give_extra_time(self, seconds: float) -> None:
        """Move the timetable ``seconds`` later (the control centre is forgiving)."""
        self.timetable.shift(seconds)

    def end_run(self, reason: str = "ended") -> None:
        """End the whole run right now and show the summary."""
        self.sim.finish(reason)

    # ================================================================== timing
    def after(self, seconds: float, callback: Callable[..., None]) -> Timer:
        """Call ``callback(game)`` once, ``seconds`` from now."""
        timer = Timer(self.time + seconds, callback, None, self._owner)
        self._timers.append(timer)
        return timer

    def every(self, seconds: float, callback: Callable[..., None]) -> Timer:
        """Call ``callback(game)`` again and again, every ``seconds`` seconds."""
        if seconds <= 0:
            raise ValueError("The interval must be longer than zero seconds.")
        timer = Timer(self.time + seconds, callback, seconds, self._owner)
        self._timers.append(timer)
        return timer

    # ================================================================== events
    def on(self, event_name: str, handler: Callable[..., None]) -> None:
        """Call ``handler(game, event)`` whenever ``event_name`` happens.

        Inside a scenario the handler is removed automatically when the
        scenario ends.
        """
        owner = self._owner

        def deliver(event: Event) -> None:
            self._call(owner, handler, self, event)

        self.events.subscribe(event_name, deliver, owner=owner)

    def emit(self, event_name: str, **data: Any) -> Event:
        """Announce an event of your own: ``game.emit("cat_fed", cat=self.cat)``."""
        return self.events.emit(event_name, **data)

    def press(self, button: str) -> None:
        """Press a button of the driver's desk, as if the player had done it."""
        self.sim.press(button)

    # ================================================================== update
    def start(self) -> None:
        """Begin the run (announces ``game_started``)."""
        self.sim.start()

    def update(self, dt: float) -> None:
        """Move the game forward by ``dt`` seconds."""
        before = self.sim.time
        self.sim.update(dt)
        elapsed = self.sim.time - before
        if self.sim.paused:
            self.stage.update_dialog(0.0)
        if elapsed <= 0.0:
            return
        self._run_timers()
        self.director.update(elapsed)

    def _run_timers(self) -> None:
        now = self.time
        for timer in list(self._timers):
            if timer.cancelled or timer.due > now:
                continue
            if timer.interval is None:
                timer.cancelled = True
            else:
                timer.due += timer.interval
            self._call(timer.owner, timer.callback, self)
        self._timers = [timer for timer in self._timers if not timer.cancelled]

    # ============================================================== ownership
    @property
    def _owner(self) -> object:
        """Who is running right now (a scenario or an extension), for clean-up."""
        return self._owners[-1] if self._owners else None

    @contextmanager
    def _as_owner(self, owner: object) -> Iterator[None]:
        self._owners.append(owner)
        try:
            yield
        finally:
            self._owners.pop()

    def _call(self, owner: object, function: Callable[..., Any], *arguments: Any) -> Any:
        """Call a function of an extension; catch and report its mistakes."""
        with self._as_owner(owner):
            try:
                return function(*arguments)
            except Exception as error:
                if self.strict:
                    raise
                self._report(owner, function, error)
        return None

    def release_owned(self, owner: object) -> None:
        """Remove everything ``owner`` (a finished scenario) put into the game."""
        if owner is None:
            return
        self.stage.remove_owned(owner)
        self.events.unsubscribe_owner(owner)
        for timer in self._timers:
            if timer.owner is owner:
                timer.cancelled = True
        for reason, holder in list(self._holds.items()):
            if holder is owner:
                self.release_train(reason)
        for holder, signal in list(self._temporary_signals):
            if holder is owner:
                self.remove_signal(signal)
        if self._speed_marker_owner is owner:
            self.speed_marker(None)

    # ================================================================= errors
    def _event_error(self, handler: Callable[..., Any], event: Event, error: Exception) -> None:
        if self.strict:
            raise error
        self._report(None, handler, error)

    def _report(self, owner: object, function: Callable[..., Any], error: Exception) -> None:
        """Remember a mistake in an extension and tell the player about it."""
        # Point at the extension's own code, not at the game's internals.
        where = ""
        for frame in reversed(traceback.extract_tb(error.__traceback__)):
            filename = frame.filename.replace("\\", "/")
            if "/metrosim/api/" not in filename and "/metrosim/core/" not in filename:
                where = f"{filename.rsplit('/', 1)[-1]}, line {frame.lineno}"
                break
        source = where or getattr(function, "__qualname__", repr(function))
        message = f"{type(error).__name__}: {error}"
        details = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        problem = ExtensionError(source, message, details, self.time)
        self.errors.append(problem)
        print(f"[metrosim] Error in an extension ({source}):\n{details}", file=sys.stderr)
        self.sim.events.error_handler = None
        try:
            self.events.emit("extension_error", error=problem)
        except Exception:  # pragma: no cover - a broken error listener must not kill the game
            pass
        finally:
            self.sim.events.error_handler = self._event_error
        self.director.owner_failed(owner)

    def __repr__(self) -> str:
        return f"<Game {self.line.name} at {self.clock_text}, score {self.score.total}>"
