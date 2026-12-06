"""Fixtures for the tests that open the (invisible) game window."""

from __future__ import annotations

import pygame
import pytest

from metrosim.session import DriveOptions
from metrosim.ui.app import App, AppOptions

HOTAS = "Thrustmaster T.Flight Hotas X"


class FakeJoystick:
    """Stands in for a real joystick: the tests set what it reports."""

    def __init__(self, name: str = HOTAS, axes: int = 5, buttons: int = 12) -> None:
        self.name = name
        self.axes = [0.0] * axes
        self.buttons = [0] * buttons
        self.hat = (0, 0)

    def get_name(self) -> str:
        return self.name

    def get_instance_id(self) -> int:
        return 7

    def get_numaxes(self) -> int:
        return len(self.axes)

    def get_axis(self, index: int) -> float:
        return self.axes[index]

    def get_numbuttons(self) -> int:
        return len(self.buttons)

    def get_button(self, index: int) -> int:
        return self.buttons[index]

    def get_numhats(self) -> int:
        return 1

    def get_hat(self, index: int) -> tuple[int, int]:
        return self.hat


def key_down(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="")


def key_up(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYUP, key=key, mod=0)


def press(app: App, *keys: int) -> None:
    """Press and release keys, one after the other, as the player would."""
    for key in keys:
        app.scene.handle(key_down(key))
        app.scene.handle(key_up(key))
        app.frame(1 / 60)


def click(app: App, position: tuple[int, int]) -> None:
    app.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=position, button=1))
    app.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=position, button=1))
    app.frame(1 / 60)


def advance(app: App, seconds: float, draw_every: int = 30) -> None:
    """Let the game run for ``seconds``; only some of the frames are drawn (that is faster)."""
    for number in range(round(seconds * 60)):
        app.scene.update(1 / 60)
        if number % draw_every == 0:
            app.scene.draw(app.screen)


@pytest.fixture
def start(tmp_path, monkeypatch):
    """Start the game without a window: ``app = start()`` or ``start(line="budapest_m1")``.

    Giving anything about the drive skips the menu.
    """
    monkeypatch.chdir(tmp_path)  # screenshots and "extensions" folders end up here
    apps: list[App] = []

    def start(*, mute: bool = True, menu: bool | None = None, **drive) -> App:
        drive.setdefault("user_folders", False)
        options = AppOptions(
            drive=DriveOptions(**drive),
            skip_menu=(len(drive) > 1) if menu is None else not menu,
            headless=True,
            mute=mute,
            ignore_settings=True,
        )
        app = App(options)
        apps.append(app)
        return app

    yield start
    for app in apps:
        app.shutdown()
