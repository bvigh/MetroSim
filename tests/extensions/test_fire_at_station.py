"""Tests for the fire on the platform."""

import pytest

from metrosim.extensions.fire_at_station import BRIGADE_ARRIVES_AFTER, FireAtStation
from metrosim.testing import Playtest


@pytest.fixture
def play():
    play = Playtest()
    play.drive_to_next_station()
    return play


def reasons(play):
    return [entry.reason for entry in play.game.score.entries]


def test_the_alarm_is_raised(play):
    scenario = play.start_scenario(FireAtStation)
    game = play.game
    dialog = game.stage.dialog
    assert dialog.button == "call_fire" and dialog.time_left == pytest.approx(12, abs=0.1)
    assert scenario.fire.kind == "fire" and scenario.fire in game.stage.actors
    assert "fire" in play.sim.holds
    assert "Fire! FIRE!" in play.said
    assert [event.sound for event in play.events_named("sound")] == ["alarm"]


def test_calling_the_fire_brigade_and_putting_the_fire_out(play):
    scenario = play.start_scenario(FireAtStation)
    game = play.game
    play.run(2)
    play.press("call_fire")
    assert "Called the fire brigade quickly" in reasons(play)
    assert game.driver.has("fire extinguisher")

    play.leave_cab()
    play.walk_to(scenario.fire, reach=2.0)
    size = scenario.fire.size
    play.sim.controls.action = True  # the action button is held down ...
    play.run(1.0)
    assert scenario.fire.size < size and scenario.fire.state == "sprayed"
    play.hold_action(5.0)  # ... and stays down until the fire is out

    assert scenario.outcome == "success"
    assert not scenario.fire.alive
    assert game.score.entries[-1].points >= 180
    assert "smoke" in [effect.kind for effect in game.stage.effects]
    assert play.sim.holds == set(), "the train may leave again"
    assert not game.driver.has("fire extinguisher"), "the extinguisher goes back into the cab"


def test_a_passenger_calls_if_the_driver_does_not(play):
    play.start_scenario(FireAtStation)
    play.run(13)
    assert "Called the fire brigade quickly" not in reasons(play)
    assert play.game.driver.has("fire extinguisher")
    assert "passenger called" in play.messages[-1]


def test_spraying_from_far_away_does_not_help(play):
    scenario = play.start_scenario(FireAtStation)
    play.press("call_fire")
    play.leave_cab()
    play.walk_to(scenario.fire.x + 8)
    play.hold_action(3.0)
    assert scenario.fire.size >= 0.6 and scenario.fire.state == "burning"


def test_the_fire_brigade_takes_over_when_the_driver_is_too_slow(play):
    scenario = play.start_scenario(FireAtStation)
    play.run(BRIGADE_ARRIVES_AFTER - 1)
    assert scenario.active and scenario.fire.size > 0.6, "an unattended fire grows"
    play.run(12)
    assert scenario.outcome == "failure"
    assert play.game.score.entries[-1].points == -40
    assert "Stand back!" in play.said
    assert "siren" in [event.sound for event in play.events_named("sound")]
    assert play.sim.holds == set()
