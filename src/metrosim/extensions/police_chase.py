"""Scenario: a thief jumps on the train at the last second.

Just as the door buzzer sounds, a thief sprints along the platform and
squeezes through the closing doors - leaving two police officers behind.
After departure the driver should call the police and tell them, quickly,
which station comes next.  If the answer is right, the officers are waiting
there.

There is a second way to win: reopen the doors before leaving, and the
officers catch the thief on the spot.

New things in this example:

* ``actor.walk_to(..., then=...)`` - do something when an actor arrives,
* ``game.dialog()`` - a question with four answers and a countdown,
* several ``on_<event name>`` methods that together tell a longer story.
"""

from metrosim.api import Scenario


class PoliceChase(Scenario):
    title = "Police chase"
    description = "A thief boards at the last second. Call the police and name the next station."
    trigger = "departure"  # start when the door buzzer sounds at a station

    def can_start(self, game):
        return game.next_station is not None

    def start(self, game):
        self.origin = game.station
        self.thief_on_board = False
        self.officers_at_door = False
        self.police_know_where = False

        # A door of the first car, so that the player can watch the action.
        self.door = game.nearest_door(game.train.position - 9)

        self.thief = game.spawn("thief", x=self.door - 20, depth=0.9, state="run")
        self.thief.say("Hold the doors!", style="shout")
        self.thief.walk_to(self.door, speed=6.5, then=self.thief_jumps_in)

        self.officers = [
            game.spawn("police", x=self.door - 27, depth=0.85, state="run"),
            game.spawn("police", x=self.door - 29, depth=0.7, state="run"),
        ]
        self.officers[0].say("STOP! POLICE!", style="shout")
        self.officers[0].walk_to(self.door - 1.0, speed=4.5, then=self.officers_reach_the_door)
        self.officers[1].walk_to(self.door - 2.2, speed=4.5)
        game.sound("whistle")

    # ---- on the platform ----------------------------------------------------
    def thief_jumps_in(self, game):
        self.thief_on_board = True
        self.thief.state = "idle"
        self.thief.ride_train(game.train.position - self.door)
        self.thief.say("Ha! Too slow!")

    def officers_reach_the_door(self, game):
        self.officers_at_door = True
        for officer in self.officers:
            officer.state = "idle"
        if game.doors.is_open:
            self.arrest(game, 150, "The doors were still open: the officers grabbed the thief.")
        else:
            self.officers[0].say("Blast! He got away!")

    def on_doors_opened(self, game, event):
        if event.station is self.origin:
            # The doors opened again before the train left.
            if self.officers_at_door and self.thief_on_board:
                self.arrest(game, 150, "You reopened the doors and the officers got the thief.")
        else:
            self.at_the_next_station(game, event.station)

    # ---- on the way -----------------------------------------------------------
    def on_train_departed(self, game, event):
        game.ask_button(
            "call_police",
            "A thief jumped on your train! Call the police!",
            title="THIEF ON BOARD",
            timeout=15,
            on_press=self.police_answer,
            on_timeout=self.nobody_called,
        )

    def police_answer(self, game):
        # One right answer and three wrong ones, in random order.
        self.right_answer = game.next_station.name
        wrong = [
            station.name for station in game.line.stations if station.name != self.right_answer
        ]
        answers = game.random.sample(wrong, min(3, len(wrong))) + [self.right_answer]
        game.random.shuffle(answers)
        game.dialog(
            "Which station are you arriving at next? Quick!",
            answers,
            title="Police",
            timeout=8,
            on_choice=self.station_named,
            on_timeout=self.no_answer,
        )

    def station_named(self, game, answer):
        if answer == self.right_answer:
            self.police_know_where = True
            game.radio("We'll be waiting on the platform!", speaker="Police")
        else:
            game.radio(f"{answer}? Got it, we are on our way there!", speaker="Police")

    def no_answer(self, game):
        game.radio("Hello? HELLO? ... We can't help you if you don't talk to us.", speaker="Police")

    def nobody_called(self, game):
        game.say("Is nobody going to call the police?!", where="train")

    # ---- the end of the story ---------------------------------------------
    def at_the_next_station(self, game, station):
        door = game.nearest_door(game.train.position - 9)
        self.thief.lane = "platform"
        self.thief.train_offset = None
        self.thief.x = door
        if self.police_know_where:
            self.officers = [
                game.spawn("police", x=door - 2.0, depth=0.9),
                game.spawn("police", x=door + 2.0, depth=0.9, facing=-1),
            ]
            self.thief.say("Uh-oh.")
            self.arrest(game, 250, f"The police arrested the thief at {station.name}.")
        else:
            self.thief.state = "run"
            self.thief.say("So long, suckers!", style="shout")
            self.thief.walk_to(door - 30, speed=6.5, then=self.thief_escaped)

    def thief_escaped(self, game):
        self.fail(0, "The thief got away. The police were not where they were needed.")

    def on_station_missed(self, game, event):
        self.fail(0, "You drove straight past the station - and the thief is still on board.")

    def arrest(self, game, points, message):
        self.thief.lane = "platform"
        self.thief.train_offset = None
        self.thief.state = "arrested"
        self.officers[0].say("You're nicked!")
        game.sound("cheer")
        self.succeed(points, message)
