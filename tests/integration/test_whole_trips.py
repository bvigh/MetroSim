"""Whole trips on the real lines, driven by the computer.

They take a few seconds each, so they are marked ``slow``:
``uv run pytest -m "not slow"`` leaves them out.
"""

import pytest

from metrosim.core.line import line_files
from metrosim.session import DriveOptions
from metrosim.testing import Playtest
from metrosim.ui.app import App, AppOptions

LINES = sorted(line_files())


@pytest.mark.slow
@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reverse"])
@pytest.mark.parametrize("line_id", LINES)
def test_the_autopilot_keeps_the_timetable_of_every_line(line_id, reverse):
    play = Playtest(line_id, reverse=reverse, builtin=True)
    assert play.drive_until(lambda: play.sim.finished, timeout=6000)
    assert play.game.score.total == play.game.score.possible > 0
    assert not play.game.errors


@pytest.mark.slow
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_chaos_with_every_built_in_scenario_never_breaks_the_game(seed):
    # The autopilot does not solve scenarios, so the trip need not end - but
    # nothing may go wrong inside the game or an extension.
    play = Playtest("budapest_m2", builtin=True, level="chaos", seed=seed)
    play.drive_until(lambda: play.sim.finished, timeout=2400)
    assert play.happened("scenario_started")
    assert not play.game.errors


@pytest.mark.slow
@pytest.mark.ui
def test_a_whole_trip_through_the_real_game(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    drive = DriveOptions(
        line="budapest_m1", level="off", autopilot=True, seed=1, user_folders=False
    )
    app = App(
        AppOptions(drive=drive, skip_menu=True, headless=True, mute=True, ignore_settings=True)
    )
    try:
        scene = app.scene
        for frame in range(120_000):
            if scene.sim.finished:
                break
            scene.update(1 / 60)
            if frame % 30 == 0:
                scene.draw(app.screen)
        assert scene.sim.finished
        assert scene.sim.score.total == scene.sim.score.possible > 0
        assert not scene.game.errors
    finally:
        app.shutdown()
