"""Tests for scenarios and the director that starts them."""

import pytest

from metrosim.api import Game, Scenario, on
from metrosim.api import director as director_module
from metrosim.api.scenario import HANDLER_MARK, snake_case
from metrosim.core.sim import Simulation
from metrosim.testing import STEP, Playtest, make_game, make_line


def advance(game: Game, seconds: float) -> None:
    for _ in range(round(seconds / STEP)):
        game.update(STEP)


class AtStation(Scenario):
    title = "At the station"
    trigger = "station"

    def start(self, game):
        self.log = ["start"]

    def update(self, game, dt):
        self.log.append("update")

    def on_event(self, game, event):
        self.log.append(f"event:{event.name}")

    def on_horn(self, game, event):
        self.log.append("HORN")

    def cleanup(self, game):
        self.log.append("cleanup")


class OnDeparture(Scenario):
    trigger = "departure"


class InTunnel(Scenario):
    trigger = "tunnel"


class OnlyByHand(Scenario):
    trigger = "manual"


class Shy(Scenario):
    trigger = "station"

    def can_start(self, game):
        return False


@pytest.fixture
def game() -> Game:
    game = make_game(scenarios=[AtStation, OnDeparture, InTunnel, OnlyByHand])
    game.start()
    return game


@pytest.fixture
def always(monkeypatch):
    """Make the dice always say yes on the "chaos" level."""
    monkeypatch.setitem(director_module.LEVELS, "chaos", 1.0)


class TestTheBuildingBlocks:
    def test_on_marks_a_function(self):
        @on("doors_opened", "doors_closed")
        def handler(game, event):
            pass

        assert getattr(handler, HANDLER_MARK) == ["doors_opened", "doors_closed"]

    def test_on_can_be_stacked(self):
        @on("horn")
        @on("doors_opened")
        def handler(game, event):
            pass

        assert sorted(getattr(handler, HANDLER_MARK)) == ["doors_opened", "horn"]

    def test_on_without_names_is_a_mistake(self):
        with pytest.raises(TypeError, match="event names"):
            on()

        with pytest.raises(TypeError, match="event names"):

            @on
            def handler(game, event):
                pass

    @pytest.mark.parametrize(
        ("class_name", "expected"),
        [("HungryCat", "hungry_cat"), ("Fire", "fire"), ("Level2Boss", "level2_boss")],
    )
    def test_snake_case(self, class_name, expected):
        assert snake_case(class_name) == expected

    def test_names_and_titles(self):
        assert AtStation.scenario_name() == "at_station"
        assert AtStation.display_title() == "At the station"
        assert OnDeparture.display_title() == "OnDeparture"

    def test_a_scenario_that_never_started_cannot_end(self):
        scenario = AtStation()
        scenario.succeed(100, "nothing happens")
        assert scenario.outcome is None
        assert "not started" in repr(scenario)


class TestRegistration:
    def test_unknown_level(self):
        with pytest.raises(ValueError, match="calm"):
            Game(Simulation(make_line(stations=2)), level="bananas")

    def test_register_needs_a_scenario_class(self, game):
        with pytest.raises(TypeError):
            game.director.register(AtStation())
        with pytest.raises(TypeError):
            game.director.register(dict)

    def test_registering_again_replaces_the_old_version(self, game):
        count = len(game.director.scenarios)
        replacement = type("AtStation", (Scenario,), {"title": "New and improved"})
        game.director.register(replacement)
        assert len(game.director.scenarios) == count
        assert game.director.find("at_station") is replacement

    @pytest.mark.parametrize("name", ["at_station", "AtStation", "at-station", "At Station"])
    def test_find_by_name(self, game, name):
        assert game.director.find(name) is AtStation

    def test_find_unknown_name_lists_what_exists(self, game):
        with pytest.raises(KeyError, match="in_tunnel"):
            game.director.find("alien_invasion")

    def test_unregister(self, game):
        game.director.request("at_station")
        game.director.unregister(AtStation)
        assert AtStation not in game.director.scenarios
        assert game.director.queue == []


class TestLifeOfAScenario:
    def test_start(self, game):
        started = []
        game.events.subscribe("scenario_started", started.append)
        scenario = game.director.start("at_station")
        assert isinstance(scenario, AtStation)
        assert scenario.active and scenario.game is game
        assert game.director.active is scenario
        assert started[0].scenario is scenario and started[0].title == "At the station"

    def test_update_and_event_hooks(self, game):
        scenario = game.director.start(AtStation)
        advance(game, 0.1)
        game.press("horn")
        assert scenario.log[:2] == ["start", "update"]
        assert scenario.elapsed == pytest.approx(0.1)
        assert "event:horn" in scenario.log and "HORN" in scenario.log
        assert scenario.log.index("event:horn") < scenario.log.index("HORN")

    def test_success_gives_points_and_tells_the_player(self, game):
        finished = []
        game.events.subscribe("scenario_finished", finished.append)
        scenario = game.director.start(AtStation)
        scenario.succeed(120, "Well done.")

        assert not scenario.active and scenario.outcome == "success"
        assert game.director.active is None
        entry = game.score.entries[-1]
        assert (entry.points, entry.category) == (120, "scenario")
        assert entry.reason == "At the station: Well done."
        assert game.stage.current_message.text == "Well done."
        assert game.director.history == [("at_station", "success")]
        assert finished[0].success and finished[0].outcome == "success"
        assert scenario.log[-1] == "cleanup"

    def test_failure_takes_points_away(self, game):
        scenario = game.director.start(AtStation)
        scenario.fail(40, "Oh dear.")
        assert scenario.outcome == "failure"
        assert game.score.total == -40

    def test_finish_is_neutral(self, game):
        scenario = game.director.start(AtStation)
        scenario.finish()
        assert scenario.outcome == "finished" and game.score.entries == []
        assert game.director.history == [("at_station", "finished")]

    def test_ending_twice_counts_once(self, game):
        scenario = game.director.start(AtStation)
        scenario.succeed(50)
        scenario.succeed(50)
        scenario.fail(50)
        assert game.score.total == 50
        assert scenario.log.count("cleanup") == 1

    def test_no_hooks_after_the_end(self, game):
        scenario = game.director.start(AtStation)
        scenario.finish()
        count = len(scenario.log)
        game.press("horn")
        advance(game, 0.2)
        assert len(scenario.log) == count

    def test_starting_another_one_cancels_the_first(self, game):
        first = game.director.start(AtStation)
        second = game.director.start(OnlyByHand)
        assert first.outcome == "finished"
        assert game.director.active is second

    def test_check_asks_can_start(self, game):
        game.director.register(Shy)
        assert game.director.start(Shy, check=True) is None
        assert game.director.active is None
        assert game.director.start(Shy) is not None, "without the check it starts anyway"

    def test_cancel(self, game):
        scenario = game.director.start(AtStation)
        game.director.cancel()
        assert scenario.outcome == "finished"
        game.director.cancel()  # nothing running: no problem


class TestPuttingTheWorldBack:
    def test_signals_express_running_and_items_are_restored(self, game):
        class Messy(Scenario):
            def start(self, game):
                game.set_signal(game.next_signal, "red")
                game.run_express(3)
                game.driver.give("rubber duck")

        signal = game.next_signal
        scenario = game.director.start(Messy)
        assert signal.is_red and game.sim.express_stations == 3
        scenario.finish()
        assert signal.aspect == "green"
        assert game.sim.express_stations == 0
        assert game.driver.item is None

    def test_the_timetable_waits_for_a_scenario(self, game):
        before = game.timetable.arrival(1)
        scenario = game.director.start(AtStation)
        advance(game, 5.0)
        scenario.succeed(10)
        assert game.timetable.arrival(1) == pytest.approx(before + 5.0, abs=0.05)

    def test_unless_the_scenario_does_not_want_that(self, game):
        class Background(Scenario):
            pauses_timetable = False

        before = game.timetable.arrival(1)
        scenario = game.director.start(Background)
        advance(game, 5.0)
        scenario.finish()
        assert game.timetable.arrival(1) == before


class TestRollingTheDice:
    def test_level_off_never_starts_anything(self, game):
        for _ in range(50):
            assert game.director.opportunity("station") is None

    def test_an_opportunity_starts_a_scenario_with_that_trigger(self, game, always):
        game.director.level = "chaos"
        assert isinstance(game.director.opportunity("departure"), OnDeparture)

    def test_only_one_scenario_at_a_time(self, game, always):
        game.director.level = "chaos"
        game.director.opportunity("station")
        assert game.director.opportunity("departure") is None

    def test_manual_scenarios_never_start_by_themselves(self, always):
        game = make_game(scenarios=[OnlyByHand], level="chaos")
        for trigger in ("station", "departure", "tunnel"):
            assert game.director.opportunity(trigger) is None

    def test_the_player_gets_a_breather_after_a_scenario(self, game, always):
        game.director.level = "chaos"
        game.director.opportunity("station").finish()
        assert game.director.opportunity("departure") is None, "too soon"
        assert game.director.opportunity("tunnel") is None, "still too soon"
        # The doors opening at the next station ends the quiet time.
        station = game.line.stations[1]
        game.director.unregister(AtStation)
        game.events.emit("doors_opened", station=station, stop_error=0.0, first_time=True)
        assert isinstance(game.director.opportunity("departure"), OnDeparture)

    def test_once_means_once_per_run(self, game, always):
        game.director.level = "chaos"
        game.director.opportunity("station").finish()
        game.director._stations_since_last = 5
        assert game.director.opportunity("station") is None

    def test_scenarios_may_repeat_if_they_say_so(self, game, always):
        class Again(Scenario):
            trigger = "tunnel"
            once = False

        game.director.unregister(InTunnel)
        game.director.register(Again)
        game.director.level = "chaos"
        game.director.opportunity("tunnel").finish()
        game.director._stations_since_last = 5
        assert isinstance(game.director.opportunity("tunnel"), Again)

    def test_can_start_and_zero_chance_are_respected(self, game, always):
        class Never(Scenario):
            trigger = "station"
            chance = 0

        game.director.unregister(AtStation)
        game.director.register(Shy)
        game.director.register(Never)
        game.director.level = "chaos"
        assert game.director.opportunity("station") is None

    def test_likelier_scenarios_come_more_often(self, always):
        class Common(Scenario):
            trigger = "station"
            chance = 9.0
            once = False

        class Rare(Scenario):
            trigger = "station"
            chance = 1.0
            once = False

        game = make_game(scenarios=[Common, Rare], level="chaos", seed=4)
        counts = {"common": 0, "rare": 0}
        for _ in range(200):
            scenario = game.director.opportunity("station")
            counts[scenario.scenario_name()] += 1
            scenario.finish()
            game.director._stations_since_last = 5
        assert counts["common"] > 3 * counts["rare"] > 0

    def test_nothing_starts_after_the_run_is_over(self, game, always):
        game.director.level = "chaos"
        game.end_run()
        assert game.director.opportunity("station") is None


class TestRequests:
    def test_a_requested_scenario_starts_at_its_next_opportunity(self, game):
        game.director.request("on_departure")
        assert game.director.opportunity("station") is None
        assert isinstance(game.director.opportunity("departure"), OnDeparture)
        assert game.director.queue == []

    def test_manual_scenarios_take_the_first_opportunity(self, game):
        game.director.request(OnlyByHand)
        assert isinstance(game.director.opportunity("tunnel"), OnlyByHand)

    def test_a_request_waits_until_the_scenario_can_start(self, game):
        game.director.register(Shy)
        game.director.request("shy")
        assert game.director.opportunity("station") is None
        assert game.director.queue == [Shy]


class TestOpportunitiesWhileDriving:
    """The director listens to the game's events to find the right moments."""

    def test_station_scenarios_start_when_the_doors_open(self):
        play = Playtest(scenarios=[AtStation])
        play.game.director.request("at_station")
        play.press("doors_open")
        play.run(4.0)
        assert play.game.director.active is None, "not at the very first station"
        play.drive_to_next_station()
        assert isinstance(play.game.director.active, AtStation)
        assert play.sim.at_station is play.sim.line.stations[1]

    def test_departure_scenarios_start_with_the_door_buzzer(self):
        play = Playtest(scenarios=[OnDeparture])
        play.game.director.request("on_departure")
        play.drive_until(lambda: play.game.director.active is not None, timeout=120)
        assert isinstance(play.game.director.active, OnDeparture)
        assert play.sim.doors.is_closing and play.sim.at_station is play.sim.line.origin

    def test_tunnel_scenarios_start_between_two_stations(self):
        play = Playtest(make_line(stations=3, distance=900), scenarios=[InTunnel])
        play.game.director.request("in_tunnel")
        play.drive_until(lambda: play.game.director.active is not None, timeout=200)
        assert isinstance(play.game.director.active, InTunnel)
        first, second = play.sim.line.stations[:2]
        travelled = play.sim.train.position - first.position
        assert play.sim.train.is_moving
        assert 0.15 < travelled / (second.position - first.position) < 0.5

    def test_short_hops_have_no_tunnel_opportunity(self):
        play = Playtest(make_line(stations=3, distance=280), scenarios=[InTunnel])
        play.game.director.request("in_tunnel")
        play.drive_to_next_station()
        assert play.game.director.active is None

    def test_nothing_starts_at_the_terminus(self):
        play = Playtest(make_line(stations=2, distance=500), scenarios=[AtStation, OnDeparture])
        play.game.director.request("at_station")
        play.game.director.request("on_departure")
        play.drive_until(lambda: play.sim.finished, timeout=300)
        assert play.sim.finish_reason == "terminus"
        started = [event.scenario for event in play.events_named("scenario_started")]
        assert [type(scenario) for scenario in started] == [OnDeparture], (
            "only at the first station"
        )
