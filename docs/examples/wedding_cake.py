"""Scenario: a passenger with a wedding cake - drive like on eggs."""

from metrosim.api import Scenario


class WeddingCake(Scenario):
    title = "Wedding cake"
    description = "A five-storey cake is on board. No jolts until the next station!"
    trigger = "departure"  # start when the doors are about to close
    pauses_timetable = False  # this story costs no time, so the timetable stays as it is

    #: How many jolts the cake survives.
    WOBBLES = 2

    def start(self, game):
        self.wobbles_left = self.WOBBLES
        self.baker = game.spawn("person", x=game.train.position - 8, lane="train", label="Baker")
        self.baker.say("Careful! This cake took me three days!")
        game.objective("Drive gently to the next station")

    def on_harsh_braking(self, game, event):
        self.wobble(game)

    def on_harsh_acceleration(self, game, event):
        self.wobble(game)

    def wobble(self, game):
        self.wobbles_left -= 1
        if self.wobbles_left > 0:
            self.baker.say("It wobbles! IT WOBBLES!", style="shout")
            return
        game.effect("confetti", self.baker, lane="train", on_train=True, duration=4)
        game.sound("crash")
        self.baker.say("My cake...")
        self.fail(50, "Splat. The wedding will have to do with biscuits.")

    def on_station_arrived(self, game, event):
        self.baker.say("Thank you, driver!")
        self.succeed(90 + 30 * self.wobbles_left, "The cake arrived in one piece.")
