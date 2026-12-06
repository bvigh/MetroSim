"""My first extension: the passengers greet every station."""

from metrosim.api import on


@on("doors_opened")
def greet(game, event):
    game.say(f"Hello, {event.station.name}!")
