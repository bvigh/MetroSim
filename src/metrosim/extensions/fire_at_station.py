"""Scenario: a fire on the platform.

A rubbish bin on the platform is burning.  The driver has to

1. call the fire brigade (a button of the driver's desk, against the clock),
2. take the extinguisher, leave the cab and walk to the fire,
3. hold the action button until the fire is out.

If the driver is too slow the fire brigade does the job - no points for that.

New things in this example:

* ``game.ask_button()`` - a dialog that waits for one particular button,
* ``update()`` - code that runs many times per second,
* ``game.driver.using`` - is the action button held down?
* ``self.fail()`` - ending a scenario badly.
"""

from metrosim.api import Scenario

#: After this many seconds the fire brigade arrives.
BRIGADE_ARRIVES_AFTER = 70


class FireAtStation(Scenario):
    title = "Fire at the station"
    description = "A bin is burning on the platform. Call the fire brigade and put it out."
    trigger = "station"

    def start(self, game):
        # ``size`` is how big the fire is: 1.0 is a proper blaze.
        x = game.train.position - game.random.uniform(11, 17)
        self.fire = game.spawn("fire", x=x, size=0.6, depth=0.45)
        self.brigade_on_its_way = False

        game.hold_train("fire")  # nobody leaves while the platform burns
        game.sound("alarm")
        game.say("Fire! FIRE!", style="shout")
        game.ask_button(
            "call_fire",
            "A bin is on fire on the platform! Call the fire brigade!",
            title="FIRE",
            timeout=12,
            on_press=self.fire_brigade_called,
            on_timeout=self.somebody_else_called,
        )
        game.after(BRIGADE_ARRIVES_AFTER, self.fire_brigade_arrives)

    # ---- step 1: the phone call -------------------------------------------
    def fire_brigade_called(self, game):
        game.score.add(40, "Called the fire brigade quickly", "scenario")
        game.radio(
            "We are on our way! Until then: use the extinguisher from your cab.",
            speaker="Fire brigade",
        )
        self.hand_out_extinguisher(game)

    def somebody_else_called(self, game):
        game.radio("A passenger called the fire brigade for you. Now grab the extinguisher!")
        self.hand_out_extinguisher(game)

    def hand_out_extinguisher(self, game):
        self.brigade_on_its_way = True
        game.driver.give("fire extinguisher")
        game.objective(
            "Leave the cab, walk to the fire and hold the action button", target=self.fire
        )

    # ---- step 2: fighting the fire ----------------------------------------
    def update(self, game, dt):
        fire = self.fire
        driver = game.driver
        spraying = (
            driver.using and driver.has("fire extinguisher") and driver.is_near(fire, distance=3.0)
        )
        if spraying:
            fire.size -= 0.25 * dt
            fire.state = "sprayed"
        else:
            # A fire that nobody fights slowly grows.
            fire.size = min(1.5, fire.size + 0.02 * dt)
            fire.state = "burning"

        if fire.size <= 0.05:
            self.fire_is_out(game)

    def fire_is_out(self, game):
        self.fire.remove()
        game.effect("smoke", self.fire, duration=4)
        game.sound("cheer")
        game.say("Our hero!")
        points = max(80, 220 - 2 * int(self.elapsed))
        self.succeed(points, "The fire is out. Get back in the cab - well done!")

    # ---- the driver was too slow --------------------------------------------
    def fire_brigade_arrives(self, game):
        game.sound("siren")
        firefighter = game.spawn("firefighter", x=self.fire.x - 22, state="run")
        firefighter.say("Stand back!")
        firefighter.walk_to(self.fire.x - 1.5, speed=5, then=self.fire_brigade_wins)

    def fire_brigade_wins(self, game):
        self.fire.remove()
        game.effect("smoke", self.fire, duration=4)
        self.fail(40, "The fire brigade had to put out the fire for you.")
