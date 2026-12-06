"""Shared fixtures for the MetroSim tests."""

from __future__ import annotations

import os

# The UI tests open a window; these two lines make it invisible and silent.
# They must be set before pygame is imported anywhere.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pytest

from metrosim.core.sim import Simulation
from metrosim.testing import STEP, Playtest, make_line


@pytest.fixture(autouse=True)
def own_settings_folder(tmp_path_factory, monkeypatch):
    """Keep the tests away from the settings and extensions of whoever runs them."""
    monkeypatch.setenv("METROSIM_CONFIG_DIR", str(tmp_path_factory.mktemp("config")))


@pytest.fixture
def line():
    """A small made-up line: five stations, 600 m apart, three-car train."""
    return make_line()


@pytest.fixture
def sim(line):
    """A simulation on the small test line, standing at the first station."""
    return Simulation(line, seed=1)


@pytest.fixture
def play():
    """A robot player on the small test line."""
    return Playtest()


def run(sim: Simulation, seconds: float, lever: float | None = None) -> None:
    """Advance a bare simulation by ``seconds``."""
    if lever is not None:
        sim.controls.lever = lever
    for _ in range(max(1, round(seconds / STEP))):
        sim.update(STEP)


def open_doors_and_leave(sim: Simulation) -> None:
    """Serve the station the train is standing at and close the doors again."""
    sim.press("doors_open")
    run(sim, 3.0, lever=-0.5)
    assert sim.doors.is_open
    while not sim.passengers.boarding_done:
        run(sim, 0.5)
    run(sim, max(0.0, sim.at_station.min_dwell - sim.doors.open_duration + 0.1))
    sim.press("doors_close")
    run(sim, sim.doors.warning_time + sim.doors.close_time + 0.2)
    if not sim.doors.is_closed:  # somebody got stuck: try once more
        run(sim, 3.0)
        sim.press("doors_close")
        run(sim, sim.doors.warning_time + sim.doors.close_time + 0.2)
    assert sim.doors.is_closed
