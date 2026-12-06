"""The examples of the extension guide must really work."""

from pathlib import Path

import pytest

from metrosim.testing import Playtest, make_game

ROOT = Path(__file__).parent.parent.parent
EXAMPLES = ROOT / "docs" / "examples"
EXAMPLE_FILES = sorted(EXAMPLES.glob("*.py"))
TEMPLATE = ROOT / "extensions" / "_template.py"


def example(name: str) -> Path:
    return EXAMPLES / f"{name}.py"


def test_there_are_examples():
    names = {path.stem for path in EXAMPLE_FILES}
    assert {"hello_passengers", "stop_critics", "coffee_break", "lost_teddy"} <= names


@pytest.mark.parametrize("path", [*EXAMPLE_FILES, TEMPLATE], ids=lambda path: path.stem)
def test_every_example_loads_without_mistakes(path):
    game = make_game(extensions=[path])
    extension = game.extensions.extensions[-1]
    assert extension.ok and not game.errors
    assert extension.scenarios or extension.handlers or hasattr(extension.module, "setup")


def test_all_examples_together_survive_a_whole_trip():
    play = Playtest(extensions=EXAMPLE_FILES, level="chaos", seed=4)
    assert play.drive_until(lambda: play.sim.finished, timeout=1500)
    assert not play.game.errors


def test_hello_passengers():
    play = Playtest(extensions=[example("hello_passengers")])
    play.drive_to_next_station()
    assert "Hello, Béta tér!" in play.said


def test_stop_critics_count_only_the_sloppy_stops():
    play = Playtest(extensions=[example("stop_critics")])
    station = play.sim.line.stations[1]
    for error in (0.2, 4.0, -5.5):
        play.game.emit("doors_opened", station=station, stop_error=error, first_time=True)
        play.step()
    play.game.emit("doors_opened", station=station, stop_error=9.0, first_time=False)
    play.step()
    assert sum("That's number" in text for text in play.said) == 2
    assert play.said[-1].endswith("That's number 2!")
    play.game.end_run()
    assert play.messages[-1] == "2 sloppy stop(s). Practise!"


def test_stop_critics_praise_a_good_driver():
    play = Playtest(extensions=[example("stop_critics")])
    assert play.drive_until(lambda: play.sim.finished, timeout=1500)
    assert play.messages[-1] == "Not one sloppy stop. We are impressed!"


def test_coffee_break_sets_a_timer(monkeypatch):
    play = Playtest(extensions=[example("coffee_break")])
    monkeypatch.setattr(play.game, "chance", lambda probability: True)
    play.sim.train.speed = 10.0
    play.run(91, lever=0.3)
    assert any("coffee" in text or "lunchtime" in text or "stations" in text for text in play.said)


class TestPopQuiz:
    def start(self):
        play = Playtest(extensions=[example("pop_quiz")])
        play.drive_to_next_station()
        assert play.drive_until(lambda: play.sim.at_station is None)
        scenario = play.start_scenario("pop_quiz")
        dialog = play.game.stage.dialog
        assert dialog is not None and len(dialog.choices) == 4
        assert play.game.next_station is play.sim.line.stations[2]
        assert scenario.right == play.sim.line.stations[3].name, "the one after the next"
        assert scenario.right in dialog.choices
        return play, scenario

    def test_the_right_answer(self):
        play, scenario = self.start()
        play.answer(scenario.right)
        assert scenario.outcome == "success" and play.messages[-1].startswith("Correct!")

    def test_a_wrong_answer(self):
        play, scenario = self.start()
        wrong = next(text for text in play.game.stage.dialog.choices if text != scenario.right)
        before = play.game.score.total
        play.answer(wrong)
        assert scenario.outcome == "failure" and play.game.score.total == before - 10

    def test_no_answer(self):
        play, scenario = self.start()
        play.run(12.5)
        assert scenario.outcome == "finished"

    def test_it_does_not_start_before_the_last_station(self):
        play = Playtest(extensions=[example("pop_quiz")])
        while play.game.stations_left > 1:
            play.drive_to_next_station()
            play.drive_until(lambda: play.sim.at_station is None or play.sim.finished)
        assert play.game.director.start("pop_quiz", check=True) is None


class TestWeddingCake:
    def start(self):
        play = Playtest(extensions=[example("wedding_cake")])
        play.drive_to_next_station()
        return play, play.start_scenario("wedding_cake")

    def test_a_gentle_drive(self):
        play, scenario = self.start()
        shift = play.game.timetable.offset
        play.drive_to_next_station()
        assert scenario.outcome == "success"
        assert play.game.timetable.offset == shift, "the timetable was not moved"
        rewards = [entry for entry in play.game.score.entries if entry.category == "scenario"]
        assert rewards[-1].points == 150, "90 points and 30 for each wobble that did not happen"

    def test_two_jolts_and_the_cake_is_gone(self):
        play, scenario = self.start()
        play.game.emit("harsh_braking", deceleration=1.6)
        play.step()
        assert scenario.active and "It wobbles! IT WOBBLES!" in play.said
        play.game.emit("harsh_acceleration", acceleration=1.4)
        assert scenario.outcome == "failure"
        assert any(effect.kind == "confetti" for effect in play.game.stage.effects)
