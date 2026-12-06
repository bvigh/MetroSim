"""Tests for the score board and the rules that hand out points."""

import pytest

from metrosim.core import rules
from metrosim.core.events import EventBus
from metrosim.core.scoring import ScoreBoard
from metrosim.core.sim import Simulation
from metrosim.testing import STEP, make_line


class TestScoreBoard:
    def test_add_and_total(self):
        score = ScoreBoard()
        score.add(100, "Perfect stop", "stopping")
        score.add(-30, "Left early", "punctuality")
        assert score.total == 70
        assert [entry.reason for entry in score.entries] == ["Perfect stop", "Left early"]

    def test_points_are_whole_numbers(self):
        score = ScoreBoard()
        score.add(2.6, "Rounded")
        assert score.entries[0].points == 3

    def test_penalty_always_subtracts(self):
        score = ScoreBoard()
        score.penalty(20, "Oops")
        score.penalty(-20, "Oops again")
        assert score.total == -40

    def test_by_category(self):
        score = ScoreBoard()
        score.add(100, "a", "stopping")
        score.add(40, "b", "stopping")
        score.add(-10, "c", "speed")
        assert score.by_category() == {"stopping": 140, "speed": -10}

    def test_score_changed_event(self):
        bus = EventBus()
        seen = []
        bus.subscribe("score_changed", seen.append)
        score = ScoreBoard(bus)
        score.add(50, "Fed the cat", "scenario")
        assert seen[0].points == 50 and seen[0].total == 50 and seen[0].reason == "Fed the cat"

    def test_muted_categories_get_no_penalties_for_a_while(self):
        now = [0.0]
        score = ScoreBoard(clock=lambda: now[0])
        score.mute("comfort", 10)
        assert score.is_muted("comfort") and not score.is_muted("speed")
        assert score.penalty(10, "Harsh braking", "comfort") is None
        assert score.penalty(10, "Speeding", "speed") is not None
        now[0] = 11.0
        assert not score.is_muted("comfort")
        assert score.penalty(10, "Harsh braking", "comfort") is not None

    @pytest.mark.parametrize(
        ("total", "possible", "grade", "stars"),
        [
            (95, 100, "A", 5),
            (80, 100, "B", 4),
            (60, 100, "C", 3),
            (45, 100, "D", 2),
            (25, 100, "E", 1),
            (-50, 100, "F", 0),
            (0, 0, "F", 0),
        ],
    )
    def test_grades(self, total, possible, grade, stars):
        score = ScoreBoard()
        score.total = total
        score.possible = possible
        assert score.grade == grade
        assert score.stars == stars

    def test_recent(self):
        score = ScoreBoard()
        for number in range(8):
            score.add(number, f"entry {number}")
        assert [entry.points for entry in score.recent(3)] == [5, 6, 7]


@pytest.fixture
def sim():
    return Simulation(make_line(stations=4, distance=700), seed=1)


def reasons(sim: Simulation) -> list[str]:
    return [entry.reason for entry in sim.score.entries]


def points(sim: Simulation) -> list[int]:
    return [entry.points for entry in sim.score.entries]


class TestArrivalRules:
    @pytest.mark.parametrize(
        ("delay", "expected_points", "text"),
        [
            (-20, rules.ON_TIME_POINTS, "On time"),
            (5, rules.ON_TIME_POINTS, "On time"),
            (25, rules.SLIGHTLY_LATE_POINTS, "Slightly late"),
            (45, 0, "Late"),
            (90, -rules.VERY_LATE_PENALTY, "Very late"),
        ],
    )
    def test_punctuality(self, sim, delay, expected_points, text):
        sim.train.last_stop_deceleration = 1.0  # not a smooth stop
        sim.events.emit(
            "station_arrived", station=sim.line.stations[1], stop_error=0.0, delay=delay
        )
        assert points(sim) == [expected_points]
        assert reasons(sim)[0].startswith(text)

    def test_smooth_stop_bonus(self, sim):
        sim.train.last_stop_deceleration = 0.3
        sim.events.emit("station_arrived", station=sim.line.stations[1], stop_error=0.0, delay=0)
        assert "Smooth stop" in reasons(sim)
        assert sim.score.total == rules.ON_TIME_POINTS + rules.SMOOTH_STOP_POINTS

    @pytest.mark.parametrize(
        ("error", "expected_points", "text"),
        [
            (0.2, 100, "Perfect stop"),
            (-0.5, 100, "Perfect stop"),
            (1.2, 70, "Good stop"),
            (-2.9, 40, "Okay stop"),
            (-5.0, 15, "Sloppy stop"),
        ],
    )
    def test_stop_accuracy_is_judged_when_the_doors_open(self, sim, error, expected_points, text):
        station = sim.line.stations[1]
        sim.train.last_stop_deceleration = 1.0
        sim.events.emit("station_arrived", station=station, stop_error=error, delay=100)
        before = sim.score.total
        sim.events.emit("doors_opened", station=station, stop_error=error, first_time=True)
        assert sim.score.total - before == expected_points
        assert reasons(sim)[-1].startswith(text)
        assert sim.score.possible == rules.POINTS_PER_STATION

    def test_no_stop_points_at_the_first_station_or_for_reopening(self, sim):
        sim.events.emit("doors_opened", station=sim.line.origin, stop_error=0.0, first_time=True)
        assert sim.score.entries == []
        station = sim.line.stations[1]
        sim.events.emit("station_arrived", station=station, stop_error=0.0, delay=100)
        count = len(sim.score.entries)
        sim.events.emit("doors_opened", station=station, stop_error=0.0, first_time=False)
        assert len(sim.score.entries) == count


class TestDepartureRules:
    def depart(self, sim, **overrides):
        details = {
            "station": sim.line.origin,
            "delay": 0.0,
            "open_duration": 30.0,
            "left_behind": 0,
            "passengers": 10,
        }
        details.update(overrides)
        sim.events.emit("train_departed", **details)

    def test_a_proper_departure_costs_nothing(self, sim):
        self.depart(sim)
        assert sim.score.entries == []

    def test_doors_closed_too_early(self, sim):
        self.depart(sim, open_duration=4.0)
        assert points(sim) == [-rules.SHORT_DWELL_PENALTY]

    def test_passengers_left_behind(self, sim):
        self.depart(sim, left_behind=3)
        assert points(sim) == [-3 * rules.LEFT_BEHIND_PENALTY]

    def test_left_behind_penalty_is_capped(self, sim):
        self.depart(sim, left_behind=50)
        assert points(sim) == [-rules.LEFT_BEHIND_MAX]

    def test_leaving_early(self, sim):
        self.depart(sim, delay=-20.0)
        assert points(sim) == [-rules.EARLY_DEPARTURE_PENALTY]
        assert "0:20 early" in reasons(sim)[0]

    def test_a_few_seconds_early_is_tolerated(self, sim):
        self.depart(sim, delay=-5.0)
        assert sim.score.entries == []


class TestIncidentRules:
    def test_doors_blocked(self, sim):
        sim.events.emit("doors_blocked", station=sim.line.origin)
        assert points(sim) == [-rules.DOORS_BLOCKED_PENALTY]

    def test_missed_station(self, sim):
        sim.events.emit("station_missed", station=sim.line.stations[1], speed_kmh=40)
        assert points(sim) == [-rules.MISSED_STATION_PENALTY]
        assert sim.score.possible == rules.POINTS_PER_STATION

    def test_red_signal(self, sim):
        sim.events.emit("signal_passed_at_danger", signal=sim.line.signals[0], speed_kmh=30)
        assert points(sim) == [-rules.RED_SIGNAL_PENALTY]
        assert sim.score.is_muted("comfort"), "the automatic emergency stop is not punished twice"

    def test_collision(self, sim):
        sim.events.emit("collision", what="a shopping trolley", actor=None, speed_kmh=12)
        assert points(sim) == [-rules.COLLISION_PENALTY]
        assert "shopping trolley" in reasons(sim)[0]

    def test_emergency_brake_by_the_driver(self, sim):
        sim.events.emit("emergency_brake", by="driver", speed_kmh=50)
        assert points(sim) == [-rules.EMERGENCY_BRAKE_PENALTY]

    def test_emergency_brake_at_walking_pace_is_free(self, sim):
        sim.events.emit("emergency_brake", by="driver", speed_kmh=2)
        assert sim.score.entries == []

    def test_emergency_brake_is_free_while_comfort_is_muted(self, sim):
        sim.score.mute("comfort", 30)
        sim.events.emit("emergency_brake", by="driver", speed_kmh=50)
        assert sim.score.entries == []


class TestContinuousRules:
    def roll(self, sim, seconds, speed_kmh=None, acceleration=None):
        """Hold the train in a given state and let only the rules run."""
        for _ in range(round(seconds / STEP)):
            if speed_kmh is not None:
                sim.train.speed = speed_kmh / 3.6
            if acceleration is not None:
                sim.train.acceleration = acceleration
            sim.time += STEP
            sim.rules.update(STEP)

    def test_small_overspeed_is_forgiven(self, sim):
        limit = sim.speed_limit_kmh
        self.roll(sim, 5.0, speed_kmh=limit + rules.OVERSPEED_TOLERANCE - 0.5)
        assert sim.score.entries == []
        assert sim.events.count("overspeed") == 0

    def test_speeding_is_one_penalty_per_episode(self, sim):
        limit = sim.speed_limit_kmh
        self.roll(sim, 4.0, speed_kmh=limit + 6)
        assert sim.events.count("overspeed") == 1
        assert sim.score.entries == [], "the bill comes when the episode is over"
        self.roll(sim, 1.0, speed_kmh=limit - 2)
        assert len(sim.score.entries) == 1
        entry = sim.score.entries[0]
        assert entry.category == "speed"
        assert entry.points == pytest.approx(-4.0 * rules.OVERSPEED_PER_SECOND, abs=1)
        assert sim.events.count("overspeed_ended") == 1

    def test_far_too_fast_trips_the_emergency_brake(self, sim):
        limit = sim.speed_limit_kmh
        self.roll(sim, 0.2, speed_kmh=limit + rules.OVERSPEED_TRIP + 2)
        assert sim.train.emergency
        assert -rules.OVERSPEED_TRIP_PENALTY in points(sim)
        assert sim.events.last("emergency_brake").by == "overspeed"

    def test_harsh_braking_needs_a_moment_and_counts_once(self, sim):
        harsh = -(sim.train.spec.comfort_brake + 0.2)
        self.roll(sim, rules.HARSH_TIME / 2, acceleration=harsh)
        assert sim.score.entries == []
        self.roll(sim, 3.0, acceleration=harsh)
        assert reasons(sim) == ["Harsh braking"]
        assert sim.events.count("harsh_braking") == 1
        self.roll(sim, 1.0, acceleration=0.0)
        self.roll(sim, 1.0, acceleration=harsh)
        assert reasons(sim) == ["Harsh braking", "Harsh braking"]

    def test_comfortable_braking_is_fine(self, sim):
        self.roll(sim, 5.0, acceleration=-(sim.train.spec.comfort_brake - 0.1))
        assert sim.score.entries == []

    def test_harsh_acceleration(self, sim):
        self.roll(sim, 2.0, acceleration=sim.train.spec.comfort_acceleration + 0.2)
        assert reasons(sim) == ["Harsh acceleration"]
        assert sim.events.count("harsh_acceleration") == 1

    def test_muted_comfort_still_announces_but_costs_nothing(self, sim):
        sim.score.mute("comfort", 60)
        self.roll(sim, 2.0, acceleration=-(sim.train.spec.comfort_brake + 0.3))
        assert sim.score.entries == []
        assert sim.events.count("harsh_braking") == 1
