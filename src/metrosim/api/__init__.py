"""The MetroSim extension API.

Everything an extension needs is imported from here::

    from metrosim.api import Scenario, on

* :func:`on` - react to something that happens in the game;
* :class:`Scenario` - tell a little story (a hungry cat, a fire, a bomb ...);
* :class:`Game` - the object every extension function receives; it gives
  access to the train, the stations, the passengers, the score ...

The other names are exported so that editors can show documentation and so
that type hints are easy to write.

Start with ``docs/extension-guide.md``.
"""

from ..core.doors import Doors
from ..core.driver import Driver
from ..core.events import Event
from ..core.line import Line, Signal, Station
from ..core.passengers import Passenger
from ..core.scoring import ScoreBoard
from ..core.stage import Actor, Bubble, Dialog, Effect, RadioMessage
from ..core.train import Train
from .director import Director
from .game import Game, Timer
from .loader import Extension, ExtensionManager
from .scenario import Scenario, on

__all__ = [
    "Actor",
    "Bubble",
    "Dialog",
    "Director",
    "Doors",
    "Driver",
    "Effect",
    "Event",
    "Extension",
    "ExtensionManager",
    "Game",
    "Line",
    "Passenger",
    "RadioMessage",
    "Scenario",
    "ScoreBoard",
    "Signal",
    "Station",
    "Timer",
    "Train",
    "on",
]
