"""Tests for the emergency in the tunnel."""

import pytest

from metrosim.extensions.tunnel_emergency import WAIT, TunnelEmergency, room_needed
from metrosim.testing import Playtest, make_line


@pytest.fixture
def play():
    """A train at speed, in the middle of a long tunnel."""
    play = Playtest(make_line(stations=4, distance=1200))
    play.drive_to_next_station()
    play.drive_until(lambda: play.sim.train.speed_kmh > 50 and play.sim.at_station is None)
    return play


def test_it_only_starts_with_enough_speed_and_room():
    play = Playtest(make_line(stations=4, distance=1200))
    play.drive_to_next_station()
    assert not TunnelEmergency().can_start(play.game), "standing at a station"
    play.drive_until(lambda: play.sim.train.speed_kmh > 50)
    assert TunnelEmergency().can_start(play.game)
    play.drive_until(lambda: 0 < play.game.distance_to_next_station < 200)
    assert not TunnelEmergency().can_start(play.game), "too close to the next station"


def test_room_needed_grows_with_speed(play):
    fast = room_needed(play.game)
    play.stop()
    assert fast > room_needed(play.game) == 40


def test_stopping_before_the_signal(play):
    game = play.game
    scenario = game.director.start(TunnelEmergency, check=True)
    signal = scenario.signal
    assert signal.is_red and signal.kind == "temporary"
    assert signal.position - game.train.position == pytest.approx(room_needed(game), abs=1)
    assert [worker.lane for worker in scenario.workers] == ["track", "track"]
    assert all(worker.x > signal.position for worker in scenario.workers)
    assert game.score.is_muted("comfort"), "hard braking is allowed now"

    play.drive_until(lambda: game.train.is_stopped, timeout=60)
    assert 0 < signal.position - game.train.position < 30
    assert scenario.active, "the workers need a moment"

    play.drive_until(lambda: not scenario.active, timeout=WAIT + 30)
    assert scenario.outcome == "success"
    assert game.score.entries[-1].points == 200
    assert signal not in game.line.signals, "the temporary signal is taken down"
    play.run(3)
    assert all(not worker.alive for worker in scenario.workers)

    # The journey continues normally.
    play.drive_to_next_station()
    assert play.sim.at_station is game.line.stations[2]
    assert not play.happened("signal_passed_at_danger")


def test_ignoring_the_signal(play):
    game = play.game
    scenario = game.director.start(TunnelEmergency, check=True)
    play.run(40, lever=0.3)
    assert scenario.outcome == "failure"
    assert play.happened("signal_passed_at_danger")
    assert "ARE YOU CRAZY?!" in play.said
    assert game.train.is_stopped, "the automatic train stop has braked the train"
    assert "Passed a red signal" in [entry.reason for entry in game.score.entries]
