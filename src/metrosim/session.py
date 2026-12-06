"""Putting a drive together: the line, the simulation and the extensions.

The window (``metrosim.ui``), the command line and the tests all start a
game through :func:`create_game`, so they are sure to get the same thing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .api.game import Game
from .api.loader import ExtensionManager
from .config import config_dir
from .core.line import line_files, load_line, read_line_file
from .core.sim import Simulation


@dataclass
class DriveOptions:
    """What to drive and how."""

    line: str = "budapest_m2"
    #: Drive the line in the other direction.
    reverse: bool = False
    #: First and last station of the trip (names); ``None`` = the whole line.
    start: str | None = None
    end: str | None = None
    #: How often random scenarios start: "off", "calm", "normal" or "chaos".
    level: str = "normal"
    #: The same seed gives the same passengers and the same random events.
    seed: int | None = None
    #: A scenario that must start at its first opportunity.
    scenario: str | None = None
    #: Extra extension files or folders.
    extensions: list[Path] = field(default_factory=list)
    #: Load the example extensions that ship with the game.
    builtin: bool = True
    #: Let the computer drive.
    autopilot: bool = False
    #: Extra folders with line files.
    line_folders: list[Path] = field(default_factory=list)
    #: Also look into the ``extensions`` / ``lines`` folders of the player.
    user_folders: bool = True


def user_folders(kind: str) -> list[Path]:
    """Where the player keeps their own ``extensions``, ``lines`` or ``assets``.

    That is a folder of that name where the game was started, and one in the
    settings folder of the game.
    """
    return [Path.cwd() / kind, config_dir() / kind]


def line_folders(options: DriveOptions | None = None) -> list[Path]:
    folders = list(options.line_folders) if options is not None else []
    if options is None or options.user_folders:
        folders = user_folders("lines") + folders
    return folders


def available_lines(options: DriveOptions | None = None) -> dict[str, dict]:
    """All lines that can be driven: ``{line id: content of the line file}``."""
    lines = {}
    for line_id, path in sorted(line_files(line_folders(options)).items()):
        try:
            lines[line_id] = read_line_file(path)
        except (OSError, ValueError) as error:
            print(f"[metrosim] Could not read the line file {path}: {error}")
    return lines


def create_game(options: DriveOptions | None = None) -> Game:
    """Build a complete game, ready for ``game.start()``."""
    options = options or DriveOptions()
    line = load_line(
        options.line,
        reverse=options.reverse,
        start=options.start,
        end=options.end,
        extra_directories=line_folders(options),
    )
    game = Game(Simulation(line, seed=options.seed), level=options.level)
    manager = ExtensionManager(game)
    game.extensions = manager  # type: ignore[attr-defined]
    if options.builtin:
        manager.load_builtin()
    paths = list(options.extensions)
    if options.user_folders:
        paths = [folder for folder in user_folders("extensions") if folder.is_dir()] + paths
    for path in paths:
        if Path(path).is_dir():
            manager.load_directory(path)
        else:
            manager.load_file(path)
    manager.load_entry_points()
    if options.scenario:
        game.director.request(options.scenario)
    return game
