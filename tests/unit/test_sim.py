"""Tests for the simulation as a whole: stations, doors, the driver on foot."""

import pytest

from metrosim.core.sim import Simulation
from metrosim.core.stage import Actor, Dialog
from metrosim.testing import STEP, make_line
from tests.conftest import open_doors_and_leave, run


@pytest.fixture
def sim():
    simulation = Simulation(make_line(stations=4, distance=600), seed=1)
    simulation.start()
    return simulation


def names(sim: Simulation) -> list[str]:
    return [event.name for event in sim.events.history]


def drive_to_next_platform(sim: Simulation) -> None:
    """Drive (crudely but precisely) to the next stop marker."""
    from metrosim.core.autopilot import Autopilot

    pilot = Autopilot(sim.line, sim.train)
    target = sim.next_stop
    for _ in range(round(300 / STEP)):
        sim.controls.lever = pilot.lever(target.position)
        sim.update(STEP)
        if sim.train.is_stopped and sim.at_station is target:
            break
    sim.controls.lever = -0.5
    assert sim.at_station is target


class TestStart:
    def test_the_run_starts_at_the_first_station(self, sim):
        assert sim.at_station is sim.line.origin
        assert sim.next_stop is sim.line.origin
        assert sim.train.position == sim.line.origin.position
        assert sim.train.is_stopped and sim.doors.is_closed
        assert sim.events.count("game_started") == 1

    def test_start_only_announces_once(self, sim):
        sim.start()
        assert sim.events.count("game_started") == 1

    def test_clock_starts_at_the_lines_start_time(self, sim):
        assert sim.clock_text == "08:00:00"
        run(sim, 61.5)
        assert sim.clock_text == "08:01:01"

    def test_same_seed_same_passengers(self):
        first = Simulation(make_line(), seed=7)
        second = Simulation(make_line(), seed=7)
        assert [person.x for person in first.passengers.people] == [
            person.x for person in second.passengers.people
        ]


class TestDoors:
    def test_doors_open_at_a_platform(self, sim):
        sim.press("doors_open")
        run(sim, 3.0)
        assert sim.doors.is_open
        event = sim.events.last("doors_opened")
        assert event.station is sim.line.origin and event.first_time
        assert 0 in sim.served
        assert sim.next_stop is sim.line.stations[1], "the next target is the station after"

    def test_train_cannot_leave_with_open_doors(self, sim):
        sim.press("doors_open")
        run(sim, 3.0)
        run(sim, 4.0, lever=1.0)
        assert sim.train.is_stopped
        assert sim.train.traction_lock == "doors"
        assert sim.events.count("traction_refused") == 1

    def test_doors_refuse_to_open_while_moving(self, sim):
        open_doors_and_leave(sim)
        run(sim, 6.0, lever=1.0)
        sim.press("doors_open")
        assert sim.doors.is_closed
        assert sim.events.last("doors_refused").reason == "moving"

    def test_doors_refuse_to_open_in_the_tunnel(self, sim):
        open_doors_and_leave(sim)
        run(sim, 12.0, lever=1.0)
        run(sim, 30.0, lever=-1.0)
        assert sim.train.is_stopped and sim.at_station is None
        sim.press("doors_open")
        assert sim.events.last("doors_refused").reason == "no_platform"
        assert sim.door_permission() == (False, "no_platform")

    def test_closing_takes_a_buzzer_and_a_moment(self, sim):
        sim.press("doors_open")
        run(sim, 20.0)
        sim.press("doors_close")
        assert sim.events.count("doors_closing") == 1
        assert not sim.doors.is_closed
        run(sim, 5.0)
        assert sim.doors.is_closed
        assert sim.events.count("doors_closed") == 1

    def test_reopening_at_the_same_station(self, sim):
        open_doors_and_leave(sim)
        sim.press("doors_open")
        run(sim, 3.0)
        event = sim.events.last("doors_opened")
        assert not event.first_time


class TestStations:
    def test_departure_is_announced_when_the_train_rolls(self, sim):
        open_doors_and_leave(sim)
        assert sim.events.count("train_departed") == 0
        run(sim, 3.0, lever=0.8)
        event = sim.events.last("train_departed")
        assert event.station is sim.line.origin
        assert event.left_behind == 0
        assert event.open_duration >= sim.line.origin.min_dwell

    def test_arriving_at_the_next_station(self, sim):
        open_doors_and_leave(sim)
        drive_to_next_platform(sim)
        assert "station_approaching" in names(sim)
        arrival = sim.events.last("station_arrived")
        assert arrival.station is sim.line.stations[1]
        assert abs(arrival.stop_error) < 0.5
        assert sim.events.last("train_stopped").station is sim.line.stations[1]

    def test_arrival_is_only_announced_once(self, sim):
        open_doors_and_leave(sim)
        drive_to_next_platform(sim)
        run(sim, 2.0)
        assert sim.events.count("station_arrived") == 1

    def test_overshooting_a_platform_counts_as_missed(self, sim):
        open_doors_and_leave(sim)
        target = sim.next_stop
        while sim.train.position < target.platform_end + 5:
            sim.controls.lever = 0.6
            sim.update(STEP)
        missed = sim.events.last("station_missed")
        assert missed.station is target
        assert sim.next_stop is sim.line.stations[2]
        assert sim.score.total < 0

    def test_express_mode_passes_a_station_without_penalty(self, sim):
        open_doors_and_leave(sim)
        sim.express_stations = 1
        target = sim.next_stop
        while sim.train.position < target.platform_end + 5:
            sim.controls.lever = 0.6
            sim.update(STEP)
        assert sim.events.last("station_passed").station is target
        assert sim.events.count("station_missed") == 0
        assert sim.express_stations == 0
        assert not any(entry.category == "stopping" for entry in sim.score.entries)

    def test_distance_to_stop_counts_down(self, sim):
        open_doors_and_leave(sim)
        before = sim.distance_to_stop
        run(sim, 10.0, lever=0.8)
        assert 0 < sim.distance_to_stop < before

    def test_the_run_ends_at_the_terminus(self):
        sim = Simulation(make_line(stations=2, distance=500), seed=1)
        sim.start()
        open_doors_and_leave(sim)
        drive_to_next_platform(sim)
        assert sim.is_last_stop
        sim.press("doors_open")
        run(sim, 30.0, lever=-0.5)
        assert sim.finished and sim.finish_reason == "terminus"
        assert sim.events.last("run_finished").score == sim.score.total
        assert sim.train.passengers == 0

    def test_running_past_the_terminus_ends_the_run(self):
        sim = Simulation(make_line(stations=2, distance=500), seed=1)
        sim.start()
        open_doors_and_leave(sim)
        while not sim.finished:
            sim.controls.lever = 0.7
            sim.update(STEP)
        assert sim.finish_reason in ("overrun", "crash")
        assert sim.events.count("station_missed") == 1

    def test_ready_to_depart(self, sim):
        assert not sim.ready_to_depart
        sim.press("doors_open")
        run(sim, 5.0)
        assert not sim.ready_to_depart, "too early: timetable and minimum dwell"
        run(sim, 40.0)
        assert sim.ready_to_depart

    def test_schedule_delta(self, sim):
        kind, delta = sim.schedule_delta()
        assert kind == "departure" and delta < 0, "standing at the first station"
        sim.press("doors_open")
        run(sim, 5.0)
        kind, delta = sim.schedule_delta()
        assert kind == "departure" and delta < 0
        open_doors_and_leave(sim)
        run(sim, 5.0, lever=0.8)
        kind, _delta = sim.schedule_delta()
        assert kind == "arrival"


class TestSafety:
    def test_passing_a_red_signal_trips_the_emergency_brake(self, sim):
        open_doors_and_leave(sim)
        signal = sim.line.next_signal(sim.train.position)
        signal.aspect = "red"
        run(sim, 8.0, lever=0.8)
        assert sim.events.count("signal_passed_at_danger") == 1
        assert sim.train.emergency or sim.train.is_stopped
        assert sim.score.total < 0

    def test_green_signals_are_just_noted(self, sim):
        open_doors_and_leave(sim)
        run(sim, 8.0, lever=0.8)
        assert sim.events.last("signal_passed").aspect == "green"
        assert sim.events.count("signal_passed_at_danger") == 0

    def test_a_solid_actor_on_the_track_stops_the_train(self, sim):
        open_doors_and_leave(sim)
        obstacle = sim.stage.add_actor(
            Actor("train", sim.train.position + 40, lane="track", solid=True, label="another train")
        )
        run(sim, 20.0, lever=0.8)
        crash = sim.events.last("collision")
        assert crash.actor is obstacle and crash.what == "another train"
        assert sim.train.is_stopped
        assert sim.train.position < obstacle.x

    def test_things_on_the_platform_do_not_stop_the_train(self, sim):
        open_doors_and_leave(sim)
        sim.stage.add_actor(Actor("cat", sim.train.position + 5, lane="platform", solid=True))
        run(sim, 10.0, lever=0.8)
        assert sim.events.count("collision") == 0

    def test_emergency_brake_button(self, sim):
        open_doors_and_leave(sim)
        run(sim, 10.0, lever=1.0)
        sim.press("emergency_brake")
        assert sim.train.emergency
        assert sim.events.last("emergency_brake").by == "driver"
        run(sim, 20.0, lever=0.0)
        assert sim.train.is_stopped and not sim.train.emergency

    def test_a_hold_keeps_the_train_at_the_platform(self, sim):
        open_doors_and_leave(sim)
        sim.holds.add("cat")
        run(sim, 4.0, lever=1.0)
        assert sim.train.is_stopped and sim.train.traction_lock == "cat"
        sim.holds.discard("cat")
        run(sim, 4.0, lever=1.0)
        assert sim.train.is_moving


class TestDriverOnFoot:
    def test_leaving_and_entering_the_cab(self, sim):
        sim.press("cab")
        assert sim.driver.is_outside
        assert sim.driver.x == pytest.approx(sim.cab_door_x)
        assert sim.events.count("driver_left_cab") == 1
        sim.press("cab")
        assert sim.driver.in_cab
        assert sim.events.count("driver_entered_cab") == 1

    def test_cannot_leave_a_moving_train(self, sim):
        open_doors_and_leave(sim)
        run(sim, 5.0, lever=1.0)
        sim.press("cab")
        assert sim.driver.in_cab
        assert sim.events.last("cab_refused").reason == "moving"

    def test_walking_along_the_platform(self, sim):
        sim.press("cab")
        start = sim.driver.x
        sim.controls.walk = -1.0
        run(sim, 2.0)
        assert sim.driver.x == pytest.approx(start - 2.0 * sim.driver.walk_speed, abs=0.1)
        assert sim.driver.facing == -1 and sim.driver.moving
        sim.controls.walk = 0.0
        run(sim, 0.1)
        assert not sim.driver.moving

    def test_the_driver_cannot_walk_off_the_platform(self, sim):
        sim.press("cab")
        sim.controls.walk = -1.0
        run(sim, 120.0)
        low, high = sim.walk_range()
        assert sim.driver.x == pytest.approx(low)
        sim.controls.walk = 1.0
        run(sim, 120.0)
        assert sim.driver.x == pytest.approx(high)

    def test_must_be_near_the_cab_to_get_back_in(self, sim):
        sim.press("cab")
        sim.controls.walk = -1.0
        run(sim, 3.0)
        sim.controls.walk = 0.0
        sim.press("cab")
        assert sim.driver.is_outside
        assert sim.events.last("cab_refused").reason == "too_far"

    def test_the_train_stays_put_while_the_driver_is_outside(self, sim):
        open_doors_and_leave(sim)
        sim.press("cab")
        run(sim, 4.0, lever=1.0)
        assert sim.train.is_stopped and sim.train.traction_lock == "driver"

    def test_doors_cannot_be_operated_from_the_platform(self, sim):
        sim.press("cab")
        sim.press("doors_open")
        assert sim.doors.is_closed
        assert sim.events.last("doors_refused").reason == "driver_outside"

    def test_action_reports_the_nearest_actor(self, sim):
        sim.press("cab")
        cat = sim.stage.add_actor(Actor("cat", sim.driver.x - 1.0))
        sim.driver.give("cat food")
        sim.press("action")
        event = sim.events.last("driver_action")
        assert event.target is cat and event.item == "cat food" and not event.in_cab

    def test_action_with_nothing_nearby(self, sim):
        sim.press("cab")
        sim.stage.add_actor(Actor("cat", sim.driver.x - 30.0))
        sim.press("action")
        assert sim.events.last("driver_action").target is None

    def test_using_follows_the_action_button(self, sim):
        sim.controls.action = True
        run(sim, 0.1)
        assert not sim.driver.using, "in the cab the action button does nothing"
        sim.press("cab")
        run(sim, 0.1)
        assert sim.driver.using


class TestButtonsAndDialogs:
    def test_every_button_is_announced(self, sim):
        sim.press("call_police")
        event = sim.events.last("button_pressed")
        assert event.button == "call_police" and event.in_cab

    def test_horn(self, sim):
        sim.press("horn")
        assert sim.events.count("horn") == 1
        sim.press("cab")
        sim.press("horn")
        assert sim.events.count("horn") == 1, "no horn from the platform"

    def test_choice_keys_answer_the_dialog(self, sim):
        answers = []
        sim.stage.show_dialog(Dialog("Pick", ["a", "b", "c"], on_choice=answers.append))
        sim.press("choice_3")
        assert answers == [2]
        event = sim.events.last("dialog_answered")
        assert event.choice == 2 and event.text == "c"

    def test_button_dialog(self, sim):
        pressed = []
        sim.stage.show_dialog(Dialog("Call!", button="call_fire", on_choice=pressed.append))
        sim.press("call_police")
        assert pressed == []
        sim.press("call_fire")
        assert pressed == [0]

    def test_dialog_timeout_is_announced(self, sim):
        sim.stage.show_dialog(Dialog("Quick!", ["a"], timeout=1.0))
        run(sim, 1.5)
        assert sim.events.count("dialog_timed_out") == 1
        assert sim.stage.dialog is None

    def test_a_pausing_dialog_stops_the_clock(self, sim):
        dialog = sim.stage.show_dialog(Dialog("Read this", pause=True))
        before = sim.time
        run(sim, 5.0)
        assert sim.paused and sim.time == before
        dialog.choose(0)
        sim.stage.update_dialog(0.0)
        run(sim, 1.0)
        assert not sim.paused and sim.time > before

    def test_nothing_happens_after_the_run_is_over(self, sim):
        sim.finish("test")
        count = len(sim.events.history)
        sim.press("doors_open")
        assert len(sim.events.history) == count
        sim.finish("again")
        assert sim.finish_reason == "test"
