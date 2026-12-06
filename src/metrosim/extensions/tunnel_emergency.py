"""Scenario: an emergency in the tunnel.

Track workers are still on the line ahead.  The control centre switches a
signal to red and the driver must bring the train to a stand in front of it.

New things in this example:

* ``can_start()`` - only start when the situation is right,
* ``game.add_signal()`` - a temporary signal in the tunnel,
* ``game.score.mute()`` - no penalty for the hard braking we are asking for,
* an ``on_<event name>`` method for a rule violation (passing the red signal).
"""

from metrosim.api import Scenario

#: How long the train has to wait at the signal, in seconds.
WAIT = 6


def room_needed(game):
    """Metres needed to stop comfortably from the current speed."""
    train = game.train
    reaction = train.speed * 3  # three seconds to notice the message
    return train.braking_distance() * 1.3 + reaction + 40


class TunnelEmergency(Scenario):
    title = "Emergency in the tunnel"
    description = "Workers on the track! Stop before the red signal."
    trigger = "tunnel"  # start while the train is rolling between two stations

    def can_start(self, game):
        # There must be enough tunnel left to stop, and some speed to make it exciting.
        enough_room = game.distance_to_next_station > room_needed(game) + 150
        return enough_room and game.train.speed_kmh > 30

    def start(self, game):
        self.signal = game.add_signal(room_needed(game), "red")
        self.waited = 0.0
        self.cleared = False

        # Two workers on the track a little beyond the signal.
        beyond = self.signal.position
        self.workers = [
            game.spawn("worker", x=beyond + 7, lane="track"),
            game.spawn("worker", x=beyond + 10, lane="track", facing=-1),
        ]

        game.score.mute("comfort", 40)  # braking hard is the right thing to do now
        game.sound("alarm")
        game.radio("EMERGENCY! Workers on the track ahead. Stop before the red signal!")
        game.objective("Stop before the red signal", target=self.signal)

    def update(self, game, dt):
        train = game.train
        if self.cleared or not train.is_stopped:
            return
        self.waited += dt
        if self.waited >= WAIT:
            self.clear_the_track(game)

    def clear_the_track(self, game):
        self.cleared = True
        self.workers[0].say("All clear! Thanks for waiting.")
        self.workers[0].walk_to(self.workers[0].x + 8, speed=1.6)
        # When the second worker has left the track, the scenario is over.
        self.workers[1].walk_to(self.workers[1].x + 8, speed=1.6, then=self.track_is_clear)

    def track_is_clear(self, game):
        game.set_signal(self.signal, "green")
        # Stopping close to the signal (but never past it) earns more.
        gap = self.signal.position - game.train.position
        points = 200 if gap < 30 else 150
        self.succeed(points, "The track is clear. Thank you, driver - carry on.")

    def on_signal_passed_at_danger(self, game, event):
        """The train went past a red signal - the worst thing a driver can do."""
        if event.signal is self.signal:
            self.workers[0].say("ARE YOU CRAZY?!", style="shout")
            self.fail(0, "You passed the red signal! The workers jumped aside just in time.")
