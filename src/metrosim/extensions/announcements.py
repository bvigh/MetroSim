"""Station announcements in the language of the line.

"A Deák Ferenc tér következik."  Every line file has a table of announcement
texts; this extension makes the right announcement at the right moment.

Like ``passenger_chatter.py`` it consists of event handlers only.  New here:

* ``game.line`` - the data of the line that is being driven,
* ``game.announce()`` - a text on the train's loudspeakers,
* one function that handles two different events.
"""

from metrosim.api import on


@on("game_started")
def welcome(game, event):
    game.announce(game.line.announcement("welcome"))


@on("station_approaching")
def announce_the_next_station(game, event):
    # event.station is the station ahead; the last one gets a longer text.
    station = event.station
    text = ""
    if station is game.line.terminus:
        text = game.line.announcement("next_terminus", station)
    game.announce(text or game.line.announcement("next", station))


@on("doors_opened")
def announce_the_station(game, event):
    if not event.first_time:
        return  # the doors were opened a second time at the same station
    if event.station is game.line.terminus:
        game.announce(game.line.announcement("terminus", event.station))
    elif event.station.index > 0:
        game.announce(game.line.announcement("arrived", event.station))


@on("doors_closing")
def warn_about_the_doors(game, event):
    game.announce(game.line.announcement("doors_closing"))


@on("doors_blocked")
def ask_to_stand_clear(game, event):
    # Somebody is standing in the doors: only lines that have such a text say something.
    game.announce(game.line.announcement("stand_clear"))


@on("button_pressed")
def repeat_on_request(game, event):
    """The driver can repeat the announcement with the announcement button."""
    if event.button == "announce" and game.next_station is not None:
        game.announce(game.line.announcement("next", game.next_station))
