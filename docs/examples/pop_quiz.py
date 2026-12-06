"""Scenario: the control centre tests how well you know your line."""

from metrosim.api import Scenario


class PopQuiz(Scenario):
    title = "Pop quiz"
    description = "The control centre asks which station comes after the next one."
    trigger = "tunnel"  # start while the train is rolling between two stations

    def can_start(self, game):
        # The question needs a station after the next one.
        return game.stations_left >= 2

    def start(self, game):
        stations = game.line.stations
        self.right = stations[game.next_station.index + 1].name
        wrong = [station.name for station in stations if station.name != self.right]
        answers = game.random.sample(wrong, min(3, len(wrong))) + [self.right]
        game.random.shuffle(answers)
        game.sound("radio")
        game.dialog(
            f"Quick check, driver: which station comes after {game.next_station.name}?",
            answers,
            title="Control centre",
            timeout=12,
            on_choice=self.answered,
            on_timeout=self.too_slow,
        )

    def answered(self, game, answer):
        if answer == self.right:
            self.succeed(60, "Correct! You know your line.")
        else:
            self.fail(10, f"No - it is {self.right}. Study the map!")

    def too_slow(self, game):
        self.finish("Never mind. Keep your eyes on the track.")
