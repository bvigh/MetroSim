"""The timetable: when the train should arrive at and leave every station.

There is no hand-written timetable.  Instead a simulated "reference driver"
(see ``autopilot.py``) drives every stretch once, and the timetable allows a
little more time than that.  This way every line - including the ones you
make yourself - gets a timetable that is possible to keep.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .line import Line, Station

#: The timetable allows this much more time than the reference driver needs.
SLACK = 1.12
#: Seconds between the start of the game and the first scheduled departure.
FIRST_DEPARTURE = 35.0


@dataclass
class StopTime:
    """Scheduled times for one station, in seconds after the start of the run."""

    station: Station
    arrival: float
    departure: float


class Timetable:
    """Scheduled arrival and departure times for every station of a line."""

    def __init__(self, stops: list[StopTime]) -> None:
        self.stops = stops
        #: Extra time granted by the control centre (after an incident), seconds.
        self.offset = 0.0

    def arrival(self, index: int) -> float:
        """Scheduled arrival at station number ``index`` (seconds after the start)."""
        return self.stops[index].arrival + self.offset

    def departure(self, index: int) -> float:
        """Scheduled departure from station number ``index``."""
        return self.stops[index].departure + self.offset

    def shift(self, seconds: float) -> None:
        """Move all remaining times ``seconds`` later (the dispatcher is kind)."""
        self.offset += seconds

    @property
    def duration(self) -> float:
        """Scheduled length of the whole trip in seconds."""
        return self.stops[-1].arrival

    def __repr__(self) -> str:
        return f"<Timetable {len(self.stops)} stops, {self.duration / 60:.1f} min>"


def build_timetable(line: Line, slack: float = SLACK) -> Timetable:
    """Create the timetable of ``line`` from reference runs."""
    from .autopilot import reference_run_time  # imported here to avoid a cycle

    stops: list[StopTime] = []
    time = 0.0
    for index, station in enumerate(line.stations):
        if index == 0:
            arrival = 0.0
            departure = FIRST_DEPARTURE
        else:
            previous = line.stations[index - 1]
            run = reference_run_time(line, previous, station)
            arrival = time + math.ceil(run * slack / 5.0) * 5.0
            departure = arrival + station.dwell
        stops.append(StopTime(station, arrival, departure))
        time = departure
    return Timetable(stops)
