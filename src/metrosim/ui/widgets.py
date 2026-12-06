"""A simple menu that works with the keyboard, the mouse and a joystick."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from . import gfx
from .layout import ACCENT, EDGE, MUTED, PANEL_LIGHT, TEXT


@dataclass
class MenuItem:
    """One line of a menu.

    ``action`` is called when the player presses Enter on it.  An item with
    ``value`` shows a setting; ``change(-1)`` / ``change(+1)`` is called when
    the player presses left / right.
    """

    label: str
    action: Callable[[], None] | None = None
    value: Callable[[], str] | None = None
    change: Callable[[int], None] | None = None
    note: str = ""


class Menu:
    """A list of items, one of which is selected."""

    def __init__(self, items: list[MenuItem], size: int = 24) -> None:
        self.items = items
        self.size = size
        self.selected = 0
        self._rects: list[pygame.Rect] = []
        self._stick_ready = True

    @property
    def row_height(self) -> int:
        return self.size + 20

    @property
    def height(self) -> int:
        return self.row_height * len(self.items)

    # ------------------------------------------------------------------ input
    def move(self, step: int) -> None:
        self.selected = (self.selected + step) % len(self.items)

    def change(self, direction: int) -> None:
        item = self.items[self.selected]
        if item.change is not None:
            item.change(direction)

    def activate(self) -> None:
        item = self.items[self.selected]
        if item.action is not None:
            item.action()
        elif item.change is not None:
            item.change(+1)

    def handle(self, event: pygame.event.Event) -> bool:
        """React to an event.  Returns ``True`` if the menu used it."""
        kind = event.type
        if kind == pygame.KEYDOWN:
            key = event.key
            if key in (pygame.K_UP, pygame.K_w):
                self.move(-1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.move(+1)
            elif key in (pygame.K_LEFT, pygame.K_a):
                self.change(-1)
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.change(+1)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate()
            else:
                return False
            return True
        if kind == pygame.JOYHATMOTION:
            x, y = event.value
            if y:
                self.move(-y)
            elif x:
                self.change(x)
            return bool(x or y)
        if kind == pygame.JOYAXISMOTION and event.axis in (0, 1):
            # The stick works like the arrow keys; it must return to the middle between steps.
            if abs(event.value) < 0.35:
                self._stick_ready = True
            elif self._stick_ready and abs(event.value) > 0.7:
                self._stick_ready = False
                step = 1 if event.value > 0 else -1
                if event.axis == 1:
                    self.move(step)
                else:
                    self.change(step)
                return True
            return False
        if kind == pygame.JOYBUTTONDOWN and event.button == 0:
            self.activate()
            return True
        if kind == pygame.MOUSEMOTION:
            for index, rect in enumerate(self._rects):
                if rect.collidepoint(event.pos):
                    self.selected = index
            return False
        if kind == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, rect in enumerate(self._rects):
                if rect.collidepoint(event.pos):
                    self.selected = index
                    item = self.items[index]
                    if item.change is not None and item.action is None:
                        item.change(-1 if event.pos[0] < rect.centerx else +1)
                    else:
                        self.activate()
                    return True
        return False

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        """Draw the menu into ``rect`` (which should be ``self.height`` high)."""
        self._rects = []
        y = rect.top
        for index, item in enumerate(self.items):
            row = pygame.Rect(rect.left, y, rect.width, self.row_height - 6)
            self._rects.append(row)
            chosen = index == self.selected
            if chosen:
                gfx.panel(surface, row, PANEL_LIGHT, ACCENT, 8, 235, 2)
            else:
                gfx.panel(surface, row, (20, 22, 28), EDGE, 8, 170, 1)
            tone = TEXT if chosen else (206, 210, 216)
            gfx.text(surface, item.label, (row.left + 16, row.centery), self.size, tone, "midleft")
            if item.value is not None:
                value = item.value()
                room = row.width - gfx.text_width(item.label, self.size) - 90
                size = self.size if gfx.text_width(value, self.size) <= room else self.size - 6
                value = gfx.fit_text(value, size, room)
                right = row.right - 34
                gfx.text(surface, value, (right, row.centery), size, ACCENT, "midright")
                if chosen and item.change is not None:
                    width = gfx.text_width(value, size)
                    gfx.triangle(surface, ACCENT, (right - width - 16, row.centery), 7, 180)
                    gfx.triangle(surface, ACCENT, (row.right - 18, row.centery), 7, 0)
            y += self.row_height
        note = self.items[self.selected].note
        if note:
            gfx.paragraph(
                surface, note, pygame.Rect(rect.left + 4, y + 4, rect.width - 8, 80), 15, MUTED
            )


def key_cap(
    surface: pygame.Surface,
    label: str,
    position: tuple[int, int],
    tone: tuple[int, int, int] = (236, 238, 240),
    size: int = 14,
) -> pygame.Rect:
    """Draw the picture of a key (or joystick button) with ``label`` on it."""
    height = size + 10
    cap = pygame.Rect(position[0], position[1], max(34, gfx.text_width(label, size) + 16), height)
    if not label:
        return cap
    pygame.draw.rect(surface, (14, 15, 18), cap.move(0, 2), border_radius=6)
    pygame.draw.rect(surface, (58, 62, 72), cap, border_radius=6)
    pygame.draw.rect(surface, tone, cap, 1, border_radius=6)
    gfx.text(surface, label, cap.center, size, tone, "center")
    return cap
