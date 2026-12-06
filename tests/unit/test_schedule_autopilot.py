"""Tests for the timetable and the computer driver."""

import pytest

from metrosim.core.autopilot import AutoDriver, Autopilot, reference_run_time
from metrosim.core.schedule import FIRST_DEPARTURE, build_timetable
from metrosim.core.sim import Simulation
from metrosim.core.train import Train
from metrosim.testing import STEP, make_line


@pytest.fixture
def line():
    return make_line(stations=4, distance=800)


class TestTimetable:
    def test_times_are_in_order(self, line):
        timetable = build_timetable(line)
        assert len(timetable.stops) == len(line.stations)
        previous = -1.0
        for stop in timetable.stops:
            assert stop.arrival > previous
            assert stop.departure >= stop.arrival
            previous = stop.departure

    def test_first_departure_gives_the_player_time_to_get_ready(self, line):
        timetable = build_timetable(line)
        assert timetable.arrival(0) == 0.0
        assert timetable.departure(0) == FIRST_DEPARTURE

    def test_there_is_more_time_than_the_reference_driver_needs(self, line):
        timetable = build_timetable(line)
        first, second = line.stations[0], line.stations[1]
        run = reference_run_time(line, first, second)
        allowed = timetable.arrival(1) - timetable.departure(0)
        assert run < allowed < run * 1.35

    def test_dwell_time_is_the_gap_between_arrival_and_departure(self, line):
        timetable = build_timetable(line)
        station = line.stations[1]
        assert timetable.departure(1) - timetable.arrival(1) == station.dwell

    def test_shift_moves_everything_later(self, line):
        timetable = build_timetable(line)
        before = timetable.arrival(2)
        timetable.shift(45)
        assert timetable.arrival(2) == before + 45
        assert timetable.departure(2) - timetable.arrival(2) == line.stations[2].dwell

    def test_longer_stretches_get_more_time(self):
        short = build_timetable(make_line(stations=2, distance=500))
        long = build_timetable(make_line(stations=2, distance=1500))
        assert long.duration > short.duration


class TestAutopilot:
    def drive_to(self, line, train, stop_position, seconds=300.0):
        pilot = Autopilot(line, train)
        top_speed = 0.0
        hardest_brake = 0.0
        for _ in range(round(seconds / STEP)):
            train.set_lever(pilot.lever(stop_position))
            train.update(STEP)
            top_speed = max(top_speed, train.speed_kmh)
            hardest_brake = min(hardest_brake, train.acceleration)
            if train.is_stopped and stop_position - train.position < 1.0:
                break
        return top_speed, hardest_brake

    def test_stops_at_the_marker(self, line):
        train = Train(line.train, position=line.origin.position)
        target = line.stations[1]
        self.drive_to(line, train, target.position)
        assert train.is_stopped
        assert abs(train.position - target.position) < 0.5

    def test_keeps_the_speed_limit_and_brakes_comfortably(self, line):
        train = Train(line.train, position=line.origin.position)
        top_speed, hardest_brake = self.drive_to(line, train, line.stations[1].position)
        assert line.speed_limit_kmh - 10 < top_speed <= line.speed_limit_kmh
        assert hardest_brake > -train.spec.comfort_brake

    def test_comes_to_rest_softly(self, line):
        from metrosim.core.rules import SMOOTH_STOP_DECELERATION

        train = Train(line.train, position=line.origin.position)
        self.drive_to(line, train, line.stations[1].position)
        assert train.last_stop_deceleration <= SMOOTH_STOP_DECELERATION

    def test_slows_down_for_a_restricted_zone(self):
        line = make_line(
            stations=3,
            distance=1000,
            restrictions=[{"between": ["Béta tér", "Gamma utca"], "limit": 30}],
        )
        train = Train(line.train, position=line.origin.position)
        pilot = Autopilot(line, train)
        fastest_in_zone = 0.0
        zone = line.zones[0]
        for _ in range(round(400 / STEP)):
            stop = line.stations[2].position
            train.set_lever(pilot.lever(stop))
            train.update(STEP)
            if zone.start <= train.position < zone.end:
                fastest_in_zone = max(fastest_in_zone, train.speed_kmh)
            if train.is_stopped and stop - train.position < 1.0:
                break
        assert 20 < fastest_in_zone <= 30.5

    def test_stops_before_a_red_signal(self, line):
        train = Train(line.train, position=line.origin.position)
        signal = line.signals[1]
        signal.aspect = "red"
        pilot = Autopilot(line, train)
        for _ in range(round(120 / STEP)):
            train.set_lever(pilot.lever(line.stations[1].position))
            train.update(STEP)
        assert train.is_stopped
        assert 0 < signal.position - train.position < 15

    def test_without_a_stop_it_just_cruises(self, line):
        train = Train(line.train, position=line.origin.position)
        pilot = Autopilot(line, train)
        for _ in range(round(40 / STEP)):
            train.set_lever(pilot.lever(None))
            train.update(STEP)
        assert train.speed_kmh > line.speed_limit_kmh - 8


class TestAutoDriver:
    def test_drives_a_whole_line_like_a_model_employee(self):
        sim = Simulation(make_line(stations=4, distance=700), seed=2)
        sim.start()
        driver = AutoDriver(sim)
        for _ in range(round(1200 / STEP)):
            if sim.finished:
                break
            driver.update(STEP)
            sim.update(STEP)
        assert sim.finished and sim.finish_reason == "terminus"
        assert sim.served == {0, 1, 2, 3}
        assert sim.train.passengers == 0, "everybody gets off at the last station"
        assert sim.score.grade == "A"
        assert all(entry.points >= 0 for entry in sim.score.entries)
        assert sim.events.count("station_missed") == 0

    def test_departs_on_schedule(self):
        sim = Simulation(make_line(stations=3, distance=700), seed=2)
        driver = AutoDriver(sim)
        for _ in range(round(120 / STEP)):
            driver.update(STEP)
            sim.update(STEP)
            if sim.events.count("train_departed"):
                break
        departure = sim.events.last("train_departed")
        assert abs(departure.delay) < 3.0
        assert departure.left_behind == 0
