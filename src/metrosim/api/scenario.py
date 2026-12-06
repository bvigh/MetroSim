"""The two building blocks of an extension: ``@on`` and :class:`Scenario`.

``@on("event_name")``
    Turns a plain function into an *event handler*.  Good for small reactions
    such as a passenger commenting on a hard stop.

:class:`Scenario`
    A little story with a beginning, a middle and an end: a hungry cat, a fire
    on the platform, a bomb on the train.  The game's *director* decides when a
    scenario starts; your class decides what happens.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from ..core.events import Event
    from .game import Game

#: When the director may start a scenario.
TRIGGERS = ("station", "departure", "tunnel", "manual")

#: Name of the attribute ``@on`` uses to mark a function.
HANDLER_MARK = "_metrosim_events"


def on(*event_names: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Mark a function as a handler for one or more events.

    ::

        from metrosim.api import on

        @on("doors_opened")
        def greet(game, event):
            game.say(f"Hello {event.station.name}!")

    The function is called with the :class:`~metrosim.api.Game` and the
    :class:`~metrosim.api.Event` every time the event happens.
    """
    if not event_names or not all(isinstance(name, str) for name in event_names):
        raise TypeError('Use @on with event names, for example @on("doors_opened").')

    def mark(function: Callable[..., Any]) -> Callable[..., Any]:
        names = list(getattr(function, HANDLER_MARK, []))
        names.extend(event_names)
        setattr(function, HANDLER_MARK, names)
        return function

    return mark


def snake_case(name: str) -> str:
    """``"HungryCat"`` -> ``"hungry_cat"``."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


class Scenario:
    """Base class for scenarios.  Make a subclass and fill in the methods.

    ::

        from metrosim.api import Scenario

        class HungryCat(Scenario):
            title = "Hungry cat"
            trigger = "station"

            def start(self, game):
                self.cat = game.spawn("cat")
                self.cat.say("Meow! I'm starving!")

            def update(self, game, dt):
                if game.driver.is_near(self.cat):
                    self.succeed(100, "The cat is happy.")

    **Settings** (class attributes):

    ``title``
        The name shown to the player.
    ``description``
        One sentence about what happens.
    ``trigger``
        When the scenario may begin: ``"station"`` (the doors have just opened
        at a station), ``"departure"`` (the doors are about to close),
        ``"tunnel"`` (the train is rolling between two stations) or
        ``"manual"`` (never by itself - only from the scenario menu or a test).
    ``chance``
        How likely it is compared to other scenarios (2.0 = twice as often).
    ``once``
        ``True``: at most once per run.
    ``pauses_timetable``
        ``True``: the time the scenario takes is added to the timetable, so
        the player is not punished for being late afterwards.

    **Methods you can write** - every one of them is optional:

    ``can_start(game)``, ``start(game)``, ``update(game, dt)``,
    ``on_event(game, event)``, ``cleanup(game)`` and ``on_<event name>(game,
    event)`` for a single kind of event, e.g. ``on_doors_closed``.

    **Methods you can call**: :meth:`succeed`, :meth:`fail`, :meth:`finish`.
    """

    title: str = ""
    description: str = ""
    trigger: str = "station"
    chance: float = 1.0
    once: bool = True
    pauses_timetable: bool = True

    def __init__(self) -> None:
        #: The game this scenario is running in (set just before ``start``).
        self.game: Game | None = None
        #: ``True`` between ``start`` and the end of the scenario.
        self.active = False
        #: Seconds since the scenario started.
        self.elapsed = 0.0
        #: ``"success"``, ``"failure"`` or ``"finished"`` once it is over.
        self.outcome: str | None = None
        #: The last message given to :meth:`succeed` or :meth:`fail`.
        self.message = ""

    # ------------------------------------------------------- naming helpers
    @classmethod
    def scenario_name(cls) -> str:
        """The name used on the command line: ``HungryCat`` -> ``hungry_cat``."""
        return snake_case(cls.__name__)

    @classmethod
    def display_title(cls) -> str:
        return cls.title or cls.__name__

    # ---------------------------------------------------- methods to override
    def can_start(self, game: Game) -> bool:
        """Return ``False`` when this is not a good moment for the scenario."""
        return True

    def start(self, game: Game) -> None:
        """Called once when the scenario begins.  Set the scene here."""

    def update(self, game: Game, dt: float) -> None:
        """Called many times per second while the scenario is active.

        ``dt`` is the time since the last call in seconds (about 0.017).
        """

    def on_event(self, game: Game, event: Event) -> None:
        """Called for every event that happens while the scenario is active."""

    def cleanup(self, game: Game) -> None:
        """Called once when the scenario is over, however it ended."""

    # -------------------------------------------------------- ending a story
    def succeed(self, points: float = 0, message: str = "") -> None:
        """End the scenario as a success and give ``points`` to the player."""
        self._end("success", abs(points), message)

    def fail(self, points: float = 0, message: str = "") -> None:
        """End the scenario as a failure and take ``points`` away."""
        self._end("failure", -abs(points), message)

    def finish(self, message: str = "") -> None:
        """End the scenario without points."""
        self._end("finished", 0, message)

    def _end(self, outcome: str, points: float, message: str) -> None:
        if not self.active:
            return
        self.active = False
        self.outcome = outcome
        self.message = message
        game = self.game
        if game is None:
            return
        if points:
            game.score.add(points, f"{self.display_title()}: {message or outcome}", "scenario")
        if message:
            game.radio(message)
        game.director.scenario_ended(self)

    def __repr__(self) -> str:
        state = "active" if self.active else (self.outcome or "not started")
        return f"<{type(self).__name__} ({state})>"
