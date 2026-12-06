"""Tests for the police chase."""

import pytest

from metrosim.extensions.police_chase import PoliceChase
from metrosim.testing import Playtest


@pytest.fixture
def play():
    """Standing at the second station; the door buzzer has just started."""
    play = Playtest(seed=5)
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.doors.is_closing)
    return play


def start_and_depart(play):
    """The thief jumps on, the train leaves, the 'call the police' dialog opens."""
    scenario = play.start_scenario(PoliceChase)
    play.drive_until(lambda: play.game.stage.dialog is not None, timeout=60)
    return scenario


def test_the_thief_makes_it_and_the_police_do_not(play):
    scenario = play.start_scenario(PoliceChase)
    assert scenario.thief.x < scenario.door and scenario.thief.is_walking
    assert all(officer.x < scenario.thief.x for officer in scenario.officers)
    assert "Hold the doors!" in play.said and "STOP! POLICE!" in play.said

    play.run_until(lambda: scenario.thief_on_board, timeout=10)
    assert scenario.thief.lane == "train"
    assert not scenario.officers_at_door, "the officers are slower"
    play.run_until(lambda: scenario.officers_at_door, timeout=10)
    assert play.game.doors.is_closed
    assert "Blast! He got away!" in play.said
    assert scenario.active


def test_telling_the_police_the_right_station(play):
    scenario = start_and_depart(play)
    game = play.game
    assert game.stage.dialog.button == "call_police"
    play.press("call_police")
    play.step()

    quiz = game.stage.dialog
    assert len(quiz.choices) == 4 and len(set(quiz.choices)) == 4
    assert scenario.right_answer == game.next_station.name == "Gamma utca"
    assert scenario.right_answer in quiz.choices
    play.answer(scenario.right_answer)
    assert play.messages[-1] == "We'll be waiting on the platform!"

    play.drive_until(lambda: not scenario.active, timeout=300)
    assert scenario.outcome == "success"
    assert game.score.entries[-1].points == 250
    assert game.station.name == "Gamma utca"
    assert scenario.thief.state == "arrested"
    assert "You're nicked!" in play.said


def test_sending_the_police_to_the_wrong_station(play):
    scenario = start_and_depart(play)
    play.press("call_police")
    play.step()
    wrong = next(c for c in play.game.stage.dialog.choices if c != scenario.right_answer)
    play.answer(wrong)
    assert wrong in play.messages[-1]

    play.drive_until(lambda: not scenario.active, timeout=300)
    assert scenario.outcome == "failure"
    assert "So long, suckers!" in play.said
    assert play.game.score.entries[-1].category != "scenario", "no points, but no penalty either"


def test_not_calling_at_all(play):
    scenario = start_and_depart(play)
    play.drive_until(lambda: not scenario.active, timeout=300)
    assert scenario.outcome == "failure"
    assert "Is nobody going to call the police?!" in play.said


def test_answering_too_slowly(play):
    scenario = start_and_depart(play)
    play.press("call_police")
    play.drive(9)
    assert play.game.stage.dialog is None
    assert "HELLO?" in play.messages[-1]
    assert not scenario.police_know_where


def test_reopening_the_doors_lets_the_officers_catch_the_thief(play):
    scenario = play.start_scenario(PoliceChase)
    play.run_until(lambda: play.sim.doors.is_closed, timeout=20)
    play.run(4)
    assert scenario.officers_at_door and scenario.thief_on_board
    play.press("doors_open")
    play.run(4)
    assert scenario.outcome == "success"
    assert play.game.score.entries[-1].points == 150
    assert scenario.thief.lane == "platform"


def test_driving_past_the_next_station(play):
    scenario = start_and_depart(play)
    play.sim.controls.lever = 1.0
    play.run_until(lambda: not scenario.active, timeout=200)
    assert scenario.outcome == "failure"
    assert play.happened("station_missed")
