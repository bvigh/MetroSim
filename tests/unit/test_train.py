"""Tests for the train physics."""

import pytest

from metrosim.core.train import Train, TrainSpec
from metrosim.core.units import kmh_to_ms

DT = 1 / 60


@pytest.fixture
def spec():
    return TrainSpec(id="t", name="Test", cars=4, car_length=18.0, doors_per_car=3)


@pytest.fixture
def train(spec):
    return Train(spec)


def drive(train: Train, seconds: float, lever: float | None = None) -> None:
    if lever is not None:
        train.set_lever(lever)
    for _ in range(round(seconds / DT)):
        train.update(DT)


def test_spec_length_and_top_speed(spec):
    assert spec.length == 72.0
    assert spec.max_speed == pytest.approx(kmh_to_ms(80))


def test_door_offsets_are_spread_along_the_train_but_not_in_the_cabs(spec):
    offsets = spec.door_offsets()
    assert len(offsets) == spec.cars * spec.doors_per_car
    assert offsets == sorted(offsets)
    assert offsets[0] > spec.cab_length
    assert offsets[-1] < spec.length - spec.cab_length


def test_door_positions_follow_the_train(train):
    train.position = 500.0
    positions = train.door_positions()
    assert max(positions) < 500.0
    assert min(positions) > train.rear_position


def test_a_standing_train_stays_put(train):
    drive(train, 5.0, lever=0.0)
    assert train.is_stopped and train.position == 0.0
    drive(train, 5.0, lever=-1.0)
    assert train.is_stopped and train.position == 0.0


def test_full_traction_accelerates_but_not_instantly(train):
    train.set_lever(1.0)
    train.update(DT)
    assert 0 < train.acceleration < 0.1, "jerk limit: traction builds up gradually"
    drive(train, 3.0)
    assert train.acceleration == pytest.approx(train.spec.max_acceleration, abs=0.1)
    assert train.is_moving


def test_acceleration_never_exceeds_the_maximum(train):
    train.set_lever(1.0)
    peak = 0.0
    for _ in range(round(20 / DT)):
        train.update(DT)
        peak = max(peak, train.acceleration)
    assert peak <= train.spec.max_acceleration + 1e-6


def test_traction_is_weaker_at_high_speed(train):
    low = train.traction_limit(kmh_to_ms(20))
    high = train.traction_limit(kmh_to_ms(70))
    assert low == train.spec.max_acceleration
    assert high < low * 0.6


def test_top_speed_is_not_exceeded(train):
    drive(train, 180.0, lever=1.0)
    assert train.speed_kmh <= train.spec.max_speed_kmh + 0.5
    assert train.speed_kmh > train.spec.max_speed_kmh - 5


def test_speed_cap_set_by_an_extension(train):
    train.speed_cap = kmh_to_ms(30)
    drive(train, 60.0, lever=1.0)
    assert train.speed_kmh <= 30.5


def test_coasting_slowly_loses_speed(train):
    drive(train, 15.0, lever=1.0)
    before = train.speed
    drive(train, 10.0, lever=0.0)
    assert 0 < train.speed < before
    assert before - train.speed < 1.5, "a metro train rolls a long way"


def test_service_brake_stops_within_the_expected_distance(train):
    drive(train, 25.0, lever=1.0)
    speed = train.speed
    start = train.position
    drive(train, 60.0, lever=-1.0)
    assert train.is_stopped
    distance = train.position - start
    ideal = speed * speed / (2 * train.spec.max_brake)
    assert ideal * 0.9 < distance < ideal * 1.25


def test_braking_distance_estimate_grows_with_speed(train):
    drive(train, 10.0, lever=1.0)
    slow = train.braking_distance()
    drive(train, 10.0, lever=1.0)
    assert train.braking_distance() > slow > 0


def test_speed_is_never_negative(train):
    drive(train, 5.0, lever=1.0)
    for _ in range(round(40 / DT)):
        train.set_lever(-1.0)
        train.update(DT)
        assert train.speed >= 0.0


def test_emergency_brake_is_stronger_and_latches(train):
    drive(train, 20.0, lever=1.0)
    train.apply_emergency_brake()
    train.set_lever(1.0)  # the driver cannot overrule it
    drive(train, 2.0)
    assert train.acceleration < -train.spec.max_brake
    drive(train, 30.0)
    assert train.is_stopped
    assert train.emergency, "stays on while the lever asks for traction"
    drive(train, 0.5, lever=0.0)
    assert not train.emergency, "released once the train stands and the lever is safe"


def test_release_emergency_brake_only_when_stopped(train):
    drive(train, 10.0, lever=1.0)
    train.apply_emergency_brake()
    train.release_emergency_brake()
    assert train.emergency


def test_traction_lock_keeps_the_train_standing(train):
    train.traction_lock = "doors"
    drive(train, 5.0, lever=1.0)
    assert train.is_stopped
    train.traction_lock = ""
    drive(train, 5.0)
    assert train.is_moving


def test_a_gentle_stop_is_recorded_as_gentle(train):
    drive(train, 8.0, lever=1.0)
    drive(train, 60.0, lever=-0.2)
    gentle = train.last_stop_deceleration
    drive(train, 8.0, lever=1.0)
    drive(train, 60.0, lever=-1.0)
    harsh = train.last_stop_deceleration
    assert train.is_stopped
    assert gentle < 0.5 < harsh


@pytest.mark.parametrize(
    ("lever", "label"),
    [(0.0, "N"), (1.0, "T4"), (0.5, "T2"), (0.05, "T1"), (-1.0, "B5"), (-0.4, "B2")],
)
def test_notch_labels(train, lever, label):
    train.set_lever(lever)
    assert train.notch == label


def test_notch_shows_emergency(train):
    train.apply_emergency_brake()
    assert train.notch == "EB"


def test_lever_is_clamped(train):
    train.set_lever(5)
    assert train.lever == 1.0
    train.set_lever(-5)
    assert train.lever == -1.0


def test_odometer_counts_distance(train):
    drive(train, 10.0, lever=1.0)
    assert train.odometer == pytest.approx(train.position)
    assert train.odometer > 20
