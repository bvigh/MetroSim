"""The director decides *when* scenarios happen.

Scenarios say when they may start (``trigger``) and how likely they are
(``chance``).  At every opportunity the director rolls the dice.  Only one
scenario runs at a time, and after a scenario the player gets a breather.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..core.events import ALL_EVENTS, Event
from .scenario import Scenario

if TYPE_CHECKING:  # pragma: no cover
    from .game import Game

#: Chance that *something* starts at one opportunity, per "random events" setting.
LEVELS = {"off": 0.0, "calm": 0.06, "normal": 0.14, "chaos": 0.45}

#: Stations the player can drive in peace after a scenario.
QUIET_STATIONS = 1


class Director:
    """Starts scenarios at suitable moments and cleans up after them."""

    def __init__(self, game: Game, level: str = "normal") -> None:
        if level not in LEVELS:
            raise ValueError(f"Unknown level {level!r}. Use one of {', '.join(LEVELS)}.")
        self.game = game
        self.level = level
        #: All scenario classes the director may choose from.
        self.scenarios: list[type[Scenario]] = []
        #: The scenario that is running right now (or ``None``).
        self.active: Scenario | None = None
        #: Scenarios that are over: ``(name, outcome)`` pairs.
        self.history: list[tuple[str, str]] = []
        #: Scenarios that must start at their next opportunity, whatever the dice say.
        self.queue: list[type[Scenario]] = []
        self._stations_since_last = QUIET_STATIONS
        self._tunnel_point: float | None = None
        self._snapshot: dict = {}
        events = game.events
        events.subscribe(ALL_EVENTS, self._on_any_event, owner=self)

    # ----------------------------------------------------------- registration
    def register(self, scenario: type[Scenario]) -> None:
        """Add a scenario class to the pool."""
        if not (isinstance(scenario, type) and issubclass(scenario, Scenario)):
            raise TypeError("register() needs a Scenario class.")
        self.scenarios = [known for known in self.scenarios if known.__name__ != scenario.__name__]
        self.scenarios.append(scenario)

    def unregister(self, scenario: type[Scenario]) -> None:
        self.scenarios = [known for known in self.scenarios if known is not scenario]
        self.queue = [known for known in self.queue if known is not scenario]

    def find(self, name: str | type[Scenario]) -> type[Scenario]:
        """Look up a scenario class by its name (``"hungry_cat"`` or ``"HungryCat"``)."""
        if isinstance(name, type):
            return name
        wanted = name.lower().replace("-", "_").replace(" ", "_")
        for scenario in self.scenarios:
            if wanted in (scenario.scenario_name(), scenario.__name__.lower()):
                return scenario
        known = ", ".join(sorted(scenario.scenario_name() for scenario in self.scenarios))
        raise KeyError(f"There is no scenario called {name!r}. Known scenarios: {known}")

    def request(self, name: str | type[Scenario]) -> None:
        """Start a scenario at its next opportunity (used by ``--scenario``)."""
        self.queue.append(self.find(name))

    # ---------------------------------------------------------------- running
    def start(self, name: str | type[Scenario], *, check: bool = False) -> Scenario | None:
        """Start a scenario right now.

        With ``check=True`` the scenario's own ``can_start`` is asked first and
        ``None`` is returned if it says no.
        """
        game = self.game
        if self.active is not None:
            self.cancel()
        scenario = self.find(name)()
        scenario.game = game
        if check and not game._call(scenario, scenario.can_start, game):
            return None
        self.active = scenario
        scenario.active = True
        self._stations_since_last = 0
        self._snapshot = {
            "time": game.time,
            "signals": [(signal, signal.aspect) for signal in game.line.signals],
            "express": game.sim.express_stations,
            "item": game.driver.item,
        }
        game.events.emit("scenario_started", scenario=scenario, title=scenario.display_title())
        game._call(scenario, scenario.start, game)
        return scenario

    def cancel(self) -> None:
        """Stop the running scenario without points."""
        if self.active is not None:
            self.active.finish()

    def scenario_ended(self, scenario: Scenario) -> None:
        """Called by the scenario itself when it is over: tidy up."""
        if scenario is not self.active:
            return
        game = self.game
        self.active = None
        game._call(scenario, scenario.cleanup, game)
        game.release_owned(scenario)
        for signal, aspect in self._snapshot.get("signals", []):
            if signal.aspect != aspect:
                game.set_signal(signal, aspect)
        game.sim.express_stations = self._snapshot.get("express", 0)
        game.driver.item = self._snapshot.get("item")
        if scenario.pauses_timetable:
            game.give_extra_time(game.time - self._snapshot.get("time", game.time))
        outcome = scenario.outcome or "finished"
        self.history.append((scenario.scenario_name(), outcome))
        game.events.emit(
            "scenario_finished",
            scenario=scenario,
            title=scenario.display_title(),
            outcome=outcome,
            success=outcome == "success",
        )

    def owner_failed(self, owner: object) -> None:
        """An extension raised an error.  If it was the running scenario, stop it."""
        if owner is not None and owner is self.active:
            self.active.finish()

    def update(self, dt: float) -> None:
        game = self.game
        scenario = self.active
        if scenario is not None:
            scenario.elapsed += dt
            game._call(scenario, scenario.update, game, dt)
        elif self._tunnel_point is not None and game.train.position >= self._tunnel_point:
            self._tunnel_point = None
            self.opportunity("tunnel")

    # ---------------------------------------------------------- opportunities
    def opportunity(self, trigger: str) -> Scenario | None:
        """A moment at which a scenario with this ``trigger`` could begin."""
        if self.active is not None or self.game.sim.finished:
            return None
        for scenario in list(self.queue):
            if scenario.trigger in (trigger, "manual"):
                started = self.start(scenario, check=scenario.trigger != "manual")
                if started is not None:
                    self.queue.remove(scenario)
                    return started
        if self._stations_since_last < QUIET_STATIONS:
            return None
        game = self.game
        if not game.chance(LEVELS[self.level]):
            return None
        played = {name for name, _outcome in self.history}
        candidates = []
        for scenario in self.scenarios:
            if scenario.trigger != trigger or scenario.chance <= 0:
                continue
            if scenario.once and scenario.scenario_name() in played:
                continue
            probe = scenario()
            probe.game = game
            if game._call(probe, probe.can_start, game):
                candidates.append(scenario)
        if not candidates:
            return None
        weights = [scenario.chance for scenario in candidates]
        chosen = game.random.choices(candidates, weights=weights, k=1)[0]
        return self.start(chosen)

    def _on_any_event(self, event: Event) -> None:
        game = self.game
        scenario = self.active
        if scenario is not None and event.name not in ("scenario_started", "scenario_finished"):
            game._call(scenario, scenario.on_event, game, event)
            hook = getattr(scenario, f"on_{event.name}", None)
            if hook is not None and scenario.active:
                game._call(scenario, hook, game, event)
            return
        # No scenario is running: is this an opportunity to start one?
        last_station = game.line.terminus
        if event.name == "doors_opened":
            station = event.station
            if event.first_time and station.index > 0:
                self._stations_since_last += 1
                if station is not last_station:
                    self.opportunity("station")
        elif event.name == "doors_closing":
            if event.station is not None and event.station is not last_station:
                self.opportunity("departure")
        elif event.name == "train_departed":
            distance = game.distance_to_next_station
            if distance > 300.0:
                share = game.random.uniform(0.2, 0.4)
                self._tunnel_point = game.train.position + distance * share
