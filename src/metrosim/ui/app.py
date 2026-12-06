"""The window and the main loop.

An :class:`App` shows one :class:`Scene` at a time: the menu, a drive or the
controls screen.  Sixty times per second it passes the events on to the
scene, lets it update and asks it to draw itself.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from ..audio import synth
from ..audio.engine import AudioEngine
from ..config import Settings, config_dir
from ..input.bindings import Bindings
from ..session import DriveOptions
from . import gfx
from .assets import Assets
from .layout import SIZE

#: Frames per second.
FPS = 60


@dataclass
class AppOptions:
    """How the window is started."""

    drive: DriveOptions = field(default_factory=DriveOptions)
    #: Go straight to driving instead of showing the menu.
    skip_menu: bool = False
    #: No window: used by the tests and for making screenshots.
    headless: bool = False
    mute: bool = False
    fullscreen: bool | None = None
    #: Extra folders with pictures and sounds.
    assets: list[Path] = field(default_factory=list)
    #: Do not read or write the settings file.
    ignore_settings: bool = False


class Scene:
    """One screen of the game.  Subclasses fill in the three methods."""

    def __init__(self, app: App) -> None:
        self.app = app

    def handle(self, event: pygame.event.Event) -> None:
        """React to one pygame event."""

    def update(self, dt: float) -> None:
        """Move forward by ``dt`` seconds."""

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the screen."""

    def close(self) -> None:
        """Called when the scene is replaced by another one."""


class App:
    """The game window."""

    def __init__(self, options: AppOptions | None = None) -> None:
        self.options = options or AppOptions()
        options = self.options
        if options.headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        self.settings = Settings() if options.ignore_settings else Settings.load()
        if options.fullscreen is not None:
            self.settings.fullscreen = options.fullscreen
        # Tell pygame the sound format before it opens the sound card.
        pygame.mixer.pre_init(synth.RATE, -16, 2, 512, allowedchanges=0)
        pygame.init()
        if options.mute:
            pygame.mixer.quit()
        self.headless = options.headless or pygame.display.get_driver() == "dummy"
        flags = 0
        if not self.headless:
            # The picture is always 1280 x 720; pygame stretches it to the window.
            flags = pygame.SCALED | pygame.RESIZABLE
            if self.settings.fullscreen:
                flags |= pygame.FULLSCREEN
        self.screen = pygame.display.set_mode(SIZE, flags)
        pygame.display.set_caption("MetroSim")
        self.assets = Assets([config_dir() / "assets", *options.assets])
        gfx.set_font_file(self.assets.font_file())
        self.audio = AudioEngine(self.assets, self.settings.volume, enabled=not options.mute)
        self.bindings = Bindings.from_dict(self.settings.bindings)
        self.clock = pygame.time.Clock()
        self.fps = float(FPS)
        self.running = True
        self.scene: Scene = Scene(self)
        #: A short message for the player (e.g. where a screenshot was saved).
        self.notice = ""
        self._notice_left = 0.0
        #: The keys are explained once, at the first drive.
        self.help_seen = False
        # Imported here: the scenes need the App class above.
        from .drive import DriveScene
        from .menu import MenuScene

        if options.skip_menu:
            self.switch(DriveScene(self, options.drive))
        else:
            self.switch(MenuScene(self, options.drive))

    # ------------------------------------------------------------------ scenes
    def switch(self, scene: Scene) -> None:
        """Show another scene."""
        self.scene.close()
        self.scene = scene

    def quit(self) -> None:
        self.running = False

    def say(self, text: str, seconds: float = 4.0) -> None:
        """Show a short message at the top of the screen."""
        self.notice = text
        self._notice_left = seconds

    # -------------------------------------------------------------- main loop
    def frame(self, dt: float | None = None) -> None:
        """One turn of the main loop: events, update, draw."""
        if dt is None:
            dt = min(0.1, self.clock.tick(FPS) / 1000.0)
            self.fps = self.clock.get_fps() or float(FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            else:
                self.scene.handle(event)
        self.scene.update(dt)
        self.scene.draw(self.screen)
        if self._notice_left > 0.0:
            self._notice_left -= dt
            width = gfx.text_width(self.notice, 16) + 28
            box = pygame.Rect(0, 0, width, 30)
            box.midtop = (SIZE[0] // 2, 6)
            gfx.panel(self.screen, box, (16, 18, 24), (120, 126, 138), 8, 235, 1)
            gfx.text(self.screen, self.notice, box.center, 16, (236, 238, 240), "center")
        pygame.display.flip()

    def run(self) -> int:
        """Run until the player quits.  Returns the exit code of the program."""
        try:
            while self.running:
                self.frame()
        finally:
            self.shutdown()
        return 0

    def run_frames(self, frames: int, dt: float = 1.0 / FPS) -> None:
        """Run a fixed number of frames as fast as possible (tests, screenshots)."""
        for _ in range(frames):
            if not self.running:
                break
            self.frame(dt)

    def shutdown(self) -> None:
        """Save the settings and close the window."""
        self.scene.close()
        self.scene = Scene(self)
        self.settings.bindings = self.bindings.to_dict()
        if not self.options.ignore_settings:
            self.settings.save()
        self.audio.close()
        pygame.quit()

    # ------------------------------------------------------------------ extras
    def toggle_fullscreen(self) -> None:
        """Switch between a window and the whole screen."""
        if self.headless:
            return
        wanted = not self.settings.fullscreen
        try:
            pygame.display.toggle_fullscreen()
        except pygame.error:
            # Not every system can switch a window that is open: make a new one.
            flags = pygame.SCALED | pygame.RESIZABLE | (pygame.FULLSCREEN if wanted else 0)
            try:
                self.screen = pygame.display.set_mode(SIZE, flags)
            except pygame.error as error:
                self.say(f"Full screen is not possible here ({error}).")
                return
        self.settings.fullscreen = wanted

    def screenshot(self, path: Path | str | None = None) -> Path:
        """Save the picture on the screen as a PNG file and return its path."""
        if path is None:
            path = Path.cwd() / f"metrosim-{time.strftime('%Y%m%d-%H%M%S')}.png"
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(self.screen, str(path))
        return path
