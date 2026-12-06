"""A starting point for your own extension.

Copy this file, give the copy a name without the underscore at the front
(for example ``party_train.py``) and change it.  Files that start with an
underscore are not loaded by the game - that is why this one can stay here.

Then start the game from the folder above this one and press F5 after every
change.  The guide is in docs/extension-guide.md.
"""

from metrosim.api import Scenario, on


# --- 1. a small reaction to something that happens --------------------------
@on("horn")
def answer_the_horn(game, event):
    game.say("Toot toot!")


# --- 2. a little story ---------------------------------------------------------
class MyFirstScenario(Scenario):
    title = "My first scenario"
    description = "Say here in one sentence what happens."
    trigger = "station"  # or "departure", "tunnel", "manual"

    def start(self, game):
        self.visitor = game.spawn("person", label="Visitor")
        self.visitor.say("Change me!")
        game.after(8, self.the_end)

    def the_end(self, game):
        self.succeed(10, "That was my first scenario.")
