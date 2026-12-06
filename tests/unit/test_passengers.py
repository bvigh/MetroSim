"""Tests for passengers getting on and off."""

import random

import pytest

from metrosim.core.doors import Doors
from metrosim.core.passengers import Passenger, PassengerManager
from metrosim.core.train import Train
from metrosim.testing import make_line

DT = 1 / 30


@pytest.fixture
def setup():
    line = make_line(stations=3)
    train = Train(line.train, position=line.origin.position)
    manager = PassengerManager(train, random.Random(3))
    doors = Doors()
    return line, train, manager, doors


def advance(manager: PassengerManager, doors: Doors, seconds: float) -> list[str]:
    notes = []
    for _ in range(round(seconds / DT)):
        for name in doors.update(DT):
            if name == "doors_closing":
                manager.doors_shutting()
            elif name == "doors_closed":
                manager.doors_closed()
        notes.extend(manager.update(DT, doors))
    return notes


def open_doors(manager, doors, station, is_last=False):
    doors.open()
    advance(manager, doors, doors.open_time + 0.1)
    manager.begin_exchange(station, is_last=is_last)


def test_waiting_passengers_stand_on_the_platform(setup):
    line, train, manager, _doors = setup
    station = line.origin
    manager.prepare(station)
    people = manager.at_station(station)
    assert people, "somebody should be waiting"
    for person in people:
        assert station.platform_start < person.x < station.platform_end
        assert person.state == "waiting" and person.wants_to_board
        assert 0.0 <= person.depth <= 1.0


def test_prepare_twice_does_not_double_the_crowd(setup):
    line, _train, manager, _doors = setup
    manager.prepare(line.origin)
    count = len(manager.people)
    manager.prepare(line.origin)
    assert len(manager.people) == count


def test_popular_stations_are_busier(setup):
    line, train, _manager, _doors = setup
    quiet = PassengerManager(train, random.Random(1), demand=0.3)
    busy = PassengerManager(train, random.Random(1), demand=3.0)
    quiet.prepare(line.origin)
    busy.prepare(line.origin)
    assert len(busy.people) > len(quiet.people)


def test_everybody_boards_when_given_time(setup):
    line, train, manager, doors = setup
    station = line.origin
    manager.prepare(station)
    waiting = len(manager.people)
    open_doors(manager, doors, station)
    assert manager.waiting == waiting and not manager.boarding_done
    notes = advance(manager, doors, 30.0)
    late = sum(1 for person in manager.people if person.late)
    assert "boarding_finished" in notes
    assert train.passengers >= waiting
    assert manager.boarded == train.passengers
    assert manager.left_waiting == 0
    assert manager.waiting <= late


def test_people_get_off_too(setup):
    line, train, manager, doors = setup
    train.passengers = 40
    station = line.stations[1]
    train.position = station.position
    manager.prepare(station)
    open_doors(manager, doors, station)
    advance(manager, doors, 30.0)
    assert manager.alighted > 0
    assert train.passengers == 40 - manager.alighted + manager.boarded


def test_everybody_leaves_at_the_last_station(setup):
    line, train, manager, doors = setup
    train.passengers = 25
    station = line.terminus
    train.position = station.position
    manager.prepare(station, is_last=True)
    open_doors(manager, doors, station, is_last=True)
    advance(manager, doors, 40.0)
    assert train.passengers == 0
    assert manager.alighted == 25 and manager.boarded == 0
    assert manager.boarding_done


def test_a_full_train_takes_nobody(setup):
    line, train, manager, doors = setup
    train.passengers = train.capacity
    station = line.origin
    manager.prepare(station)
    doors.open()
    advance(manager, doors, 2.0)
    manager.begin_exchange(station)
    manager._alight_queue = dict.fromkeys(manager._alight_queue, 0)  # nobody gets off
    advance(manager, doors, 10.0)
    assert train.passengers == train.capacity
    assert manager.boarded == 0


def test_far_away_passengers_give_up_when_the_buzzer_sounds(setup):
    line, train, manager, doors = setup
    station = line.origin
    open_doors(manager, doors, station)
    door_x = min(train.door_positions())  # the last door of the train
    far = manager.add_person(station, door_x - 12.0)
    near = manager.add_person(station, door_x - 2.0)
    assert far.state == near.state == "to_door"
    doors.close()
    manager.begin_closing()
    assert far.state == "waiting" and far.mood == "angry"
    assert near.state == "to_door" and near.rushing
    assert manager.left_behind == 1


def test_squeezing_in_blocks_the_doors(setup):
    line, train, manager, doors = setup
    manager.rng = random.Random(0)
    station = line.origin
    open_doors(manager, doors, station)
    # Close enough to hurry, too far to make it before the leaves start to move.
    door_x = min(train.door_positions())
    manager.add_person(station, door_x - 5.5, depth=0.5)
    doors.close()
    manager.begin_closing()

    class AlwaysSqueeze(random.Random):
        def random(self):
            return 0.0

    manager.rng = AlwaysSqueeze(0)
    notes = advance(manager, doors, doors.warning_time + doors.close_time)
    assert "blocked" in notes


def test_nobody_squeezes_when_everybody_is_on_board(setup):
    line, _train, manager, doors = setup
    station = line.terminus  # nobody boards here, so no latecomers either
    manager.train.position = station.position
    open_doors(manager, doors, station, is_last=True)
    advance(manager, doors, 5.0)
    doors.close()
    manager.begin_closing()
    notes = advance(manager, doors, 6.0)
    assert "blocked" not in notes
    assert doors.is_closed


def test_latecomers_do_not_count_as_left_behind(setup):
    line, train, manager, doors = setup
    station = line.origin
    open_doors(manager, doors, station)
    door_x = train.door_positions()[0]
    manager.add_person(station, door_x - 20.0, late=True)
    manager.add_person(station, door_x - 20.0)
    assert manager.waiting == 2
    assert manager.left_waiting == 1


def test_random_person_prefers_people_near_a_position(setup):
    line, _train, manager, _doors = setup
    station = line.origin
    left = manager.add_person(station, station.platform_start + 1)
    right = manager.add_person(station, station.platform_end - 1)
    assert manager.random_person(near=right.x, radius=3) is right
    assert manager.random_person(near=left.x, radius=3) is left
    assert manager.random_person(near=-500, radius=3) is None
    assert manager.random_person() in (left, right)


def test_forgetting_old_stations(setup):
    line, _train, manager, _doors = setup
    manager.prepare(line.stations[0])
    manager.prepare(line.stations[1])
    manager.forget_stations_before(1)
    assert manager.people and all(person.station == 1 for person in manager.people)


def test_passengers_can_speak():
    person = Passenger(x=1.0, depth=0.5, look=1, station=0)
    person.say("Hello")
    assert person.bubble.text == "Hello"
