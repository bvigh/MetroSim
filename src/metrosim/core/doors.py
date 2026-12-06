"""The passenger doors: a small state machine.

::

    CLOSED --open()--> OPENING --> OPEN --close()--> WARNING --> CLOSING --> CLOSED
                          ^                                         |
                          +----------- block() (someone is stuck) --+

``WARNING`` is the time the door buzzer sounds before the doors start moving.
"""

from __future__ import annotations

from enum import Enum


class DoorState(Enum):
    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    WARNING = "warning"
    CLOSING = "closing"


class Doors:
    """All passenger doors of the train (they move together)."""

    def __init__(
        self,
        open_time: float = 1.8,
        close_time: float = 2.2,
        warning_time: float = 1.6,
    ) -> None:
        self.open_time = open_time
        self.close_time = close_time
        self.warning_time = warning_time
        self.state = DoorState.CLOSED
        #: 0.0 = fully closed ... 1.0 = fully open
        self.progress = 0.0
        self._warning_left = 0.0
        #: How long the doors have been fully open during this stop, seconds.
        self.open_duration = 0.0

    # ------------------------------------------------------------------ views
    @property
    def is_closed(self) -> bool:
        """``True`` when the doors are closed and locked."""
        return self.state is DoorState.CLOSED

    @property
    def is_open(self) -> bool:
        """``True`` when the doors are fully open (the buzzer may be sounding)."""
        return self.state in (DoorState.OPEN, DoorState.WARNING)

    @property
    def is_closing(self) -> bool:
        """``True`` while the buzzer sounds or the doors are sliding shut."""
        return self.state in (DoorState.WARNING, DoorState.CLOSING)

    @property
    def can_board(self) -> bool:
        """``True`` while a passenger can still step through."""
        return self.state in (DoorState.OPEN, DoorState.WARNING) or (
            self.state is DoorState.CLOSING and self.progress > 0.55
        )

    # --------------------------------------------------------------- commands
    def open(self) -> bool:
        """Start opening.  Returns ``False`` if the doors are already open(ing)."""
        if self.state in (DoorState.OPEN, DoorState.OPENING):
            return False
        self.state = DoorState.OPENING
        return True

    def close(self) -> bool:
        """Start the closing sequence (buzzer first).  ``False`` if not open."""
        if self.state is not DoorState.OPEN:
            return False
        self.state = DoorState.WARNING
        self._warning_left = self.warning_time
        return True

    def block(self) -> bool:
        """A passenger is stuck: reopen.  ``False`` if the doors are not closing."""
        if self.state is not DoorState.CLOSING:
            return False
        self.state = DoorState.OPENING
        return True

    def reset_stop(self) -> None:
        """Forget how long the doors were open (called when the train departs)."""
        self.open_duration = 0.0

    # ----------------------------------------------------------------- update
    def update(self, dt: float) -> list[str]:
        """Advance by ``dt`` seconds.

        Returns the names of the things that happened: ``"doors_opened"``,
        ``"doors_closing"`` (the leaves start to move) or ``"doors_closed"``.
        """
        happened: list[str] = []
        if self.state is DoorState.OPENING:
            self.progress = min(1.0, self.progress + dt / self.open_time)
            if self.progress >= 1.0:
                self.state = DoorState.OPEN
                happened.append("doors_opened")
        elif self.state is DoorState.OPEN:
            self.open_duration += dt
        elif self.state is DoorState.WARNING:
            self.open_duration += dt
            self._warning_left -= dt
            if self._warning_left <= 0.0:
                self.state = DoorState.CLOSING
                happened.append("doors_closing")
        elif self.state is DoorState.CLOSING:
            self.progress = max(0.0, self.progress - dt / self.close_time)
            if self.progress <= 0.0:
                self.state = DoorState.CLOSED
                happened.append("doors_closed")
        return happened

    def __repr__(self) -> str:
        return f"<Doors {self.state.value} {self.progress:.0%}>"
