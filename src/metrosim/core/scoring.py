"""Keeping score.

The :class:`ScoreBoard` is just a list of entries ("+100 Perfect stop").
*When* points are given is decided by ``rules.py`` - and by your extensions,
which can simply call ``game.score.add(50, "Fed the cat")``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .events import EventBus

CATEGORIES = (
    "stopping",
    "punctuality",
    "doors",
    "speed",
    "comfort",
    "signals",
    "scenario",
    "other",
)

#: (minimum share of the possible points, grade, stars)
GRADES = (
    (0.90, "A", 5),
    (0.75, "B", 4),
    (0.60, "C", 3),
    (0.40, "D", 2),
    (0.20, "E", 1),
    (float("-inf"), "F", 0),
)


@dataclass
class ScoreEntry:
    """One line of the score sheet."""

    points: int
    reason: str
    category: str = "other"
    time: float = 0.0
    station: str = ""


class ScoreBoard:
    """The player's score.

    ``total``
        The current number of points.
    ``entries``
        Every single reward and penalty, oldest first.
    """

    def __init__(
        self, events: EventBus | None = None, clock: Callable[[], float] | None = None
    ) -> None:
        self.entries: list[ScoreEntry] = []
        self.total = 0
        #: The points a flawless driver could have collected so far.
        self.possible = 0
        self._events = events
        self._clock = clock or (lambda: 0.0)
        self._muted_until: dict[str, float] = {}

    def add(
        self, points: float, reason: str, category: str = "other", station: str = ""
    ) -> ScoreEntry:
        """Give (or, with a negative number, take away) points.

        ::

            game.score.add(50, "Fed the cat")
            game.score.add(-20, "Stepped on the cat's tail")
        """
        entry = ScoreEntry(int(round(points)), reason, category, self._clock(), station)
        self.entries.append(entry)
        self.total += entry.points
        if self._events is not None:
            self._events.emit(
                "score_changed",
                points=entry.points,
                reason=reason,
                category=category,
                total=self.total,
            )
        return entry

    def penalty(self, points: float, reason: str, category: str = "other") -> ScoreEntry | None:
        """Take away ``points`` (a positive number) unless the category is muted."""
        if self.is_muted(category):
            return None
        return self.add(-abs(points), reason, category)

    # ------------------------------------------------------------------ mute
    def mute(self, category: str, seconds: float) -> None:
        """Give no penalties of one category for a while.

        A scenario that *asks* the player to brake hard can call
        ``game.score.mute("comfort", 20)`` so they are not punished for it.
        """
        self._muted_until[category] = max(
            self._muted_until.get(category, 0.0), self._clock() + seconds
        )

    def is_muted(self, category: str) -> bool:
        return self._clock() < self._muted_until.get(category, float("-inf"))

    # --------------------------------------------------------------- summary
    def by_category(self) -> dict[str, int]:
        """Points per category, e.g. ``{"stopping": 340, "speed": -12}``."""
        totals: dict[str, int] = {}
        for entry in self.entries:
            totals[entry.category] = totals.get(entry.category, 0) + entry.points
        return totals

    @property
    def ratio(self) -> float:
        """Share of the possible points that were actually collected."""
        if self.possible <= 0:
            return 0.0
        return self.total / self.possible

    @property
    def grade(self) -> str:
        """A school grade from ``"A"`` (great) to ``"F"``."""
        return self._grade()[1]

    @property
    def stars(self) -> int:
        """0 to 5 stars."""
        return self._grade()[2]

    def _grade(self) -> tuple[float, str, int]:
        ratio = self.ratio
        for entry in GRADES:
            if ratio >= entry[0]:
                return entry
        return GRADES[-1]

    def recent(self, count: int = 5) -> list[ScoreEntry]:
        """The latest ``count`` entries, newest last."""
        return self.entries[-count:]

    def __repr__(self) -> str:
        return f"<ScoreBoard {self.total} points, {len(self.entries)} entries>"
