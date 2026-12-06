"""Pictures and sounds from files.

The game draws and synthesises everything itself, so it runs without a single
media file.  But every picture and every sound can be *replaced* by a file:
put it into an ``assets`` folder and the game uses it instead.

::

    assets/
        sprites/cat.png            a picture for actors of kind "cat"
        sprites/cat_eat.png        ... while their state is "eat"
        sounds/horn.ogg            replaces the built-in horn
        announcements/<name>.ogg   a recorded announcement (see docs/assets.md)
        fonts/game.ttf             the font of the whole game

Asset folders are searched in this order (later ones win):

1. the ``assets`` folder inside the game package,
2. ``assets`` in the folder the game was started from,
3. ``assets`` in the user's configuration folder,
4. folders given with ``--assets``.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pygame

from ..core.line import announcement_file_name, slugify

SOUND_TYPES = (".ogg", ".wav")
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".webp")


def packaged_assets() -> Path:
    """The ``assets`` folder that comes with the game."""
    return Path(str(resources.files("metrosim") / "data" / "assets"))


class Assets:
    """Finds replacement pictures and sounds in the asset folders."""

    def __init__(self, directories: list[Path | str] | None = None) -> None:
        self._folders = [packaged_assets(), Path.cwd() / "assets"]
        self._folders.extend(Path(folder) for folder in directories or [])
        #: Existing asset folders; the last one has the highest priority.
        self.directories: list[Path] = []
        self._pictures: dict[str, pygame.Surface | None] = {}
        self.forget()

    # ------------------------------------------------------------------ files
    def find(self, folder: str, name: str, endings: tuple[str, ...]) -> Path | None:
        """The newest-priority file ``<folder>/<name><ending>``, if there is one."""
        for directory in reversed(self.directories):
            for ending in endings:
                path = directory / folder / f"{name}{ending}"
                if path.is_file():
                    return path
        return None

    def sound_file(self, name: str) -> Path | None:
        """A sound file that replaces the built-in sound ``name``."""
        return self.find("sounds", slugify(name), SOUND_TYPES)

    def announcement_file(self, text: str) -> Path | None:
        """A recording of the announcement ``text``.

        A question without a recording of its own (``bastille_q``) uses the
        recording of the plain sentence (``bastille``) if there is one.
        """
        name = announcement_file_name(text)
        found = self.find("announcements", name, SOUND_TYPES)
        if found is None and name.endswith("_q"):
            found = self.find("announcements", name[:-2], SOUND_TYPES)
        return found

    def font_file(self) -> Path | None:
        return self.find("fonts", "game", (".ttf", ".otf"))

    # --------------------------------------------------------------- pictures
    def picture(self, folder: str, name: str) -> pygame.Surface | None:
        """A picture from an asset folder (loaded once, then remembered)."""
        key = f"{folder}/{name}"
        if key not in self._pictures:
            path = self.find(folder, name, PICTURE_TYPES)
            image = None
            if path is not None:
                try:
                    image = pygame.image.load(str(path))
                    image = image.convert_alpha() if pygame.display.get_surface() else image
                except (pygame.error, OSError) as error:
                    print(f"[metrosim] Could not load {path}: {error}")
            self._pictures[key] = image
        return self._pictures[key]

    def sprite(self, kind: str, state: str = "") -> pygame.Surface | None:
        """The picture for actors of ``kind`` (in ``state``), or ``None``."""
        name = slugify(kind)
        if state:
            image = self.picture("sprites", f"{name}_{slugify(state)}")
            if image is not None:
                return image
        return self.picture("sprites", name)

    def forget(self) -> None:
        """Look for the folders and load every file again (after files changed)."""
        self.directories = []
        for folder in self._folders:
            if folder.is_dir() and folder not in self.directories:
                self.directories.append(folder)
        self._pictures.clear()
