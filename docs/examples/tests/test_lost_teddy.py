"""A test for the lost teddy scenario.  Run it with:  uv run pytest docs/examples"""

from pathlib import Path

from metrosim.testing import Playtest

#: The extension file sits one folder above this test.
EXTENSION = Path(__file__).parent.parent / "lost_teddy.py"


def test_bringing_the_teddy_to_the_cab_gives_points():
    play = Playtest(extensions=[EXTENSION])
    play.drive_to_next_station()
    scenario = play.start_scenario("lost_teddy")
    points_before = play.game.score.total

    play.leave_cab()
    play.walk_to(scenario.teddy)
    play.press("action")
    assert play.game.driver.has("teddy")

    play.enter_cab()
    assert scenario.outcome == "success"
    assert play.game.score.total == points_before + 80


def test_the_train_waits_for_the_teddy():
    play = Playtest(extensions=[EXTENSION])
    play.drive_to_next_station()
    play.start_scenario("lost_teddy")
    assert "teddy" in play.sim.holds
    play.game.director.cancel()
    assert "teddy" not in play.sim.holds, "everything is tidied up when a scenario ends"
