"""The train: a small physics model of a metro train on a one-dimensional track.

The model is simple on purpose, but it has the properties that make driving
interesting:

* the lever does not change the acceleration instantly (there is *jerk*);
* traction gets weaker at high speed (constant power above the base speed);
* there is rolling resistance and air drag, so a coasting train slows down;
* full traction and full brake are stronger than what passengers find
  comfortable, so a good driver uses them carefully.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .units import approach, clamp, kmh_to_ms, ms_to_kmh

GRAVITY = 9.81

#: Below this speed (m/s) the train counts as standing still.
STOP_EPSILON = 0.01


@dataclass(frozen=True)
class TrainSpec:
    """Static description of a type of train: its size and its performance."""

    id: str
    name: str
    cars: int = 5
    car_length: float = 18.0
    #: Length of the driver's cab at each end of the train (no doors there).
    cab_length: float = 2.4
    doors_per_car: int = 4
    capacity: int = 800
    max_speed_kmh: float = 80.0
    #: Acceleration at full traction and low speed, m/s².
    max_acceleration: float = 1.2
    #: Deceleration at full service brake, m/s².
    max_brake: float = 1.3
    #: Deceleration of the emergency brake, m/s².
    emergency_brake: float = 2.0
    #: Above this speed traction falls off (constant power).
    base_speed_kmh: float = 36.0
    #: How fast traction/brake effort builds up, m/s³.
    jerk: float = 1.1
    #: Passengers start complaining above these values, m/s².
    comfort_acceleration: float = 1.05
    comfort_brake: float = 1.1
    rolling_resistance: float = 0.025
    drag: float = 0.00006
    #: Number of lever steps when driving with the keyboard.
    traction_notches: int = 4
    brake_notches: int = 5
    #: Free-form hints for the renderer (colours, shape).  Not used by physics.
    style: dict = field(default_factory=dict, compare=False)

    @property
    def length(self) -> float:
        """Total length of the train in metres."""
        return self.cars * self.car_length

    @property
    def max_speed(self) -> float:
        """Top speed in m/s."""
        return kmh_to_ms(self.max_speed_kmh)

    def door_offsets(self) -> list[float]:
        """Distance from the front of the train to the centre of every door.

        Doors are spread evenly along each car; the first and the last car
        lose a little room to the driver's cab.
        """
        offsets: list[float] = []
        for car in range(self.cars):
            start = car * self.car_length
            end = start + self.car_length
            if car == 0:
                start += self.cab_length
            if car == self.cars - 1:
                end -= self.cab_length
            usable = end - start
            for door in range(self.doors_per_car):
                offsets.append(start + usable * (door + 0.5) / self.doors_per_car)
        return offsets


class Train:
    """The moving train.

    The most useful attributes for extensions:

    ``speed_kmh``
        Current speed in km/h.
    ``position``
        Where the *front* of the train is, in metres from the start of the line.
    ``is_stopped``
        ``True`` when the train stands still.
    ``acceleration``
        Current acceleration in m/s² (negative while braking).
    ``lever``
        Position of the driver's lever: ``+1`` full traction, ``0`` coasting,
        ``-1`` full service brake.
    ``passengers``
        How many passengers are on board.
    """

    def __init__(self, spec: TrainSpec, position: float = 0.0) -> None:
        self.spec = spec
        self.position = position
        self.speed = 0.0
        self.acceleration = 0.0
        self.lever = 0.0
        self.emergency = False
        #: Why traction is blocked ("" when it is not): "doors", "driver", ...
        self.traction_lock = ""
        #: Number of passengers on board (kept up to date by the simulation).
        self.passengers = 0
        #: Total distance driven, in metres.
        self.odometer = 0.0
        #: How hard the train was braking at the moment it last stopped, m/s².
        self.last_stop_deceleration = 0.0
        #: Top speed set by an extension (m/s), or ``None`` for no extra limit.
        self.speed_cap: float | None = None
        self._effort = 0.0  # jerk-limited commanded acceleration, m/s²

    # ------------------------------------------------------------------ views
    @property
    def speed_kmh(self) -> float:
        """Current speed in km/h."""
        return ms_to_kmh(self.speed)

    @property
    def is_stopped(self) -> bool:
        """``True`` when the train stands still."""
        return self.speed <= STOP_EPSILON

    @property
    def is_moving(self) -> bool:
        """``True`` when the train is rolling."""
        return not self.is_stopped

    @property
    def rear_position(self) -> float:
        """Where the *rear* of the train is, in metres."""
        return self.position - self.spec.length

    @property
    def length(self) -> float:
        """Length of the train in metres."""
        return self.spec.length

    @property
    def capacity(self) -> int:
        """How many passengers fit on the train."""
        return self.spec.capacity

    @property
    def is_full(self) -> bool:
        """``True`` when no more passengers fit."""
        return self.passengers >= self.spec.capacity

    @property
    def effort(self) -> float:
        """The traction (positive) or brake (negative) effort right now, m/s²."""
        return self._effort

    def door_positions(self) -> list[float]:
        """Positions along the line (metres) of every door centre."""
        return [self.position - offset for offset in self.spec.door_offsets()]

    def braking_distance(self, deceleration: float | None = None) -> float:
        """Distance needed to stop from the current speed, in metres."""
        rate = deceleration or self.spec.comfort_brake
        return self.speed * self.speed / (2.0 * rate)

    # --------------------------------------------------------------- controls
    def set_lever(self, value: float) -> None:
        """Move the lever: ``+1`` full traction ... ``-1`` full service brake."""
        self.lever = clamp(value, -1.0, 1.0)

    def apply_emergency_brake(self) -> None:
        """Slam on the emergency brake.  It stays on until the train stops."""
        self.emergency = True

    def release_emergency_brake(self) -> None:
        """Release the emergency brake (only works when standing still)."""
        if self.is_stopped:
            self.emergency = False

    # ---------------------------------------------------------------- physics
    def traction_limit(self, speed: float | None = None) -> float:
        """Best possible acceleration at ``speed`` (m/s), in m/s²."""
        spec = self.spec
        v = self.speed if speed is None else speed
        cap = spec.max_speed if self.speed_cap is None else min(spec.max_speed, self.speed_cap)
        if v >= cap:
            return 0.0
        base = kmh_to_ms(spec.base_speed_kmh)
        if v <= base:
            return spec.max_acceleration
        return spec.max_acceleration * base / v

    def update(self, dt: float, gradient: float = 0.0) -> None:
        """Advance the train by ``dt`` seconds.

        ``gradient`` is the slope of the track (0.01 = 1 % uphill).
        """
        spec = self.spec
        v = self.speed

        # 1. What does the driver ask for?
        if self.emergency:
            target = -spec.emergency_brake
            rate = spec.jerk * 4.0
        elif self.lever > 0.0 and not self.traction_lock:
            target = self.lever * self.traction_limit(v)
            rate = spec.jerk
        elif self.lever < 0.0:
            target = self.lever * spec.max_brake
            rate = spec.jerk * 1.6
        else:
            target = 0.0
            rate = spec.jerk * 1.6
        # 2. The effort follows the request, but not instantly (jerk limit).
        self._effort = approach(self._effort, target, rate * dt)

        # 3. Forces that always act on a rolling train.
        resistance = 0.0
        if v > STOP_EPSILON:
            resistance = spec.rolling_resistance + spec.drag * v * v
        acceleration = self._effort - resistance - GRAVITY * gradient

        # 4. Integrate.
        new_v = v + acceleration * dt
        if new_v <= STOP_EPSILON and (self._effort <= 0.0 or v <= STOP_EPSILON):
            # Brakes (or friction) bring the train to a halt and hold it there.
            if v > STOP_EPSILON:
                self.last_stop_deceleration = max(0.0, -acceleration)
            new_v = 0.0
            if self._effort > 0.0 and acceleration > 0.0:
                new_v = max(0.0, v + acceleration * dt)
        new_v = max(0.0, new_v)

        travelled = (v + new_v) * 0.5 * dt
        self.position += travelled
        self.odometer += travelled
        self.acceleration = (new_v - v) / dt if dt > 0 else 0.0
        self.speed = new_v
        # The emergency brake is released automatically once the train stands
        # still and the lever is in a safe position.
        if self.emergency and self.is_stopped and self.lever <= 0.0:
            self.emergency = False

    # ---------------------------------------------------------------- display
    @property
    def notch(self) -> str:
        """Lever position as a short label: ``T3``, ``N``, ``B2`` or ``EB``."""
        if self.emergency:
            return "EB"
        if self.lever > 0.02:
            return f"T{max(1, round(self.lever * self.spec.traction_notches))}"
        if self.lever < -0.02:
            return f"B{max(1, round(-self.lever * self.spec.brake_notches))}"
        return "N"

    def __repr__(self) -> str:
        return (
            f"<Train {self.spec.name} at {self.position:.1f} m, "
            f"{self.speed_kmh:.1f} km/h, lever {self.notch}>"
        )
