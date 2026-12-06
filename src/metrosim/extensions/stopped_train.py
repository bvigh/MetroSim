"""Scenario: another train is stuck in the tunnel ahead.

The signal at the end of the platform shows yellow ("caution"), the next one
shows red.  The driver has to stop at the red signal and wait until the train
in front has moved away.

New things in this example:

* ``game.signals_ahead()`` and ``game.set_signal()`` - using the line's own signals,
* a *solid* actor on the track: running into it is a crash,
* moving an actor yourself in ``update()``.
"""

from metrosim.api import Scenario

#: Seconds the driver has to wait at the red signal.
WAIT = 8
#: How far beyond the red signal the tail of the other train is, in metres.
GAP = 10


class StoppedTrainAhead(Scenario):
    title = "Train ahead"
    description = "The train in front is stuck. Stop at the red signal and wait."
    trigger = "departure"  # start when the door buzzer sounds at a station

    def can_start(self, game):
        # We need two signals before the next station: one for yellow, one for red.
        signals = game.signals_ahead(2)
        if len(signals) < 2 or game.next_station is None:
            return False
        red = signals[1]
        return red.kind == "block" and red.position + 120 < game.next_station.platform_start

    def start(self, game):
        self.yellow, self.red = game.signals_ahead(2)
        game.set_signal(self.yellow, "yellow")
        game.set_signal(self.red, "red")

        # ``x`` is the tail of the other train; it is as long as ours.
        self.other = game.spawn(
            "train",
            x=self.red.position + GAP,
            lane="track",
            solid=True,
            length=game.train.length,
            label="the train ahead",
        )
        self.waited = 0.0
        self.leaving = False

        game.radio("The train ahead of you is held in the tunnel. Expect a red signal!")
        game.objective("Stop before the red signal and wait", target=self.red)

    def update(self, game, dt):
        train = game.train
        gap = self.red.position - train.position

        if not self.leaving:
            waiting_at_signal = train.is_stopped and 0 < gap < 120
            if waiting_at_signal:
                self.waited += dt
            # Nobody waits forever: after two minutes the other train leaves anyway.
            if self.waited >= WAIT or self.elapsed > 120:
                self.leaving = True
                game.radio("The train ahead is moving again. Wait for the green signal.")
            return

        # The other train pulls away, faster and faster.
        self.other.velocity = min(15.0, self.other.velocity + 0.9 * dt)
        if self.other.x > self.red.position + 150:
            game.set_signal(self.red, "green")
            game.set_signal(self.yellow, "green")
            points = 150 if self.waited >= WAIT else 60
            self.succeed(points, "The line is clear again. Carry on!")

    def on_signal_passed_at_danger(self, game, event):
        if event.signal is self.red:
            self.fail(0, "You passed the red signal with a train right in front of you!")

    def on_collision(self, game, event):
        game.say("We hit the other train!!", style="shout", where="train")
        self.fail(100, "You ran into the train ahead. Luckily you were slow.")
