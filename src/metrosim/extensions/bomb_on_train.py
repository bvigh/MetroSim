"""Scenario: a bomb that goes off if the train slows down.

An anonymous caller claims there is a bomb on board that explodes when the
train drops below a certain speed.  The driver should call the police and
then keep rolling - straight through the next stations - until the bomb squad
has switched the bomb off by remote control.

(It is only a glitter bomb.  But nobody wants to be covered in glitter.)

New things in this example:

* ``game.run_express()`` - changing the rules: stations are passed without stopping,
* ``game.speed_marker()`` - a mark on the speedometer,
* updating the objective text in ``update()``,
* class attributes as settings that are easy to tweak.
"""

from metrosim.api import Scenario


class BombOnTrain(Scenario):
    title = "Bomb on the train"
    description = "Don't slow down! Run through the next stations until the bomb is defused."
    trigger = "tunnel"
    chance = 0.6  # rarer than the other scenarios

    #: The bomb goes off below this speed (km/h).
    MINIMUM_SPEED = 30
    #: The bomb squad needs this many stations to defuse it.
    STATIONS_TO_PASS = 2

    def can_start(self, game):
        # The train must be fast enough, and the line long enough to end with a normal stop.
        enough_stations = game.stations_left > self.STATIONS_TO_PASS
        return enough_stations and game.train.speed_kmh > self.MINIMUM_SPEED + 15

    def start(self, game):
        self.armed = True
        self.passed = 0
        self.police_called = False

        # Never ask for more than the speed limits ahead allow.
        lowest_limit = game.line.lowest_limit_ahead(game.train.position, self.STATIONS_TO_PASS + 1)
        self.minimum = min(self.MINIMUM_SPEED, lowest_limit - 12)

        self.bomb = game.spawn("bomb", x=game.train.position - 11, lane="train")
        game.run_express(self.STATIONS_TO_PASS)
        game.speed_marker(self.minimum, "BOMB")
        game.sound("phone")
        game.radio(
            f"There is a BOMB on your train. Go slower than {self.minimum:.0f} km/h and... BOOM! "
            "Have a nice day.",
            speaker="Unknown caller",
        )
        game.ask_button(
            "call_police",
            "Bomb threat! Call the police!",
            title="BOMB ON BOARD",
            timeout=20,
            on_press=self.police_take_over,
            on_timeout=self.police_call_you,
        )

    def police_take_over(self, game):
        self.police_called = True
        game.score.add(50, "Called the police about the bomb", "scenario")
        game.radio(
            f"Keep above {self.minimum:.0f} km/h and do NOT stop at the next "
            f"{self.STATIONS_TO_PASS} stations. Our bomb squad is on it.",
            speaker="Police",
        )

    def police_call_you(self, game):
        game.radio(
            "A passenger told us about the bomb. Do not stop! We are working on it.",
            speaker="Police",
        )

    def update(self, game, dt):
        if not self.armed:
            return
        left = self.STATIONS_TO_PASS - self.passed
        game.objective(
            f"Stay above {self.minimum:.0f} km/h! "
            f"Run through {left} more station(s) without stopping."
        )
        if game.train.speed_kmh < self.minimum:
            self.explode(game)

    def on_station_passed(self, game, event):
        """The train ran through a station without stopping (as the police asked)."""
        self.passed += 1
        if self.passed >= self.STATIONS_TO_PASS:
            self.defuse(game)

    def defuse(self, game):
        self.armed = False
        self.bomb.remove()
        game.sound("cheer")
        points = 300 if self.police_called else 220
        self.succeed(
            points, "Bomb squad: the bomb is switched off. Stop at the next station as usual!"
        )

    def explode(self, game):
        self.armed = False
        self.bomb.remove()
        game.effect("explosion", self.bomb, lane="train", on_train=True, duration=1.2)
        game.effect("confetti", self.bomb, lane="train", on_train=True, duration=5)
        game.shake(strength=2.0, duration=1.2)
        game.sound("explosion")
        game.say("We are covered in GLITTER!", style="shout", where="train")
        self.fail(300, "BOOM! It was a glitter bomb. The cleaning crew will never forgive you.")
