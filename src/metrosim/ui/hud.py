"""Everything on the screen that is not the world itself or the driver's desk.

* the top bar: the line with its stations, the clock, the score and the
  distance to the next station;
* the "look ahead" strip: platforms, signals and speed limits further down
  the track than the camera can see;
* messages: dialogs, the objective, radio messages, announcements, score
  changes and mistakes in extensions.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass

import pygame

from ..api.game import Game
from ..core.events import Event
from ..core.line import Station
from ..core.units import format_delta
from . import gfx
from .gfx import Colour, darken, lighten, mix, rgb
from .layout import (
    ACCENT,
    BAD,
    EDGE,
    GOOD,
    MUTED,
    PANEL,
    PANEL_LIGHT,
    STRIP,
    TEXT,
    TOP,
    WARN,
    WORLD,
)

#: The line diagram: left end, right end and the row of the line.
DIAGRAM_LEFT, DIAGRAM_RIGHT, DIAGRAM_Y = 250, 900, 97
#: Station names on the diagram are tilted by this many degrees.
SLANT = 32.0
#: Neighbouring stations are at least this far apart on the diagram, pixels.
MIN_GAP = 24
#: The look-ahead strip shows this much track behind and ahead of the train's front, metres.
STRIP_BEHIND, STRIP_AHEAD = 70.0, 530.0

#: Friendly explanations for things the game refuses to do.
REFUSALS = {
    ("doors_refused", "moving"): "The doors stay closed while the train is moving.",
    ("doors_refused", "no_platform"): "There is no platform here - the doors stay closed.",
    ("doors_refused", "driver_outside"): "You are not in the cab.",
    ("traction_refused", "doors"): "Close the doors before you drive off.",
    ("traction_refused", "driver"): "Nobody is in the cab.",
    ("cab_refused", "moving"): "You cannot leave the cab while the train is moving.",
    ("cab_refused", "too_far"): "Walk back to the cab door first.",
}

#: What the desk buttons are called in dialogs.
BUTTON_NAMES = {
    "doors_open": "OPEN DOORS",
    "doors_close": "CLOSE DOORS",
    "emergency_brake": "EMERGENCY BRAKE",
    "horn": "HORN",
    "cab": "CAB DOOR",
    "action": "ACTION",
    "call_control": "CONTROL",
    "call_police": "POLICE",
    "call_fire": "FIRE BRIGADE",
    "call_ambulance": "AMBULANCE",
    "announce": "ANNOUNCE",
}


@dataclass
class Toast:
    """A short message that pops up and fades away."""

    text: str
    colour: Colour
    duration: float = 3.5
    age: float = 0.0


def short_name(name: str) -> str:
    """``"Porte Maillot (Palais des Congrès)"`` -> ``"Porte Maillot"``."""
    return re.sub(r"\s*\(.*\)\s*$", "", name)


def distance_text(metres: float) -> str:
    """``1234.5`` -> ``"1234 m"``, ``12.34`` -> ``"12.3 m"``."""
    if abs(metres) >= 100.0:
        return f"{metres:.0f} m"
    return f"{metres:.1f} m"


class Hud:
    """The head-up display of the driving screen."""

    def __init__(self, game: Game, hint: Callable[[str], str] | None = None) -> None:
        self.game = game
        self.sim = game.sim
        #: Tells which key (or joystick button) triggers an action, e.g. ``"O"``.
        self.hint = hint or (lambda action: "")
        self.time = 0.0
        self.toasts: list[Toast] = []
        self.errors: list[Toast] = []
        self.hints: list[Toast] = []
        #: Rectangles of the answers of the open dialog, for the mouse.
        self.choice_rects: list[pygame.Rect] = []
        self._labels: dict[tuple, pygame.Surface] = {}
        self._diagram_x = self._layout_diagram()
        events = game.events
        events.subscribe("score_changed", self._on_score)
        events.subscribe("extension_error", self._on_error)
        for name in ("doors_refused", "traction_refused", "cab_refused"):
            events.subscribe(name, self._on_refused)

    # ----------------------------------------------------------------- events
    def _on_score(self, event: Event) -> None:
        points = event.points
        if points == 0:
            return
        colour = GOOD if points > 0 else BAD
        self.toasts.append(Toast(f"{points:+d}   {event.reason}", colour))
        del self.toasts[:-6]

    def _on_error(self, event: Event) -> None:
        self.errors.append(Toast(str(event.get("error", "")), BAD, duration=9.0))
        del self.errors[:-3]

    def _on_refused(self, event: Event) -> None:
        reason = str(event.get("reason", ""))
        text = REFUSALS.get((event.name, reason))
        if text is None:
            text = f"The train is held: {reason.replace('_', ' ')}."
        self.say(text)

    def say(self, text: str, colour: Colour = TEXT, duration: float = 3.0) -> None:
        """Show a hint at the bottom of the world view."""
        if self.hints and self.hints[-1].text == text:
            self.hints[-1].age = 0.0
            return
        self.hints.append(Toast(text, colour, duration))
        del self.hints[:-2]

    def update(self, dt: float) -> None:
        self.time += dt
        for group in (self.toasts, self.errors, self.hints):
            for toast in group:
                toast.age += dt
            group[:] = [toast for toast in group if toast.age < toast.duration]

    # ---------------------------------------------------------------- top bar
    def _layout_diagram(self) -> list[float]:
        """Screen column of every station on the line diagram.

        The gaps follow the real distances, but no two stations come closer
        than :data:`MIN_GAP` - otherwise their names would overlap.
        """
        stations = self.sim.line.stations
        width = DIAGRAM_RIGHT - DIAGRAM_LEFT
        gaps = [b.position - a.position for a, b in zip(stations, stations[1:], strict=False)]
        total = sum(gaps) or 1.0
        wanted = [gap / total * width for gap in gaps]
        minimum = min(MIN_GAP, width / len(gaps))
        spare = sum(max(0.0, gap - minimum) for gap in wanted) or 1.0
        free = width - minimum * len(gaps)
        columns = [float(DIAGRAM_LEFT)]
        for gap in wanted:
            columns.append(columns[-1] + minimum + max(0.0, gap - minimum) / spare * free)
        return columns

    def diagram_x(self, position: float) -> float:
        """Screen column on the line diagram for a position on the line (metres)."""
        stations = self.sim.line.stations
        columns = self._diagram_x
        if position <= stations[0].position:
            return columns[0]
        for index in range(1, len(stations)):
            before, after = stations[index - 1].position, stations[index].position
            if position <= after:
                share = (position - before) / max(1.0, after - before)
                return columns[index - 1] + (columns[index] - columns[index - 1]) * share
        return columns[-1]

    def _label(self, text: str, size: int, colour: Colour) -> pygame.Surface:
        """A tilted station name (made once, then remembered)."""
        key = (text, size, colour)
        if key not in self._labels:
            image = gfx.font(size).render(gfx.fit_text(text, size, 140), True, colour)
            self._labels[key] = pygame.transform.rotozoom(image, SLANT, 1.0)
        return self._labels[key]

    def draw_top(self, surface: pygame.Surface) -> None:
        """The bar at the top of the screen."""
        sim = self.sim
        line = sim.line
        pygame.draw.rect(surface, PANEL, TOP)
        pygame.draw.line(surface, EDGE, TOP.bottomleft, TOP.bottomright)
        colour = rgb(line.color)

        # --- left: the line, the direction, the clock, the timetable, the score
        badge = pygame.Rect(14, 10, 58, 38)
        pygame.draw.rect(surface, colour, badge, border_radius=8)
        size = 28 if len(line.name) <= 2 else 20
        gfx.text(surface, line.name, badge.center, size, rgb(line.text_color), "center")
        gfx.text(surface, line.city.upper(), (82, 11), 12, MUTED)
        pygame.draw.line(surface, TEXT, (82, 36), (90, 36), 2)
        gfx.triangle(surface, TEXT, (90, 36), 5, 0)
        gfx.text(
            surface, gfx.fit_text(short_name(line.direction_name), 16, 136), (98, 27), 16, TEXT
        )

        gfx.text(surface, sim.clock_text, (14, 56), 24, TEXT)
        kind, seconds = sim.schedule_delta()
        if sim.finished:
            label, value, tone = "END OF THE RUN", "", MUTED
        elif kind == "departure":
            label = "DEPARTURE"
            if seconds < 0:
                value, tone = f"in {format_delta(seconds)[1:]}", GOOD
            else:
                value, tone = f"{format_delta(seconds)} late", WARN if seconds < 30 else BAD
        else:
            label = "ARRIVAL"
            if seconds <= 0:
                value, tone = f"{format_delta(seconds)[1:]} to go", GOOD
            else:
                value, tone = f"{format_delta(seconds)} late", WARN if seconds < 30 else BAD
        gfx.text(surface, label, (126, 55), 11, MUTED)
        gfx.text(surface, value, (126, 67), 16, tone)

        gfx.text(surface, "SCORE", (14, 90), 11, MUTED)
        gfx.text(surface, f"{sim.score.total}", (60, 84), 20, ACCENT)
        if sim.score.possible > 0:
            for star in range(5):
                lit = star < sim.score.stars
                gfx.star(surface, ACCENT if lit else EDGE, (150 + star * 15, 95), 6, lit)

        self._draw_diagram(surface, colour)

        # --- right: the next station and how far it is
        target = sim.next_stop
        left = 1030
        pygame.draw.line(surface, EDGE, (left - 14, 10), (left - 14, TOP.bottom - 10))
        if target is None:
            gfx.text(surface, "END OF THE LINE", (left, 12), 12, MUTED)
            gfx.text(surface, short_name(line.terminus.name), (left, 28), 20, TEXT)
            return
        heading = "LAST STATION" if target is line.terminus else "NEXT STATION"
        if sim.express_stations > 0 and target is not line.terminus:
            heading = "DO NOT STOP AT"
        gfx.text(surface, heading, (left, 12), 12, WARN if "NOT" in heading else MUTED)
        gfx.text(surface, gfx.fit_text(short_name(target.name), 20, 236), (left, 27), 20, TEXT)
        distance = target.position - sim.train.position
        tone = TEXT
        if distance < -0.5:
            tone = BAD
        elif abs(distance) <= 1.5 and sim.train.is_stopped:
            tone = GOOD
        gfx.text(surface, distance_text(distance), (1266, 96), 44, tone, "bottomright")
        # How much of this leg is done.
        if target.index > 0:
            previous = line.stations[target.index - 1].position
            share = (sim.train.position - previous) / max(1.0, target.position - previous)
            gfx.progress_bar(surface, pygame.Rect(left, 100, 236, 5), share, colour, border=None)

    def _draw_diagram(self, surface: pygame.Surface, colour: Colour) -> None:
        """The line with all its stations and a marker for the train."""
        sim = self.sim
        stations = sim.line.stations
        columns = self._diagram_x
        y = DIAGRAM_Y
        size = 12 if len(stations) <= 14 else 11
        train_x = self.diagram_x(sim.train.position)
        target = sim.next_stop
        pygame.draw.line(surface, darken(colour, 0.55), (columns[0], y), (columns[-1], y), 6)
        pygame.draw.line(surface, colour, (columns[0], y), (train_x, y), 6)
        for station, column in zip(stations, columns, strict=False):
            x = round(column)
            is_next = station is target
            done = station.index in sim.served or (
                target is not None and station.index < target.index
            )
            done = done or target is None
            if is_next:
                tone, dot = TEXT, (255, 255, 255)
            elif done:
                tone, dot = (112, 118, 128), colour
            else:
                tone, dot = (196, 200, 208), (236, 238, 240)
            label = self._label(short_name(station.name), size + (1 if is_next else 0), tone)
            # The lower left corner of the upright text ends up on the bottom edge.
            text_height = gfx.font(size).get_height()
            shift = text_height * math.sin(math.radians(SLANT))
            surface.blit(label, (x - shift + 4, y - 9 - label.get_height()))
            radius = 6 if is_next or station.is_terminus else 5
            pygame.draw.circle(surface, PANEL, (x, y), radius + 2)
            pygame.draw.circle(surface, dot, (x, y), radius)
            if is_next and int(self.time * 2.5) % 2 == 0:
                pygame.draw.circle(surface, ACCENT, (x, y), radius + 4, 2)
            if station.index in sim.served:
                pygame.draw.circle(surface, PANEL, (x, y), 2)
        # The train: a little arrow under the line.
        x = round(train_x)
        pygame.draw.polygon(surface, PANEL, [(x - 9, y + 16), (x + 9, y + 16), (x, y + 2)])
        pygame.draw.polygon(surface, ACCENT, [(x - 6, y + 14), (x + 6, y + 14), (x, y + 5)])

    # ------------------------------------------------------------ look ahead
    def strip_x(self, position: float) -> float:
        """Screen column on the look-ahead strip for a position on the line."""
        scale = STRIP.width / (STRIP_BEHIND + STRIP_AHEAD)
        return STRIP.left + (position - self.sim.train.position + STRIP_BEHIND) * scale

    def draw_strip(self, surface: pygame.Surface, objective_x: float | None = None) -> None:
        """A map of the track ahead: platforms, signals, speed limits."""
        sim = self.sim
        line = sim.line
        train = sim.train
        front = train.position
        low, high = front - STRIP_BEHIND, front + STRIP_AHEAD
        scale = STRIP.width / (STRIP_BEHIND + STRIP_AHEAD)
        previous = surface.get_clip()
        surface.set_clip(STRIP)
        pygame.draw.rect(surface, (15, 17, 20), STRIP)
        track = STRIP.top + 23
        # Distance marks every 100 m.
        for hundreds in range(1, int(STRIP_AHEAD // 100) + 1):
            x = round(self.strip_x(front + hundreds * 100))
            pygame.draw.line(surface, (48, 52, 60), (x, STRIP.top + 6), (x, STRIP.bottom - 1))
            gfx.text(surface, f"{hundreds * 100}", (x + 3, STRIP.bottom - 12), 11, (88, 94, 104))
        # Speed limits: a coloured band along the top wherever a lower limit applies.
        for zone in line.zones:
            if zone.end < low or zone.start > high:
                continue
            x0, x1 = round(self.strip_x(zone.start)), round(self.strip_x(zone.end))
            pygame.draw.rect(surface, (150, 96, 20), (x0, STRIP.top, max(2, x1 - x0), 5))
            pygame.draw.rect(surface, WARN, (x0, STRIP.top, 2, 12))
            label_x = max(x0, STRIP.left) + 5
            gfx.text(surface, f"{zone.limit_kmh:.0f}", (label_x, STRIP.top + 5), 12, WARN)
        # Platforms.
        for station in line.stations:
            if station.platform_end < low or station.platform_start > high:
                continue
            x0, x1 = self.strip_x(station.platform_start), self.strip_x(station.platform_end)
            served = station.index in sim.served
            tone = (92, 98, 108) if served else (206, 210, 216)
            pygame.draw.rect(
                surface, tone, (round(x0), track + 5, round(x1 - x0), 6), border_radius=2
            )
            stop = round(self.strip_x(station.position))
            pygame.draw.rect(surface, GOOD if not served else tone, (stop - 1, track - 7, 3, 12))
            name = gfx.fit_text(short_name(station.name), 12, 190)
            gfx.text(surface, name, (min(x1, STRIP.right) - 6, STRIP.top + 4), 12, tone, "topright")
        pygame.draw.line(surface, (120, 124, 132), (STRIP.left, track), (STRIP.right, track), 2)
        # Where the train would stand if it braked gently from now on.
        if train.speed > 1.0:
            reach = front + train.braking_distance()
            x0, x1 = round(self.strip_x(front)), round(self.strip_x(reach))
            pygame.draw.line(surface, (120, 200, 255), (x0, track - 9), (x1, track - 9), 2)
            pygame.draw.line(surface, (120, 200, 255), (x1, track - 14), (x1, track - 4), 2)
        # Signals.
        for signal in line.signals:
            if low <= signal.position <= high:
                x = round(self.strip_x(signal.position))
                tone = {"red": BAD, "yellow": WARN}.get(signal.aspect, GOOD)
                pygame.draw.line(surface, (90, 94, 102), (x, track), (x, track - 9))
                pygame.draw.circle(surface, (10, 10, 12), (x, track - 12), 5)
                pygame.draw.circle(surface, tone, (x, track - 12), 4 if signal.is_red else 3)
        # Things on the track.
        for actor in sim.stage.actors:
            if actor.lane != "track" or not actor.visible or not low <= actor.x <= high:
                continue
            x = round(self.strip_x(actor.x))
            if actor.kind == "train":
                length = (actor.length or train.length) * scale
                pygame.draw.rect(surface, BAD, (x, track - 5, round(length), 9), border_radius=3)
            else:
                pygame.draw.polygon(
                    surface, WARN, [(x - 6, track - 2), (x + 6, track - 2), (x, track - 13)]
                )
                gfx.text(surface, "!", (x, track - 13), 11, (20, 20, 20), "midtop")
        # The train itself.
        body = rgb(train.spec.style.get("body"), (220, 220, 220))
        rear = self.strip_x(train.rear_position)
        nose = self.strip_x(front)
        rect = pygame.Rect(round(rear), track - 5, round(nose - rear), 9)
        pygame.draw.rect(surface, (10, 10, 12), rect.inflate(2, 2), border_radius=4)
        pygame.draw.rect(surface, body, rect, border_radius=3)
        pygame.draw.rect(surface, ACCENT, (rect.right - 3, rect.top, 3, rect.height))
        if objective_x is not None and low <= objective_x <= high:
            x = round(self.strip_x(objective_x))
            bounce = math.sin(self.time * 6.0) * 2.0
            gfx.triangle(surface, ACCENT, (x, track - 22 + bounce), 6, 90)
        pygame.draw.line(surface, EDGE, STRIP.bottomleft, STRIP.bottomright)
        surface.set_clip(previous)

    # ---------------------------------------------------------------- overlays
    def draw_overlays(self, surface: pygame.Surface) -> None:
        """Messages on top of the world view."""
        stage = self.sim.stage
        self.choice_rects = []
        y = WORLD.top + 10

        # Radio messages and mistakes in extensions: top left.
        message = stage.current_message
        if message is not None:
            y = self._draw_radio(surface, message.speaker, message.text, y, message.age)
        for toast in self.errors:
            y = self._draw_error(surface, toast, y)

        # Score changes: top right, newest at the bottom.
        row = WORLD.top + 10
        for toast in self.toasts:
            fade = min(1.0, toast.age / 0.15, (toast.duration - toast.age) / 0.5)
            width = gfx.text_width(toast.text, 17) + 24
            slide = (1.0 - min(1.0, toast.age / 0.15)) * 40
            box = pygame.Rect(WORLD.right - width - 12 + slide, row, width, 28)
            gfx.panel(surface, box, (14, 16, 20), toast.colour, 8, round(215 * fade), 2)
            gfx.text(
                surface, toast.text, box.center, 17, toast.colour, "center", alpha=round(255 * fade)
            )
            row += 33

        objective = stage.objective
        if objective is not None:
            width = gfx.text_width(objective.text, 18) + 46
            box = pygame.Rect(0, 0, width, 32)
            box.midtop = (WORLD.centerx, WORLD.top + 10)
            gfx.panel(surface, box, (30, 28, 12), ACCENT, 10, 235, 2)
            pulse = 5 + math.sin(self.time * 5.0)
            gfx.triangle(surface, ACCENT, (box.left + 18, box.centery), pulse, 0)
            gfx.text(surface, objective.text, (box.left + 32, box.centery), 18, TEXT, "midleft")

        announcement = stage.announcement
        bottom = WORLD.bottom - 12
        if announcement is not None:
            bottom = self._draw_caption(surface, announcement.text, bottom, announcement.age)
        for toast in reversed(self.hints):
            fade = min(1.0, (toast.duration - toast.age) / 0.4)
            width = gfx.text_width(toast.text, 17) + 28
            box = pygame.Rect(0, 0, width, 30)
            box.midbottom = (WORLD.centerx, bottom)
            gfx.panel(surface, box, (20, 22, 28), EDGE, 8, round(225 * fade), 1)
            gfx.text(
                surface, toast.text, box.center, 17, toast.colour, "center", alpha=round(255 * fade)
            )
            bottom = box.top - 6

        if stage.dialog is not None:
            self._draw_dialog(surface, stage.dialog)

    def _draw_radio(
        self, surface: pygame.Surface, speaker: str, text: str, y: int, age: float
    ) -> int:
        width = 320
        lines = gfx.wrap(text, 16, width - 62)[:8]
        height = 30 + len(lines) * 19
        box = pygame.Rect(WORLD.left + 12, y, width, height)
        gfx.panel(surface, box, (16, 30, 24), (70, 170, 110), 8, 232, 2)
        # A little handset with radio waves.
        icon = (box.left + 24, box.top + 24)
        pygame.draw.rect(
            surface, (120, 230, 160), (icon[0] - 6, icon[1] - 9, 12, 20), border_radius=3
        )
        pygame.draw.line(
            surface, (120, 230, 160), (icon[0] + 3, icon[1] - 9), (icon[0] + 7, icon[1] - 17), 2
        )
        if int(age * 3) % 2 == 0:
            pygame.draw.arc(
                surface, (120, 230, 160), (icon[0] + 4, icon[1] - 14, 14, 14), -0.6, 1.2, 2
            )
        gfx.text(surface, speaker.upper(), (box.left + 48, box.top + 7), 12, (120, 230, 160))
        row = box.top + 23
        for line in lines:
            gfx.text(surface, line, (box.left + 48, row), 16, (214, 244, 224))
            row += 19
        return box.bottom + 8

    def _draw_error(self, surface: pygame.Surface, toast: Toast, y: int) -> int:
        lines = gfx.wrap(toast.text, 14, 470)[:3]
        box = pygame.Rect(WORLD.left + 12, y, 500, 30 + len(lines) * 17)
        gfx.panel(surface, box, (52, 14, 12), BAD, 8, 235, 2)
        gfx.text(
            surface,
            "MISTAKE IN AN EXTENSION  -  F3 shows the details",
            (box.left + 12, box.top + 7),
            12,
            BAD,
        )
        row = box.top + 23
        for line in lines:
            gfx.text(surface, line, (box.left + 12, row), 14, (255, 220, 214))
            row += 17
        return box.bottom + 8

    def _draw_caption(self, surface: pygame.Surface, text: str, bottom: int, age: float) -> int:
        """A loudspeaker announcement, shown like a subtitle."""
        lines = gfx.wrap(text, 18, 640)[:3]
        width = max(gfx.text_width(line, 18) for line in lines) + 66
        box = pygame.Rect(0, 0, width, 14 + len(lines) * 22)
        box.midbottom = (WORLD.centerx, bottom)
        gfx.panel(surface, box, (18, 20, 30), (120, 150, 220), 10, 228, 2)
        # A loudspeaker.
        x, y = box.left + 22, box.centery
        pygame.draw.polygon(
            surface,
            (170, 196, 255),
            [
                (x - 8, y - 4),
                (x - 2, y - 4),
                (x + 5, y - 10),
                (x + 5, y + 10),
                (x - 2, y + 4),
                (x - 8, y + 4),
            ],
        )
        if int(age * 4) % 2 == 0:
            pygame.draw.arc(surface, (170, 196, 255), (x, y - 9, 16, 18), -1.0, 1.0, 2)
        row = box.top + 7
        for line in lines:
            gfx.text(surface, line, (box.left + 46, row), 18, (232, 238, 255))
            row += 22
        return box.top - 6

    def _draw_dialog(self, surface: pygame.Surface, dialog) -> None:
        if dialog.pause:
            veil = pygame.Surface(WORLD.size, pygame.SRCALPHA)
            veil.fill((0, 0, 0, 120))
            surface.blit(veil, WORLD.topleft)
        # The dialog keeps clear of the driver's cab, so the player still sees the way ahead.
        width = 520
        lines = gfx.wrap(dialog.text, 19, width - 48)[:6]
        kind = dialog.kind
        rows = (len(dialog.choices) + 1) // 2 if kind == "choice" else 1
        height = 54 + len(lines) * 24 + rows * 50 + (16 if dialog.timeout else 6)
        box = pygame.Rect(0, 0, width, height)
        box.topleft = (WORLD.left + 340, WORLD.top + 52)
        urgent = dialog.timeout is not None
        frame = BAD if urgent and (dialog.time_left or 0) < 4 and int(self.time * 4) % 2 else ACCENT
        gfx.panel(surface, box.move(4, 6), (0, 0, 0), None, 12, 90)
        gfx.panel(surface, box, (28, 32, 44), frame, 12, 248, 3)
        title = dialog.title or {"choice": "QUICK!", "button": "CALL", "info": "INFO"}[kind]
        gfx.text(surface, title.upper(), (box.left + 24, box.top + 14), 14, ACCENT)
        row = box.top + 38
        for line in lines:
            gfx.text(surface, line, (box.left + 24, row), 19, TEXT)
            row += 24
        row += 8
        if kind == "choice":
            for index, choice in enumerate(dialog.choices):
                column = index % 2
                rect = pygame.Rect(box.left + 20 + column * 244, row + (index // 2) * 50, 236, 42)
                self.choice_rects.append(rect)
                self._draw_answer(
                    surface, rect, self.hint(f"choice_{index + 1}") or str(index + 1), choice
                )
        elif kind == "button":
            name = BUTTON_NAMES.get(dialog.button, str(dialog.button).replace("_", " ").upper())
            rect = pygame.Rect(box.left + 20, row, width - 40, 42)
            blink = int(self.time * 3) % 2 == 0
            gfx.panel(surface, rect, (70, 26, 22) if blink else (44, 24, 24), BAD, 8, 255, 2)
            key = self.hint(dialog.button)
            text = f"Press  {name}" + (f"   [ {key} ]" if key else "")
            gfx.text(surface, text, rect.center, 20, TEXT, "center")
        else:
            rect = pygame.Rect(0, 0, 200, 42)
            rect.midtop = (box.centerx, row)
            self.choice_rects.append(rect)
            self._draw_answer(surface, rect, self.hint("choice_1") or "1", "OK")
        if dialog.timeout:
            share = max(0.0, (dialog.time_left or 0.0) / dialog.timeout)
            bar = pygame.Rect(box.left + 20, box.bottom - 16, width - 40, 7)
            tone = mix(BAD, GOOD, min(1.0, share * 1.6))
            gfx.progress_bar(surface, bar, share, tone, (14, 16, 22), None)

    def _draw_answer(self, surface: pygame.Surface, rect: pygame.Rect, key: str, text: str) -> None:
        hover = rect.collidepoint(pygame.mouse.get_pos()) if pygame.mouse.get_focused() else False
        gfx.panel(
            surface, rect, lighten(PANEL_LIGHT, 0.12) if hover else PANEL_LIGHT, EDGE, 8, 255, 2
        )
        cap = pygame.Rect(
            rect.left + 7, rect.top + 7, max(28, gfx.text_width(key, 16) + 14), rect.height - 14
        )
        pygame.draw.rect(surface, ACCENT, cap, border_radius=5)
        gfx.text(surface, key, cap.center, 16, (20, 20, 24), "center")
        room = rect.right - cap.right - 16
        size = 18 if gfx.text_width(text, 18) <= room else 15
        label = gfx.fit_text(text, size, room)
        gfx.text(surface, label, (cap.right + 9, rect.centery), size, TEXT, "midleft")

    def choice_at(self, position: tuple[int, int]) -> int | None:
        """Which answer of the open dialog is at this point of the screen?"""
        for index, rect in enumerate(self.choice_rects):
            if rect.collidepoint(position):
                return index
        return None

    # ------------------------------------------------------------------ debug
    def draw_debug(
        self, surface: pygame.Surface, fps: float, extra: list[str] | None = None
    ) -> None:
        """What is going on inside the game (F3) - made for writing extensions."""
        sim = self.sim
        game = self.game
        train = sim.train
        active = game.director.active
        here = sim.at_station
        lines = [
            f"{fps:5.1f} frames per second      time {sim.time:7.1f} s",
            f"train.position {train.position:8.1f} m    speed {train.speed_kmh:5.1f} km/h",
            f"acceleration {train.acceleration:+5.2f} m/s2",
            f"lever {train.notch} ({train.lever:+.2f})   lock: {train.traction_lock or '-'}",
            f"doors {sim.doors.state.value:8s} open for {sim.doors.open_duration:4.1f} s",
            f"station_index {sim.station_index}   at {here.name if here else '-'}",
            f"passengers on board {train.passengers}   waiting {sim.passengers.waiting}",
            f"speed limit {sim.speed_limit_kmh:.0f} km/h   holds {sorted(sim.holds) or '-'}",
            f"scenario: {active.scenario_name() if active else '-'}   level {game.director.level}",
            f"actors {len(sim.stage.actors)}   effects {len(sim.stage.effects)}",
        ]
        lines.extend(extra or [])
        recent = list(sim.events.history)[-9:]
        box = pygame.Rect(
            WORLD.left + 8, WORLD.top + 8, 470, 22 + (len(lines) + len(recent) + 1) * 16
        )
        gfx.panel(surface, box, (8, 10, 14), EDGE, 6, 225, 1)
        row = box.top + 8
        for line in lines:
            gfx.text(surface, line, (box.left + 10, row), 13, (190, 230, 255))
            row += 16
        gfx.text(surface, "latest events:", (box.left + 10, row), 13, MUTED)
        row += 16
        for event in recent:
            gfx.text(surface, f"{event.time:7.1f}  {event.name}", (box.left + 10, row), 13, TEXT)
            row += 16
        # The log of the extensions and their mistakes on the right.
        notes = [(line, TEXT) for line in game.log_lines[-10:]]
        for error in game.errors[-2:]:
            notes.append((str(error), BAD))
            for detail in error.details.strip().splitlines()[-4:]:
                notes.append(("   " + detail.strip(), (255, 200, 190)))
        if notes:
            box = pygame.Rect(WORLD.right - 588, WORLD.top + 8, 580, 14 + len(notes) * 16)
            gfx.panel(surface, box, (8, 10, 14), EDGE, 6, 225, 1)
            row = box.top + 7
            for text, tone in notes:
                gfx.text(surface, gfx.fit_text(text, 13, 560), (box.left + 10, row), 13, tone)
                row += 16


def station_list(stations: list[Station]) -> str:
    """``"Déli pályaudvar - Örs vezér tere"`` for a list of stations."""
    return f"{short_name(stations[0].name)} - {short_name(stations[-1].name)}"
