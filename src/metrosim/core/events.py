"""A tiny publish/subscribe event system.

The simulation *emits* events ("the doors opened", "the train stopped") and
anything that is interested *subscribes* to them.  This keeps the parts of
the game independent of each other: the scoring rules, the sound engine and
your extensions all simply listen for the same events.

See ``docs/api-reference.md`` for the list of events and their data.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any


class Event:
    """Something that happened in the game.

    Every event has a ``name`` (for example ``"doors_opened"``), the game
    ``time`` at which it happened and some extra data that depends on the
    kind of event.  The data is read like normal attributes::

        def handler(game, event):
            print(event.name)           # "station_arrived"
            print(event.station.name)   # "Deák Ferenc tér"

    Use :meth:`get` when a piece of data may be missing.
    """

    __slots__ = ("name", "time", "data")

    def __init__(self, name: str, time: float = 0.0, **data: Any) -> None:
        self.name = name
        self.time = time
        self.data = data

    def __getattr__(self, key: str) -> Any:
        # Only called when the normal attribute lookup fails, i.e. for data.
        try:
            data = object.__getattribute__(self, "data")
        except AttributeError:  # pragma: no cover - only during copy/pickle
            raise AttributeError(key) from None
        try:
            return data[key]
        except KeyError:
            raise AttributeError(
                f"Event {self.name!r} has no data called {key!r}. "
                f"It has: {', '.join(sorted(data)) or 'no data at all'}."
            ) from None

    def get(self, key: str, default: Any = None) -> Any:
        """Return the data called ``key``, or ``default`` if there is none."""
        return self.data.get(key, default)

    def __repr__(self) -> str:
        details = ", ".join(f"{key}={value!r}" for key, value in self.data.items())
        return f"Event({self.name!r}{', ' if details else ''}{details})"


Handler = Callable[[Event], None]
ErrorHandler = Callable[[Handler, Event, Exception], None]

#: Subscribe to this name to receive *every* event.
ALL_EVENTS = "*"


class EventBus:
    """Delivers events to the functions that subscribed to them."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[tuple[Handler, object]]] = {}
        #: The most recent events, newest last.  Handy for tests and debugging.
        self.history: deque[Event] = deque(maxlen=400)
        #: Called when a handler raises.  If ``None`` the exception propagates.
        self.error_handler: ErrorHandler | None = None
        #: Returns the current game time; set by the simulation.
        self.clock: Callable[[], float] = lambda: 0.0

    def subscribe(self, name: str, handler: Handler, owner: object = None) -> None:
        """Call ``handler(event)`` whenever an event called ``name`` is emitted.

        ``owner`` is any object; :meth:`unsubscribe_owner` removes all the
        handlers that belong to it in one go.
        """
        self._handlers.setdefault(name, []).append((handler, owner))

    def unsubscribe(self, name: str, handler: Handler) -> None:
        """Stop calling ``handler`` for events called ``name``."""
        handlers = self._handlers.get(name, [])
        self._handlers[name] = [(h, o) for (h, o) in handlers if h != handler]

    def unsubscribe_owner(self, owner: object) -> None:
        """Remove every handler that was subscribed with this ``owner``."""
        for name, handlers in self._handlers.items():
            self._handlers[name] = [(h, o) for (h, o) in handlers if o is not owner]

    def emit(self, name: str, **data: Any) -> Event:
        """Create an event and deliver it to all subscribed handlers."""
        event = Event(name, self.clock(), **data)
        self.history.append(event)
        # Copy the lists: handlers may subscribe/unsubscribe while we iterate.
        handlers = list(self._handlers.get(name, ())) + list(self._handlers.get(ALL_EVENTS, ()))
        for handler, _owner in handlers:
            try:
                handler(event)
            except Exception as error:
                if self.error_handler is None:
                    raise
                self.error_handler(handler, event, error)
        return event

    def last(self, name: str) -> Event | None:
        """Return the most recent event called ``name`` (or ``None``)."""
        for event in reversed(self.history):
            if event.name == name:
                return event
        return None

    def count(self, name: str) -> int:
        """How many events called ``name`` are in the recent history."""
        return sum(1 for event in self.history if event.name == name)
