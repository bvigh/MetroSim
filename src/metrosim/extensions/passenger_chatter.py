"""Passengers comment on your driving.

This is the simplest kind of extension: a handful of functions, each marked
with ``@on("event name")``.  The game calls the function whenever that event
happens.  Every function receives the ``game`` and the ``event``.

Try it: add a line of your own to one of the lists below and drive badly.
"""

from metrosim.api import on

HARSH_BRAKING = [
    "Whoa!",
    "My coffee!!",
    "Easy on the brakes!",
    "I'm standing here, you know!",
    "Did we hit something?",
    "Who taught you to drive?!",
]

HARSH_ACCELERATION = [
    "Wheee!",
    "Is this a rocket?",
    "Hold on to something!",
    "My shopping is rolling away!",
]

SPEEDING = [
    "Are we late or what?",
    "Slow down, this isn't a race!",
    "I think I left my stomach at the last station.",
]

PERFECT_STOP = [
    "Now THAT is how you stop a train.",
    "Smooth. Very smooth.",
    "Right on the mark!",
]

SLOPPY_STOP = [
    "Is the driver new?",
    "Close enough, I suppose.",
    "The door is nowhere near where I was waiting!",
]

LATE = [
    "I'm going to miss my meeting!",
    "Late again...",
    "My boss will never believe this.",
]

DOORS_BLOCKED = [
    "Ouch! My coat!",
    "Hey! I was getting on!",
    "The doors bit me!",
]

LEFT_BEHIND = [
    "Hey! Wait for me!",
    "Come back!",
    "I was RIGHT here!",
]

DOORS_STILL_OPEN = [
    "The doors are still open, genius.",
    "Maybe close the doors first?",
]

MISSED_STATION = [
    "Hey, that was my stop!",
    "Excuse me?! STOP!",
    "Well, I needed the exercise anyway...",
]

HORN = [
    "Honk honk!",
    "We heard you the first time.",
    "My ears!",
]

# A little local colour, depending on the city of the line.
LOCAL_EXCLAMATIONS = {
    "Budapest": ["Na de kérem!", "Jaj, istenem!", "Hé, sofőr!"],
    "Paris": ["Oh là là !", "Mais enfin !", "Doucement !"],
    "London": ["I say!", "Steady on!", "Good heavens!"],
}


def pick(game, lines):
    """Choose a random line - now and then a local exclamation instead."""
    local = LOCAL_EXCLAMATIONS.get(game.line.city, [])
    if local and game.chance(0.25):
        return game.random.choice(local)
    return game.random.choice(lines)


@on("harsh_braking")
def complain_about_braking(game, event):
    game.say(pick(game, HARSH_BRAKING), style="shout")


@on("harsh_acceleration")
def complain_about_acceleration(game, event):
    game.say(pick(game, HARSH_ACCELERATION))


@on("emergency_brake")
def scream(game, event):
    game.say("AAAAAH!", style="shout", where="train")


@on("overspeed")
def comment_on_speeding(game, event):
    if game.chance(0.7):
        game.say(pick(game, SPEEDING), where="train")


@on("doors_opened")
def comment_on_the_stop(game, event):
    # event.stop_error is the distance from the stop marker in metres.
    # event.first_time is False when the doors are opened a second time.
    if not event.first_time or event.station.index == 0:
        return
    distance = abs(event.stop_error)
    if distance <= 0.5 and game.chance(0.5):
        game.say(pick(game, PERFECT_STOP))
    elif distance > 3.0:
        game.say(pick(game, SLOPPY_STOP))


@on("station_arrived")
def comment_on_being_late(game, event):
    # event.delay is in seconds; a negative number means the train is early.
    if event.delay > 45 and game.chance(0.6):
        game.say(pick(game, LATE), where="train")


@on("doors_blocked")
def complain_about_the_doors(game, event):
    game.say(pick(game, DOORS_BLOCKED), style="shout")


@on("train_departed")
def shout_after_the_train(game, event):
    if event.left_behind > 0:
        game.say(pick(game, LEFT_BEHIND), style="shout", where="platform")


@on("traction_refused")
def remind_about_the_doors(game, event):
    if event.reason == "doors":
        game.say(pick(game, DOORS_STILL_OPEN))


@on("station_missed", "station_passed")
def protest_on_the_platform(game, event):
    game.say(pick(game, MISSED_STATION), style="shout")


@on("horn")
def comment_on_the_horn(game, event):
    if game.chance(0.4):
        game.say(pick(game, HORN))


@on("scenario_finished")
def applaud(game, event):
    if event.success and game.chance(0.8):
        game.say(game.random.choice(["Bravo!", "Our driver is a hero!", "Well done!"]))
