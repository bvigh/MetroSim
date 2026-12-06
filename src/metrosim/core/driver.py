"""The driver - that is you.

Most of the time the driver sits in the cab.  When the train stands still the
driver can step out and walk along the platform (or the tunnel) to deal with
whatever an extension has put there.
"""

from __future__ import annotations

from typing import Any

from .stage import Bubble, _position_of


class Driver:
    """The player's character.

    ``in_cab``
        ``True`` while sitting at the controls.
    ``x``
        Position along the line in metres (follows the cab while driving).
    ``item``
        What the driver carries, e.g. ``"fire extinguisher"`` (or ``None``).
    ``using``
        ``True`` while the action button is held down.
    """

    def __init__(self) -> None:
        self.in_cab = True
        self.x = 0.0
        self.facing = 1
        self.walk_speed = 3.2
        #: Walking right now?  (Used for the animation.)
        self.moving = False
        self.item: str | None = None
        self.using = False
        self.bubble: Bubble | None = None

    @property
    def is_outside(self) -> bool:
        """``True`` while walking around outside the cab."""
        return not self.in_cab

    def give(self, item: str) -> None:
        """Hand the driver something to carry."""
        self.item = item

    def take_item(self) -> str | None:
        """Take away whatever the driver carries and return its name."""
        item, self.item = self.item, None
        return item

    def has(self, item: str) -> bool:
        """Does the driver carry ``item``?"""
        return self.item == item

    def say(self, text: str, duration: float | None = None, style: str = "speech") -> Bubble:
        """Show a speech bubble above the driver (or the cab)."""
        self.bubble = Bubble(text, duration, style)
        return self.bubble

    def distance_to(self, other: Any) -> float:
        """Distance in metres to an actor, a station or a position."""
        return abs(self.x - _position_of(other))

    def is_near(self, other: Any, distance: float = 2.0) -> bool:
        """Is the driver outside the cab and within ``distance`` metres of ``other``?"""
        return self.is_outside and self.distance_to(other) <= distance

    def update(self, dt: float) -> None:
        if self.bubble is not None:
            self.bubble.age += dt
            if self.bubble.expired:
                self.bubble = None

    def __repr__(self) -> str:
        where = "in the cab" if self.in_cab else f"outside at {self.x:.1f} m"
        carrying = f", carrying {self.item}" if self.item else ""
        return f"<Driver {where}{carrying}>"
