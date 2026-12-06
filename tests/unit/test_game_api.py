"""Tests for the ``Game`` object - the things an extension can see and do."""

import pytest

from metrosim.api import Game, Scenario
from metrosim.core.sim import Simulation
from metrosim.testing import STEP, make_game, make_line


def advance(game: Game, seconds: float) -> None:
    for _ in range(round(seconds / STEP)):
        game.update(STEP)


@pytest.fixture
def game() -> Game:
    game = make_game()
    game.start()
    return game


def seen(game: Game, name: str) -> list:
    """Collect all events called ``name`` from now on."""
    events: list = []
    game.events.subscribe(name, events.append)
    return events


class TestLooking:
    def test_the_parts_of_the_world(self, game):
        sim = game.sim
        assert game.train is sim.train
        assert game.doors is sim.doors
        assert game.driver is sim.driver
        assert game.line is sim.line
        assert game.passengers is sim.passengers
        assert game.score is sim.score
        assert game.stage is sim.stage
        assert game.events is sim.events
        assert game.timetable is sim.timetable
        assert game.random is sim.rng

    def test_time(self, game):
        assert game.time == 0.0
        advance(game, 2.0)
        assert game.time == pytest.approx(2.0)
        assert game.clock_text == "08:00:02"

    def test_stations(self, game):
        line = game.line
        assert game.station is line.origin
        assert game.next_station is line.origin, "not served yet: the doors have not been open"
        assert game.stations_left == len(line.stations)
        assert game.distance_to_next_station == 0.0
        assert game.speed_limit == line.speed_limit_kmh

    def test_at_the_end_of_the_line_there_is_no_next_station(self, game):
        game.sim.station_index = len(game.line.stations)
        assert game.next_station is None
        assert game.stations_left == 0
        assert game.distance_to_next_station == 0.0

    def test_signals(self, game):
        first, second = game.signals_ahead(2)
        assert game.next_signal is first
        assert game.train.position < first.position < second.position
        assert len(game.signals_ahead(1)) == 1

    def test_nearest_door(self, game):
        doors = game.train.door_positions()
        assert game.nearest_door(doors[0] + 0.4) == doors[0]
        actor = game.spawn("cat", x=doors[-1] - 0.3)
        assert game.nearest_door(actor) == doors[-1]

    def test_chance(self, game):
        assert not any(game.chance(0.0) for _ in range(50))
        assert all(game.chance(1.0) for _ in range(50))

    def test_repr_is_readable(self, game):
        assert "T1" in repr(game) and "08:00:00" in repr(game)


class TestSpeaking:
    def test_say_with_a_speaker(self, game):
        bubble = game.say("Next stop: lunch.", who=game.driver, style="thought")
        assert game.driver.bubble is bubble
        assert bubble.text == "Next stop: lunch." and bubble.style == "thought"

    def test_say_picks_a_passenger_near_the_cab(self, game):
        game.say("Nice weather down here.")
        speakers = [person for person in game.passengers.people if person.bubble is not None]
        assert len(speakers) == 1
        assert abs(speakers[0].x - game.train.position) < 25

    def test_say_from_inside_the_train(self, game):
        game.say("Are we there yet?", where="train")
        assert [voice.bubble.text for voice in game.stage.voices] == ["Are we there yet?"]
        assert 0 < game.stage.voices[0].offset < game.train.length

    def test_say_falls_back_to_the_train_in_the_tunnel(self, game):
        game.train.position += 300.0
        assert game.say("Dark in here.") is not None
        assert len(game.stage.voices) == 1
        assert game.say("Anybody?", where="platform") is None

    def test_radio(self, game):
        heard = seen(game, "radio_message")
        message = game.radio("Mind the gap.", speaker="Station")
        assert game.stage.current_message is message
        assert (message.text, message.speaker) == ("Mind the gap.", "Station")
        assert heard[0].text == "Mind the gap." and heard[0].speaker == "Station"

    def test_dialog_answer_calls_back_with_the_game_and_the_text(self, game):
        answers = []
        opened = seen(game, "dialog_opened")
        answered = seen(game, "dialog_answered")
        dialog = game.dialog(
            "Tea or coffee?",
            ["Tea", "Coffee"],
            title="Break",
            on_choice=lambda g, answer: answers.append((g, answer)),
        )
        assert game.stage.dialog is dialog and opened[0].dialog is dialog
        game.press("choice_2")
        assert answers == [(game, "Coffee")]
        assert answered[0].text == "Coffee" and answered[0].choice == 1
        advance(game, 0.1)
        assert game.stage.dialog is None

    def test_dialog_timeout(self, game):
        late = []
        timed_out = seen(game, "dialog_timed_out")
        game.dialog("Quick!", ["Yes"], timeout=1.0, on_timeout=late.append)
        advance(game, 0.9)
        assert late == []
        advance(game, 0.3)
        assert late == [game]
        assert len(timed_out) == 1
        assert game.stage.dialog is None

    def test_a_pausing_dialog_freezes_the_game(self, game):
        game.dialog("Read this carefully.", ["OK"], pause=True)
        advance(game, 3.0)
        assert game.time == 0.0 and game.sim.paused
        game.press("choice_1")
        advance(game, 1.0)
        assert game.time == pytest.approx(1.0, abs=0.05)

    def test_ask_button_waits_for_that_button(self, game):
        pressed = []
        dialog = game.ask_button("call_fire", "Call them!", on_press=pressed.append)
        assert dialog.kind == "button" and dialog.button == "call_fire"
        game.press("horn")
        game.press("choice_1")
        assert pressed == [] and not dialog.done
        game.press("call_fire")
        assert pressed == [game] and dialog.done

    def test_ask_button_timeout(self, game):
        late = []
        game.ask_button("call_police", "Call!", timeout=0.5, on_timeout=late.append)
        advance(game, 0.7)
        assert late == [game]

    def test_ask_button_rejects_unknown_buttons(self, game):
        with pytest.raises(ValueError, match="call_police"):
            game.ask_button("call_mum", "Hello?")

    def test_objective(self, game):
        cat = game.spawn("cat")
        game.objective("Feed the cat", target=cat)
        assert game.stage.objective.text == "Feed the cat"
        assert game.stage.objective.target_x == cat.x
        game.clear_objective()
        assert game.stage.objective is None

    def test_log(self, game, capsys):
        game.log("speed is", 42)
        assert game.log_lines[-1].endswith("speed is 42")
        assert "speed is 42" in capsys.readouterr().out


class TestWorld:
    def test_spawn_puts_an_actor_where_the_player_can_see_it(self, game):
        spawned = seen(game, "actor_spawned")
        cat = game.spawn("cat", label="Station master", lives=9)
        assert cat in game.stage.actors and spawned[0].actor is cat
        assert 7 <= game.train.position - cat.x <= 15
        assert cat.lane == "platform" and cat.label == "Station master"
        assert cat.data == {"lives": 9}

    def test_spawn_on_the_train_rides_along(self, game):
        bomb = game.spawn("bomb", x=game.train.position - 10, lane="train")
        game.train.position += 50.0
        advance(game, 0.1)
        assert bomb.x == pytest.approx(game.train.position - 10)

    def test_walk_callbacks_get_the_game(self, game):
        arrived = []
        cat = game.spawn("cat", x=100.0)
        cat.walk_to(101.0, speed=5.0, then=arrived.append)
        advance(game, 1.0)
        assert arrived == [game]

    def test_effect(self, game):
        shown = seen(game, "effect")
        cat = game.spawn("cat", x=123.0)
        effect = game.effect("smoke", cat, duration=2.0, colour="grey")
        assert effect in game.stage.effects and shown[0].kind == "smoke"
        assert effect.x == 123.0 and effect.data == {"colour": "grey"}
        advance(game, 2.2)
        assert effect not in game.stage.effects

    def test_effect_on_the_train_moves_with_it(self, game):
        effect = game.effect("confetti", on_train=True, duration=10)
        offset = game.train.position - effect.x
        game.train.position += 30.0
        advance(game, 0.1)
        assert game.train.position - effect.x == pytest.approx(offset)

    def test_shake(self, game):
        game.shake(strength=2.0, duration=1.0)
        assert game.stage.shake == pytest.approx(2.0)

    def test_sound_is_an_event(self, game):
        sounds = seen(game, "sound")
        game.sound("meow")
        assert [event.sound for event in sounds] == ["meow"]

    def test_speed_marker(self, game):
        game.speed_marker(30, "BOMB")
        assert game.stage.speed_marker == (30.0, "BOMB")
        game.speed_marker(None)
        assert game.stage.speed_marker is None


class TestTheLine:
    def test_set_signal(self, game):
        changed = seen(game, "signal_changed")
        signal = game.next_signal
        game.set_signal(signal, "red")
        game.set_signal(signal, "red")  # no change, no event
        assert signal.is_red and len(changed) == 1
        game.set_signal(None, "green")  # "no signal" is quietly ignored
        with pytest.raises(ValueError):
            game.set_signal(signal, "purple")

    def test_add_and_remove_a_temporary_signal(self, game):
        count = len(game.line.signals)
        signal = game.add_signal(3.0, "red")
        assert signal.kind == "temporary"
        assert signal.position == pytest.approx(game.train.position + 3.0)
        assert game.next_signal is signal
        game.remove_signal(signal)
        assert len(game.line.signals) == count

    def test_hold_train_blocks_traction(self, game):
        refused = seen(game, "traction_refused")
        game.hold_train("cat")
        game.sim.controls.lever = 1.0
        advance(game, 2.0)
        assert game.train.is_stopped
        assert [event.reason for event in refused] == ["cat"]
        game.release_train("cat")
        advance(game, 2.0)
        assert game.train.is_moving

    def test_run_express_and_extra_time(self, game):
        game.run_express(2)
        assert game.sim.express_stations == 2
        before = game.timetable.arrival(1)
        game.give_extra_time(30)
        assert game.timetable.arrival(1) == before + 30

    def test_end_run(self, game):
        finished = seen(game, "run_finished")
        game.end_run("out of coffee")
        assert game.sim.finished and finished[0].reason == "out of coffee"

    def test_press_works_like_the_player(self, game):
        honks = seen(game, "horn")
        game.press("horn")
        assert len(honks) == 1


class TestTimers:
    def test_after_calls_once(self, game):
        calls = []
        game.after(1.0, calls.append)
        advance(game, 0.9)
        assert calls == []
        advance(game, 0.2)
        assert calls == [game]
        advance(game, 3.0)
        assert calls == [game]

    def test_every_repeats_until_cancelled(self, game):
        calls = []
        timer = game.every(0.5, calls.append)
        advance(game, 1.75)
        assert len(calls) == 3
        timer.cancel()
        advance(game, 2.0)
        assert len(calls) == 3

    def test_every_needs_a_positive_interval(self, game):
        with pytest.raises(ValueError):
            game.every(0, print)

    def test_a_cancelled_timer_never_fires(self, game):
        calls = []
        game.after(0.5, calls.append).cancel()
        advance(game, 1.0)
        assert calls == []

    def test_timers_stand_still_while_the_game_is_paused(self, game):
        calls = []
        game.after(0.5, calls.append)
        game.dialog("Wait.", ["OK"], pause=True)
        advance(game, 2.0)
        assert calls == []


class TestEvents:
    def test_on_calls_the_handler_with_game_and_event(self, game):
        calls = []
        game.on("horn", lambda g, event: calls.append((g, event.name)))
        game.press("horn")
        assert calls == [(game, "horn")]

    def test_emit_your_own_events(self, game):
        calls = []
        game.on("cat_fed", lambda g, event: calls.append(event.snack))
        event = game.emit("cat_fed", snack="tuna")
        assert calls == ["tuna"] and event.name == "cat_fed"


class Busy(Scenario):
    """A scenario that uses everything that has to be cleaned up afterwards."""

    title = "Busy"
    trigger = "manual"

    def start(self, game):
        self.calls = []
        self.cat = game.spawn("cat")
        self.statue = game.spawn("statue", keep=True)
        game.dialog("Still there?", ["Yes"])
        game.objective("Do things", target=self.cat)
        game.after(1.0, lambda g: self.calls.append("after"))
        game.every(0.5, lambda g: self.calls.append("every"))
        game.on("horn", lambda g, event: self.calls.append("horn"))
        game.hold_train("busy")
        self.signal = game.add_signal(100.0)
        game.speed_marker(40, "BUSY")
        game.effect("smoke", self.cat, duration=5)


class TestCleaningUpAfterAScenario:
    def test_everything_a_scenario_made_disappears_with_it(self, game):
        scenario = game.director.start(Busy)
        advance(game, 0.1)
        assert game.sim.holds == {"busy"} and scenario.signal in game.line.signals

        scenario.finish()
        advance(game, 3.0)
        game.press("horn")

        assert not scenario.cat.alive, "actors leave with their scenario"
        assert scenario.statue.alive, "... unless they were spawned with keep=True"
        assert game.stage.dialog is None
        assert game.stage.objective is None
        assert scenario.calls == [], "timers and handlers are gone"
        assert game.sim.holds == set()
        assert scenario.signal not in game.line.signals
        assert game.stage.speed_marker is None

    def test_things_made_outside_a_scenario_stay(self, game):
        dog = game.spawn("dog")
        calls = []
        game.every(0.5, calls.append)
        scenario = game.director.start(Busy)
        scenario.finish()
        advance(game, 1.2)
        assert dog.alive and len(calls) == 2

    def test_effects_are_left_to_play_out(self, game):
        scenario = game.director.start(Busy)
        scenario.finish()
        advance(game, 0.2)
        assert [effect.kind for effect in game.stage.effects] == ["smoke"]


class TestMistakesInExtensions:
    def broken(self, game, event):
        raise RuntimeError("oops")

    def test_a_broken_handler_does_not_stop_the_game(self, capsys):
        game = make_game(strict=False)
        problems = seen(game, "extension_error")
        calls = []
        game.on("horn", self.broken)
        game.on("horn", lambda g, event: calls.append("still works"))
        game.press("horn")
        advance(game, 0.5)

        assert calls == ["still works"]
        assert len(game.errors) == 1 and problems[0].error is game.errors[0]
        problem = game.errors[0]
        assert problem.message == "RuntimeError: oops"
        assert problem.source.startswith("test_game_api.py, line ")
        assert "Traceback" in problem.details
        assert "oops" in capsys.readouterr().err

    def test_a_broken_timer_is_reported_too(self, capsys):
        game = make_game(strict=False)
        game.after(0.1, lambda g: 1 / 0)
        advance(game, 0.5)
        assert [problem.message for problem in game.errors] == [
            "ZeroDivisionError: division by zero"
        ]

    def test_a_broken_scenario_is_stopped(self, capsys):
        class Broken(Scenario):
            def update(self, game, dt):
                raise ValueError("my mistake")

        game = make_game(strict=False)
        scenario = game.director.start(Broken)
        advance(game, 0.2)
        assert game.director.active is None
        assert scenario.outcome == "finished"
        assert len(game.errors) == 1

    def test_strict_mode_lets_tests_fail_loudly(self):
        game = make_game(strict=True)
        game.on("horn", self.broken)
        with pytest.raises(RuntimeError, match="oops"):
            game.press("horn")

    def test_a_game_can_be_made_from_a_simulation(self):
        game = Game(Simulation(make_line(stations=2), seed=3), level="calm")
        assert game.director.level == "calm" and not game.strict
