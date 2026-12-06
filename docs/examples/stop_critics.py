"""Passengers who rate every stop - and keep count of the bad ones."""

from metrosim.api import on

PRAISE = ["Like a feather!", "Ten out of ten.", "Are you a robot?"]
GRUMBLES = ["I've seen better.", "My grandma stops closer.", "Where is my door?"]

sloppy_stops = 0


@on("game_started")
def start_counting(game, event):
    global sloppy_stops
    sloppy_stops = 0


@on("doors_opened")
def rate_the_stop(game, event):
    global sloppy_stops
    if not event.first_time or event.station.index == 0:
        return  # the doors opened again, or the trip has only just begun
    metres = abs(event.stop_error)
    if metres < 1.0:
        game.say(game.random.choice(PRAISE))
    elif metres > 3.0:
        sloppy_stops += 1
        game.say(f"{game.random.choice(GRUMBLES)} That's number {sloppy_stops}!")


@on("run_finished")
def final_verdict(game, event):
    if sloppy_stops == 0:
        game.radio("Not one sloppy stop. We are impressed!", speaker="Passengers")
    else:
        game.radio(f"{sloppy_stops} sloppy stop(s). Practise!", speaker="Passengers")
