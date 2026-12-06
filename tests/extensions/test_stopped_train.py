"""Tests for the train that is stuck in the tunnel ahead."""

import pytest

from metrosim.extensions.stopped_train import GAP, WAIT, StoppedTrainAhead
from metrosim.testing import Playtest, make_line


@pytest.fixture
def play():
    """Standing at the second station; the door buzzer has just started."""
    play = Playtest(make_line(stations=4, distance=900))
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.doors.is_closing)
    return play


def test_it_needs_two_signals_before_the_next_station():
    short = Playtest(make_line(stations=3, distance=350))
    short.drive_until(lambda: short.sim.doors.is_closing)
    assert not StoppedTrainAhead().can_start(short.game)
    long = Playtest(make_line(stations=3, distance=900))
    long.drive_until(lambda: long.sim.doors.is_closing)
    assert StoppedTrainAhead().can_start(long.game)


def test_waiting_at_the_red_signal(play):
    game = play.game
    scenario = play.start_scenario(StoppedTrainAhead)
    assert (scenario.yellow.aspect, scenario.red.aspect) == ("yellow", "red")
    other = scenario.other
    assert other.solid and other.lane == "track"
    assert other.x == scenario.red.position + GAP
    assert other.length == game.train.length

    play.drive_until(lambda: game.train.is_stopped and game.station is None, timeout=120)
    assert 0 < scenario.red.position - game.train.position < 15

    play.drive_until(lambda: not scenario.active, timeout=120)
    assert scenario.outcome == "success" and scenario.waited >= WAIT
    assert game.score.entries[-1].points == 150
    assert (scenario.yellow.aspect, scenario.red.aspect) == ("green", "green")
    assert other.leaving is not None, "the other train drives off and disappears"

    play.drive_to_next_station()
    assert play.sim.at_station is game.line.stations[2]
    assert not play.happened("collision")


def test_passing_the_red_signal(play):
    game = play.game
    scenario = play.start_scenario(StoppedTrainAhead)
    play.run_until(lambda: game.doors.is_closed, timeout=20)
    play.sim.controls.lever = 0.6
    play.run_until(lambda: not scenario.active, timeout=120)
    assert scenario.outcome == "failure"
    assert play.happened("signal_passed_at_danger")
    assert not play.happened("collision"), "the train stop caught the train in time"


def test_running_into_the_other_train(play):
    game = play.game
    scenario = play.start_scenario(StoppedTrainAhead)
    play.run_until(lambda: game.doors.is_closed, timeout=20)
    # A very reckless driver: creep up to the signal, then into the train behind it.
    scenario.red.aspect = "green"
    play.sim.controls.lever = 0.5
    play.run_until(lambda: not scenario.active, timeout=120)
    assert scenario.outcome == "failure"
    crash = play.events_named("collision")[0]
    assert crash.what == "the train ahead" and crash.actor is scenario.other
    assert game.train.is_stopped
    assert "We hit the other train!!" in play.said
    points = [entry.points for entry in game.score.entries]
    assert -100 in points and -200 in points, "the scenario's penalty and the crash itself"
