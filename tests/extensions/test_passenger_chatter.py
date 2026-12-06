"""Tests for the passengers' comments.

Event handlers are easy to test: make the event happen (or simply announce it
with ``play.game.emit``) and look at what was said.
"""

import pytest

from metrosim.extensions import passenger_chatter
from metrosim.testing import Playtest, make_line


@pytest.fixture
def play():
    return Playtest(modules=[passenger_chatter])


def test_passengers_complain_about_hard_braking(play):
    play.run(8, lever=1.0)
    play.press("emergency_brake")
    play.run(4)
    assert "AAAAAH!" in play.said
    assert any(line in passenger_chatter.HARSH_BRAKING for line in play.said)


def test_a_perfect_stop_is_praised_now_and_then(play):
    play.game.random.seed(1)
    station = play.game.line.stations[1]
    for _ in range(20):
        play.game.emit("doors_opened", station=station, stop_error=0.1, first_time=True)
        play.step()
    praise = [line for line in play.said if line in passenger_chatter.PERFECT_STOP]
    assert 3 < len(praise) < 20, "about every second time"


def test_a_sloppy_stop_is_always_noticed(play):
    station = play.game.line.stations[1]
    play.game.emit("doors_opened", station=station, stop_error=-4.5, first_time=True)
    play.step()
    assert play.said[-1] in passenger_chatter.SLOPPY_STOP


def test_nobody_judges_the_stop_at_the_first_station(play):
    play.press("doors_open")
    play.run(4)
    assert play.said == []


def test_driving_off_with_open_doors(play):
    play.press("doors_open")
    play.run(4, lever=0.8)
    assert play.said[-1] in passenger_chatter.DOORS_STILL_OPEN


def test_people_left_behind_shout_after_the_train(play):
    station = play.game.line.origin
    play.game.emit(
        "train_departed", station=station, delay=0, open_duration=20, left_behind=2, passengers=5
    )
    play.step()
    assert play.said[-1] in passenger_chatter.LEFT_BEHIND


def test_every_city_has_its_own_exclamations():
    class City:
        city = "Budapest"

    class FakeGame:
        line = City()

        def chance(self, probability):
            return True

        class random:
            @staticmethod
            def choice(lines):
                return lines[0]

    assert passenger_chatter.pick(FakeGame(), ["Whoa!"]) == "Na de kérem!"
    City.city = "Atlantis"
    assert passenger_chatter.pick(FakeGame(), ["Whoa!"]) == "Whoa!"


def test_a_whole_run_with_chatter_has_no_errors():
    play = Playtest(make_line(stations=3, distance=500), modules=[passenger_chatter], strict=False)
    play.drive_until(lambda: play.sim.finished, timeout=600)
    assert play.sim.finish_reason == "terminus"
    assert play.game.errors == []
