"""Tests for the hungry cat - a model for testing your own scenario.

``Playtest`` is a robot player.  Each test tells a little story: drive to a
station, start the scenario, do what a player would do, look at the result.
"""

import pytest

from metrosim.extensions.hungry_cat import MEOWS, HungryCat
from metrosim.testing import Playtest


@pytest.fixture
def play():
    play = Playtest()
    play.drive_to_next_station()
    return play


def test_the_cat_keeps_the_train_at_the_station(play):
    scenario = play.start_scenario(HungryCat)
    game = play.game

    assert scenario.cat in game.stage.actors
    assert 5 < game.train.position - scenario.cat.x < 16, "the cat is where the player can see it"
    assert game.next_signal.is_red
    assert game.driver.has("cat food")
    assert "Meow! I'm STARVING!" in play.said
    assert "feed" in game.stage.objective.text.lower()

    # Trying to leave anyway does not work.
    play.drive(60)
    assert play.sim.at_station is not None and game.train.is_stopped
    assert play.happened("traction_refused")
    assert any(line in MEOWS for line in play.said), "the cat complains while it waits"


def test_feeding_the_cat(play):
    scenario = play.start_scenario(HungryCat)
    game = play.game
    play.leave_cab()
    play.walk_to(scenario.cat)
    play.press("action")
    assert scenario.fed and not game.driver.has("cat food")
    assert "Nom nom nom..." in play.said

    play.run(14)
    assert scenario.outcome == "success"
    assert "Purrr. Departure authorised!" in play.said
    assert game.score.entries[-1].points >= 150
    assert game.score.entries[-1].category == "scenario"
    assert not scenario.cat.alive, "the cat has walked away"
    assert not game.next_signal.is_red

    # ... and the journey continues.
    play.enter_cab()
    play.drive_to_next_station()
    assert play.sim.at_station is game.line.stations[2]


def test_the_action_button_does_nothing_far_from_the_cat(play):
    scenario = play.start_scenario(HungryCat)
    play.press("action")  # still in the cab
    assert not scenario.fed
    play.leave_cab()
    play.press("action")  # outside, but the cat is too far away
    play.step()
    assert not scenario.fed
    assert "I have to get closer to the cat." in play.said


def test_dawdling_costs_points(play):
    scenario = play.start_scenario(HungryCat)
    play.run(60)
    play.leave_cab()
    play.walk_to(scenario.cat)
    play.press("action")
    play.run(12)
    assert scenario.outcome == "success"
    assert 60 <= play.game.score.entries[-1].points < 100


def test_the_timetable_forgives_the_delay(play):
    before = play.game.timetable.arrival(2)
    scenario = play.start_scenario(HungryCat)
    play.run(30)
    play.leave_cab()
    play.walk_to(scenario.cat)
    play.press("action")
    play.run(12)
    assert play.game.timetable.arrival(2) == pytest.approx(before + scenario.elapsed, abs=0.5)
