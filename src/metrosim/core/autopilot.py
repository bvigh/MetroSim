"""A computer driver.

It is used for three things:

* to work out a timetable that is possible to keep (``schedule.py``),
* to drive whole lines in the automated tests,
* for the demo mode (``metrosim --autopilot``).

The idea is the classic *braking curve*: at every moment, work out the highest
speed from which the train can still slow down in time for everything ahead
(the stop marker, a lower speed limit, a red signal), and steer towards it.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .line import Line, Station
from .train import Train
from .units import clamp, kmh_to_ms

if TYPE_CHECKING:  # pragma: no cover
    from .sim import Simulation


#: Below this speed (m/s) the final approach to a stop is extra gentle ...
SOFT_SPEED = 1.6
#: ... with this deceleration (m/s²), so that the train comes to rest softly.
SOFT_BRAKE = 0.4
#: It aims this far before the stop marker (metres) to allow for reaction time.
AIM_SHORT = 0.15


class Autopilot:
    """Chooses a lever position for a train on a line."""

    def __init__(
        self,
        line: Line,
        train: Train,
        *,
        plan_brake: float = 0.72,
        traction: float = 0.8,
        margin_kmh: float = 3.0,
    ) -> None:
        self.line = line
        self.train = train
        #: The deceleration the braking curve is planned with, m/s².
        self.plan_brake = plan_brake
        #: The most traction it uses (1.0 = full).
        self.traction = traction
        #: It cruises this much below the speed limit.
        self.margin = kmh_to_ms(margin_kmh)

    def _curve(self, distance: float, end_speed: float = 0.0) -> float:
        """Highest speed now that still allows ``end_speed`` after ``distance`` metres."""
        return math.sqrt(end_speed * end_speed + 2.0 * self.plan_brake * max(0.0, distance))

    def _stop_curve(self, distance: float) -> tuple[float, float]:
        """Like :meth:`_curve` for a full stop, with a soft landing at the end.

        Returns ``(speed, planned deceleration)``.
        """
        distance = max(0.0, distance)
        soft_distance = SOFT_SPEED * SOFT_SPEED / (2.0 * SOFT_BRAKE)
        if distance <= soft_distance:
            return math.sqrt(2.0 * SOFT_BRAKE * distance), SOFT_BRAKE
        return self._curve(distance - soft_distance, SOFT_SPEED), self.plan_brake

    def plan(self, stop_position: float | None) -> tuple[float, float]:
        """The speed the train should have right now, and how hard the plan brakes.

        Returns ``(target speed in m/s, planned deceleration in m/s²)``.  The
        deceleration is 0 while the train may simply cruise at the speed limit.
        """
        x = self.train.position
        cruise = max(0.0, self.line.speed_limit_at(x) - self.margin)
        options: list[tuple[float, float]] = [(cruise, 0.0)]
        if stop_position is not None:
            options.append(self._stop_curve(stop_position - AIM_SHORT - x))
        for edge, limit_kmh in self.line.limit_changes_ahead(x, 800.0):
            limit = max(0.0, kmh_to_ms(limit_kmh) - self.margin)
            if limit < cruise:
                options.append((self._curve(edge - 5.0 - x, limit), self.plan_brake))
        for signal in self.line.signals:
            if signal.is_red and x < signal.position <= x + 800.0:
                options.append(self._stop_curve(signal.position - 6.0 - x))
        return min(options, key=lambda option: option[0])

    def target_speed(self, stop_position: float | None) -> float:
        """The speed (m/s) the train should have right now."""
        return self.plan(stop_position)[0]

    def lever(self, stop_position: float | None) -> float:
        """Lever position (-1 .. +1) for this moment."""
        train = self.train
        if stop_position is not None and stop_position - train.position <= 0.1:
            return -0.5  # arrived: hold the train gently
        target, planned = self.plan(stop_position)
        error = target - train.speed
        if planned > 0.0:
            # On a braking curve: brake as planned, a bit more or less to stay on it.
            feed_forward = planned / train.spec.max_brake
            return clamp(error * 0.9 - feed_forward, -1.0, self.traction)
        # Free track: simply steer towards the cruising speed.
        if error > 0.15:
            return clamp(error * 0.5, 0.12, self.traction)
        if error > -0.3:
            return 0.0
        return -clamp(-error * 0.5, 0.0, 0.6)


def reference_run_time(line: Line, start: Station, end: Station, dt: float = 0.05) -> float:
    """How long the reference driver needs from ``start`` to ``end``, in seconds."""
    train = Train(line.train, position=start.position)
    pilot = Autopilot(line, train)
    time = 0.0
    while time < 1800.0:
        train.set_lever(pilot.lever(end.position))
        train.update(dt)
        time += dt
        if train.is_stopped and end.position - train.position < 1.0 and time > 2.0:
            break
    return time


class AutoDriver:
    """Drives a whole :class:`~metrosim.core.sim.Simulation`, doors included."""

    def __init__(self, sim: Simulation) -> None:
        self.sim = sim
        self.pilot = Autopilot(sim.line, sim.train)
        #: Index of a station where it should stop but leave the doors shut.
        self.keep_doors_closed_at: int | None = None

    def update(self, dt: float) -> None:
        """Decide what to do.  Call this right before ``sim.update(dt)``."""
        sim = self.sim
        if sim.finished or not sim.driver.in_cab:
            return
        station = sim.at_station
        if station is not None and sim.train.is_stopped:
            served = station.index in sim.served
            express = sim.express_stations > 0 and station is not sim.line.terminus
            if not served and not express:
                if sim.doors.is_closed and station.index != self.keep_doors_closed_at:
                    sim.press("doors_open")
                sim.controls.lever = -0.5
                return
            if served:
                if sim.doors.is_open and not sim.doors.is_closing and sim.ready_to_depart:
                    sim.press("doors_close")
                if not sim.doors.is_closed:
                    sim.controls.lever = -0.5
                    return
        target = sim.next_stop
        stop_position = None
        if target is not None and not (sim.express_stations > 0 and not target.is_terminus):
            stop_position = target.position
        sim.controls.lever = self.pilot.lever(stop_position)
