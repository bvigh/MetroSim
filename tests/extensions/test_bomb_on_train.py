"""Tests for the bomb that goes off when the train slows down."""

import pytest

from metrosim.extensions.bomb_on_train import BombOnTrain
from metrosim.testing import Playtest, make_line


@pytest.fixture
def play():
    """A train at speed between the second and the third of seven stations."""
    play = Playtest(make_line(stations=7, distance=900))
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.train.speed_kmh > 55 and play.sim.at_station is None)
    return play


def test_it_needs_speed_and_enough_stations_ahead():
    play = Playtest(make_line(stations=5, distance=900))
    play.drive_to_next_station()
    assert not BombOnTrain().can_start(play.game), "standing still"
    play.drive_until(lambda: play.sim.train.speed_kmh > 55)
    assert BombOnTrain().can_start(play.game)
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.train.speed_kmh > 55)
    assert not BombOnTrain().can_start(play.game), "only two stations left"


def test_keeping_the_speed_up_until_the_bomb_is_defused(play):
    game = play.game
    scenario = game.director.start(BombOnTrain, check=True)
    assert scenario.minimum == 30
    assert game.stage.speed_marker == (30.0, "BOMB")
    assert play.sim.express_stations == 2
    assert scenario.bomb.lane == "train"
    assert game.stage.dialog.button == "call_police"

    play.press("call_police")
    assert scenario.police_called
    play.step()
    assert "Run through 2 more station(s)" in game.stage.objective.text

    slowest = [game.train.speed_kmh]

    def bomb_is_gone():
        slowest[0] = min(slowest[0], game.train.speed_kmh)
        return not scenario.active

    play.drive_until(bomb_is_gone, timeout=400)
    assert scenario.outcome == "success" and scenario.passed == 2
    assert slowest[0] > 30, "the autopilot keeps rolling through the stations"
    assert game.score.entries[-1].points == 300
    assert len(play.events_named("station_passed")) == 2
    assert not play.happened("station_missed"), "running through was allowed"
    assert game.stage.speed_marker is None and play.sim.express_stations == 0

    # Afterwards the train stops normally again.
    play.drive_to_next_station()
    assert play.sim.at_station is game.line.stations[4]


def test_without_calling_the_police_there_are_fewer_points(play):
    scenario = play.game.director.start(BombOnTrain, check=True)
    play.drive_until(lambda: not scenario.active, timeout=400)
    assert scenario.outcome == "success"
    assert play.game.score.entries[-1].points == 220
    assert any("passenger told us" in message for message in play.messages)


def test_slowing_down_sets_it_off(play):
    game = play.game
    scenario = game.director.start(BombOnTrain, check=True)
    play.run(30, lever=-0.8)
    assert scenario.outcome == "failure"
    assert game.score.entries[-1].points == -300
    assert "We are covered in GLITTER!" in play.said
    assert "explosion" in [event.sound for event in play.events_named("sound")]
    kinds = {event.kind for event in play.events_named("effect")}
    assert {"explosion", "confetti", "shake"} <= kinds
    assert not scenario.bomb.alive


def test_the_minimum_speed_respects_slow_zones():
    line = make_line(
        stations=7,
        distance=900,
        restrictions=[{"between": ["Delta", "Epszilon"], "limit": 35}],
    )
    play = Playtest(line)
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.train.speed_kmh > 55 and play.sim.at_station is None)
    scenario = play.game.director.start(BombOnTrain, check=True)
    assert scenario.minimum == 23, "12 km/h below the lowest limit ahead"
    play.drive_until(lambda: not scenario.active, timeout=500)
    assert scenario.outcome == "success"
