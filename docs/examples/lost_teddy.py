"""Scenario: somebody left a teddy bear on the platform."""

from metrosim.api import Scenario


class LostTeddy(Scenario):
    title = "Lost teddy"
    description = "A teddy bear sits alone on the platform. Bring it to the cab."
    trigger = "station"  # start when the doors have opened at a station

    def start(self, game):
        self.teddy = game.spawn("teddy", label="Teddy")
        self.picked_up = False
        game.hold_train("teddy")  # the train waits until this is sorted out
        game.radio("A child has lost a teddy bear at your station. Please bring it along!")
        game.objective("Leave the cab and pick up the teddy", target=self.teddy)

    def on_driver_action(self, game, event):
        """The player pressed the action button."""
        if self.picked_up:
            return
        if event.target is not self.teddy:
            game.say("I have to get closer.", who=game.driver, style="thought")
            return
        self.picked_up = True
        self.teddy.remove()
        game.driver.give("teddy")
        game.sound("click")
        game.objective("Take the teddy back to the cab")

    def on_driver_entered_cab(self, game, event):
        if self.picked_up:
            game.sound("cheer")
            self.succeed(80, "The teddy rides in the cab. Its owner will be so happy!")
