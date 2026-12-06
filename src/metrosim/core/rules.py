"""The rules of good driving: when points are given and taken away.

All the numbers are collected at the top of this file so they are easy to
find and to tune.  The rules listen to the simulation's events and look at
the train a few times per second.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .events import Event
from .units import format_delta

if TYPE_CHECKING:  # pragma: no cover
    from .sim import Simulation

# --- stopping -------------------------------------------------------------
#: (largest distance from the stop marker in metres, points, text)
STOP_BANDS = (
    (0.5, 100, "Perfect stop"),
    (1.5, 70, "Good stop"),
    (3.0, 40, "Okay stop"),
    (float("inf"), 15, "Sloppy stop"),
)
SMOOTH_STOP_DECELERATION = 0.7  # m/s² at the moment the train comes to rest
SMOOTH_STOP_POINTS = 10
MISSED_STATION_PENALTY = 150

# --- punctuality ----------------------------------------------------------
ON_TIME_WINDOW = 10.0  # seconds late that still count as "on time"
ON_TIME_POINTS = 50
SLIGHTLY_LATE_WINDOW = 30.0
SLIGHTLY_LATE_POINTS = 25
VERY_LATE_WINDOW = 60.0
VERY_LATE_PENALTY = 20
EARLY_DEPARTURE_TOLERANCE = 8.0  # seconds
EARLY_DEPARTURE_PENALTY = 30

# --- doors ----------------------------------------------------------------
SHORT_DWELL_PENALTY = 40
LEFT_BEHIND_PENALTY = 5  # per passenger
LEFT_BEHIND_MAX = 30
DOORS_BLOCKED_PENALTY = 15

# --- speed ----------------------------------------------------------------
OVERSPEED_TOLERANCE = 3.0  # km/h over the limit that is forgiven
OVERSPEED_PER_SECOND = 3.0  # points per second above the tolerance
OVERSPEED_TRIP = 15.0  # km/h over the limit at which the train brakes itself
OVERSPEED_TRIP_PENALTY = 50

# --- comfort --------------------------------------------------------------
HARSH_TIME = 0.4  # seconds above the comfort limit before passengers complain
HARSH_PENALTY = 10
EMERGENCY_BRAKE_PENALTY = 20

# --- safety ---------------------------------------------------------------
RED_SIGNAL_PENALTY = 100
COLLISION_PENALTY = 200

#: The points a flawless stop at one station is worth.
POINTS_PER_STATION = STOP_BANDS[0][1] + ON_TIME_POINTS + SMOOTH_STOP_POINTS


class Rules:
    """Watches the simulation and hands out points."""

    def __init__(self, sim: Simulation) -> None:
        self.sim = sim
        self._arrived: set[int] = set()
        self._overspeeding = False
        self._overspeed_points = 0.0
        self._overspeed_peak = 0.0
        self._overspeed_limit = 0.0
        self._harsh_brake_time = 0.0
        self._harsh_brake_flagged = False
        self._harsh_accel_time = 0.0
        self._harsh_accel_flagged = False

        subscribe = sim.events.subscribe
        subscribe("station_arrived", self._on_station_arrived, owner=self)
        subscribe("doors_opened", self._on_doors_opened, owner=self)
        subscribe("train_departed", self._on_train_departed, owner=self)
        subscribe("doors_blocked", self._on_doors_blocked, owner=self)
        subscribe("station_missed", self._on_station_missed, owner=self)
        subscribe("signal_passed_at_danger", self._on_red_signal, owner=self)
        subscribe("collision", self._on_collision, owner=self)
        subscribe("emergency_brake", self._on_emergency_brake, owner=self)

    # ------------------------------------------------------------ event rules
    def _on_station_arrived(self, event: Event) -> None:
        score = self.sim.score
        station = event.station
        self._arrived.add(station.index)
        delay = event.delay
        if delay <= ON_TIME_WINDOW:
            score.add(ON_TIME_POINTS, "On time", "punctuality", station.name)
        elif delay <= SLIGHTLY_LATE_WINDOW:
            score.add(
                SLIGHTLY_LATE_POINTS,
                f"Slightly late ({format_delta(delay)})",
                "punctuality",
                station.name,
            )
        elif delay <= VERY_LATE_WINDOW:
            score.add(0, f"Late ({format_delta(delay)})", "punctuality", station.name)
        else:
            score.add(
                -VERY_LATE_PENALTY,
                f"Very late ({format_delta(delay)})",
                "punctuality",
                station.name,
            )
        if self.sim.train.last_stop_deceleration <= SMOOTH_STOP_DECELERATION:
            score.add(SMOOTH_STOP_POINTS, "Smooth stop", "comfort", station.name)

    def _on_doors_opened(self, event: Event) -> None:
        station = event.station
        if not event.first_time or station.index not in self._arrived:
            return  # the first station of the trip is not a "stop"
        score = self.sim.score
        score.possible += POINTS_PER_STATION
        error = abs(event.stop_error)
        for limit, points, text in STOP_BANDS:
            if error <= limit:
                score.add(points, f"{text} ({event.stop_error:+.1f} m)", "stopping", station.name)
                break

    def _on_train_departed(self, event: Event) -> None:
        score = self.sim.score
        station = event.station
        if event.open_duration < station.min_dwell - 0.05:
            score.penalty(
                SHORT_DWELL_PENALTY,
                f"Doors open only {event.open_duration:.0f} s (minimum {station.min_dwell:.0f} s)",
                "doors",
            )
        if event.left_behind > 0:
            score.penalty(
                min(LEFT_BEHIND_MAX, LEFT_BEHIND_PENALTY * event.left_behind),
                f"Left {event.left_behind} passenger(s) behind",
                "doors",
            )
        if event.delay < -EARLY_DEPARTURE_TOLERANCE:
            score.penalty(
                EARLY_DEPARTURE_PENALTY,
                f"Left {format_delta(event.delay)[1:]} early",
                "punctuality",
            )

    def _on_doors_blocked(self, event: Event) -> None:
        self.sim.score.penalty(DOORS_BLOCKED_PENALTY, "A passenger got stuck in the doors", "doors")

    def _on_station_missed(self, event: Event) -> None:
        self.sim.score.possible += POINTS_PER_STATION
        self.sim.score.penalty(MISSED_STATION_PENALTY, f"Missed {event.station.name}", "stopping")

    def _on_red_signal(self, event: Event) -> None:
        self.sim.score.mute("comfort", 15.0)
        self.sim.score.add(-RED_SIGNAL_PENALTY, "Passed a red signal", "signals")

    def _on_collision(self, event: Event) -> None:
        self.sim.score.add(-COLLISION_PENALTY, f"Crashed into {event.what}", "signals")

    def _on_emergency_brake(self, event: Event) -> None:
        if event.by == "driver" and event.speed_kmh > 5.0:
            self.sim.score.penalty(EMERGENCY_BRAKE_PENALTY, "Emergency brake", "comfort")
            self.sim.score.mute("comfort", 8.0)

    # -------------------------------------------------------- continuous rules
    def update(self, dt: float) -> None:
        self._check_speed(dt)
        self._check_comfort(dt)

    def _check_speed(self, dt: float) -> None:
        sim = self.sim
        train = sim.train
        limit = sim.line.speed_limit_kmh_at(train.position)
        over = train.speed_kmh - limit
        if over > OVERSPEED_TOLERANCE:
            if not self._overspeeding:
                self._overspeeding = True
                self._overspeed_points = 0.0
                self._overspeed_peak = 0.0
                self._overspeed_limit = limit
                sim.events.emit("overspeed", speed_kmh=train.speed_kmh, limit_kmh=limit)
            self._overspeed_points += OVERSPEED_PER_SECOND * dt * (2.0 if over > 10.0 else 1.0)
            self._overspeed_peak = max(self._overspeed_peak, train.speed_kmh)
            if over > OVERSPEED_TRIP and not train.emergency:
                train.apply_emergency_brake()
                sim.score.mute("comfort", 15.0)
                sim.score.add(
                    -OVERSPEED_TRIP_PENALTY, "Automatic emergency stop: far too fast", "speed"
                )
                sim.events.emit(
                    "emergency_brake", by="overspeed", speed_kmh=train.speed_kmh, limit_kmh=limit
                )
        elif self._overspeeding and over <= 0.0:
            self._overspeeding = False
            sim.score.penalty(
                max(1.0, self._overspeed_points),
                f"Speeding ({self._overspeed_peak:.0f} km/h in a {self._overspeed_limit:.0f} zone)",
                "speed",
            )
            sim.events.emit("overspeed_ended", peak_kmh=self._overspeed_peak)

    def _check_comfort(self, dt: float) -> None:
        sim = self.sim
        train = sim.train
        spec = train.spec
        acceleration = train.acceleration

        if acceleration < -(spec.comfort_brake + 0.03):
            self._harsh_brake_time += dt
            if self._harsh_brake_time >= HARSH_TIME and not self._harsh_brake_flagged:
                self._harsh_brake_flagged = True
                if not sim.score.is_muted("comfort"):
                    sim.score.penalty(HARSH_PENALTY, "Harsh braking", "comfort")
                sim.events.emit("harsh_braking", deceleration=-acceleration)
        elif acceleration > -(spec.comfort_brake - 0.15):
            self._harsh_brake_time = 0.0
            self._harsh_brake_flagged = False

        if acceleration > spec.comfort_acceleration + 0.03:
            self._harsh_accel_time += dt
            if self._harsh_accel_time >= HARSH_TIME and not self._harsh_accel_flagged:
                self._harsh_accel_flagged = True
                if not sim.score.is_muted("comfort"):
                    sim.score.penalty(HARSH_PENALTY, "Harsh acceleration", "comfort")
                sim.events.emit("harsh_acceleration", acceleration=acceleration)
        elif acceleration < spec.comfort_acceleration - 0.15:
            self._harsh_accel_time = 0.0
            self._harsh_accel_flagged = False
