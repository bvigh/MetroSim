"""Scenario: the station master is a cat, and it is hungry.

The station cat refuses to give the departure signal until it has been fed.
The driver has to step out of the cab, walk up to the cat and press the
action button.

This is a good first scenario to read.  It shows:

* ``start()`` - setting the scene,
* ``game.spawn()`` - putting an actor into the world,
* ``on_driver_action()`` - reacting to one particular event,
* ``game.after()`` - doing something a little later,
* ``self.succeed()`` - ending the scenario and giving points.
"""

from metrosim.api import Scenario

MEOWS = [
    "Meow! I'm STARVING!",
    "No breakfast, no departure.",
    "Meeeooow?",
    "I am the station master. Feed me.",
]


class HungryCat(Scenario):
    title = "Hungry cat"
    description = "The station cat will not let the train leave until it has been fed."
    trigger = "station"  # start when the doors have opened at a station
    chance = 1.5  # a bit more likely than other scenarios

    def start(self, game):
        # Put the cat on the platform, a few metres behind the driver's cab.
        self.cat = game.spawn("cat", label="Station master")
        self.cat.say("Meow! I'm STARVING!")
        self.fed = False

        # The cat is in charge: the signal stays red and the train stays put.
        self.signal = game.next_signal
        game.set_signal(self.signal, "red")
        game.hold_train("cat")

        game.sound("meow")
        game.radio(
            "The station master - a cat - won't let you leave until it is fed. "
            "Take the cat food from your lunch box, step out and feed it!"
        )
        game.driver.give("cat food")
        game.objective("Leave the cab and feed the cat", target=self.cat)

        # Until it is fed, the cat complains every few seconds.
        game.every(6, self.complain)

    def complain(self, game):
        if not self.fed:
            self.cat.say(game.random.choice(MEOWS))
            game.sound("meow")

    def on_driver_action(self, game, event):
        """The player pressed the action button."""
        if self.fed or event.in_cab:
            return
        if event.target is not self.cat:
            game.say("I have to get closer to the cat.", who=game.driver, style="thought")
            return

        self.fed = True
        game.driver.take_item()
        self.cat.state = "eat"
        self.cat.say("Nom nom nom...")
        game.sound("purr")
        game.objective("Get back into the cab")
        game.after(3, self.cat_is_happy)

    def cat_is_happy(self, game):
        self.cat.state = "walk"
        self.cat.say("Purrr. Departure authorised!")
        game.set_signal(self.signal, "green")
        game.release_train("cat")
        # The cat strolls away; the scenario ends when it is gone.
        self.cat.walk_to(self.cat.x - 12, speed=1.8, then=self.cat_is_gone)

    def cat_is_gone(self, game):
        # Quick drivers earn more: 200 points minus 2 for every second it took.
        points = max(60, 200 - 2 * int(self.elapsed))
        self.succeed(points, "The station master is fed. You may depart.")
