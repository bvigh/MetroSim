"""Settings that are remembered between two starts of the game.

They live in a small JSON file in the usual place for the operating system:

* Linux: ``~/.config/metrosim/settings.json``
* Windows: ``%APPDATA%\\MetroSim\\settings.json``
* macOS: ``~/Library/Application Support/MetroSim/settings.json``

Set the environment variable ``METROSIM_CONFIG_DIR`` to use another folder.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


def config_dir() -> Path:
    """The folder for the settings, the player's extensions and assets."""
    override = os.environ.get("METROSIM_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "MetroSim"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "MetroSim"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "metrosim"


@dataclass
class Settings:
    """Everything the game remembers."""

    line: str = "budapest_m2"
    reverse: bool = False
    #: How often random scenarios start: "off", "calm", "normal" or "chaos".
    level: str = "normal"
    fullscreen: bool = False
    #: Loudness from 0.0 (silent) to 1.0.
    volume: float = 0.8
    #: Pixels per metre of the side view.
    zoom: float = 34.0
    #: Show the keys when a drive starts.
    show_help: bool = True
    #: Key and joystick bindings (see ``metrosim.input.bindings``).
    bindings: dict = field(default_factory=dict)

    @classmethod
    def path(cls) -> Path:
        return config_dir() / "settings.json"

    @classmethod
    def load(cls) -> Settings:
        """Read the settings file.  A missing or broken file gives the defaults."""
        settings = cls()
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return settings
        if not isinstance(data, dict):
            return settings
        for key, default in asdict(settings).items():
            value = data.get(key, default)
            # Only accept values of the right kind, so a damaged file cannot break the game.
            if isinstance(default, bool):
                ok = isinstance(value, bool)
            elif isinstance(default, float):
                ok = isinstance(value, (int, float)) and not isinstance(value, bool)
                value = float(value) if ok else value
            else:
                ok = isinstance(value, type(default))
            if ok:
                setattr(settings, key, value)
        return settings

    def save(self) -> bool:
        """Write the settings file.  Returns ``False`` if that was not possible."""
        try:
            path = self.path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            return False
        return True
