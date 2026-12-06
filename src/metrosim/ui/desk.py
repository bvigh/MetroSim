"""The driver's desk at the bottom of the screen.

From left to right: the message display, the buttons for calling for help,
the speedometer, the doors, the lever and the emergency brake.  Everything
can be operated with the mouse too: click the buttons, drag the lever.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from ..api.game import Game
from ..core.doors import DoorState
from ..core.events import Event
from ..core.rules import OVERSPEED_TOLERANCE
from ..core.sim import CAB_REACH
from . import gfx
from .gfx import Colour, darken, lighten
from .layout import ACCENT, BAD, DESK, EDGE, GOOD, MUTED, TEXT, WARN

LCD = pygame.Rect(14, 534, 300, 172)
LCD_INK = (150, 255, 184)
LCD_DIM = (70, 130, 96)

#: name, label, colour of the buttons for calling somebody.
CALL_BUTTONS = [
    ("call_police", "POLICE", (44, 96, 210)),
    ("call_fire", "FIRE", (214, 54, 42)),
    ("call_ambulance", "AMBULANCE", (232, 234, 238)),
    ("call_control", "CONTROL", (116, 124, 136)),
    ("announce", "ANNOUNCE", (238, 198, 52)),
    ("horn", "HORN", (238, 134, 42)),
]

DIAL_CENTRE = (662, 618)
DIAL_RADIUS = 82
LEVER_X, LEVER_MIDDLE, LEVER_REACH = 1086, 622, 70


def arc_band(
    surface: pygame.Surface,
    colour: Colour,
    centre: tuple[float, float],
    radius: float,
    width: float,
    start: float,
    end: float,
) -> None:
    """A piece of a ring between two angles (degrees, 0 = right, anticlockwise)."""
    if abs(end - start) < 0.5:
        return
    steps = max(2, int(abs(end - start) / 4))
    outer, inner = [], []
    for step in range(steps + 1):
        angle = math.radians(start + (end - start) * step / steps)
        cos, sin = math.cos(angle), math.sin(angle)
        outer.append((centre[0] + cos * radius, centre[1] - sin * radius))
        inner.append((centre[0] + cos * (radius - width), centre[1] - sin * (radius - width)))
    pygame.draw.polygon(surface, colour, outer + inner[::-1])


class Desk:
    """Draws the desk and tells which control the mouse is on."""

    def __init__(self, game: Game, hint: Callable[[str], str] | None = None) -> None:
        self.game = game
        self.sim = game.sim
        #: Tells which key (or joystick button) triggers an action, e.g. ``"O"``.
        self.hint = hint or (lambda action: "")
        self.time = 0.0
        #: Shown on the display while the computer drives.
        self.autopilot = False
        self._pressed: dict[str, float] = {}
        self._dragging = False
        spec = self.sim.train.spec
        self.dial_max = max(40.0, math.ceil(spec.max_speed_kmh / 10.0) * 10.0 + 10.0)
        self.buttons: dict[str, pygame.Rect] = {}
        for index, (name, _label, _colour) in enumerate(CALL_BUTTONS):
            column, row = index % 3, index // 3
            self.buttons[name] = pygame.Rect(330 + column * 76, 538 + row * 84, 68, 52)
        self.buttons["doors_open"] = pygame.Rect(800, 538, 96, 56)
        self.buttons["doors_close"] = pygame.Rect(906, 538, 96, 56)
        self.buttons["emergency_brake"] = pygame.Rect(1172, 534, 88, 88)
        self.buttons["cab"] = pygame.Rect(1160, 634, 108, 30)
        self.buttons["action"] = pygame.Rect(1160, 672, 108, 30)
        self.lever_slot = pygame.Rect(
            LEVER_X - 34, LEVER_MIDDLE - LEVER_REACH - 14, 68, LEVER_REACH * 2 + 28
        )
        game.events.subscribe("button_pressed", self._on_button)

    # ------------------------------------------------------------------ mouse
    def _on_button(self, event: Event) -> None:
        self._pressed[event.button] = 0.18

    def button_at(self, position: tuple[int, int]) -> str | None:
        """The name of the desk button at this point of the screen."""
        for name, rect in self.buttons.items():
            if rect.collidepoint(position):
                return name
        return None

    def lever_at(self, position: tuple[int, int]) -> float | None:
        """The lever value for a point in the lever slot (``None`` outside it)."""
        if not self._dragging and not self.lever_slot.collidepoint(position):
            return None
        value = (LEVER_MIDDLE - position[1]) / LEVER_REACH
        value = max(-1.0, min(1.0, value))
        return 0.0 if abs(value) < 0.08 else value

    def start_drag(self, position: tuple[int, int]) -> bool:
        """The mouse button went down: is it on the lever?"""
        self._dragging = self.lever_slot.collidepoint(position)
        return self._dragging

    def stop_drag(self) -> None:
        self._dragging = False

    @property
    def dragging(self) -> bool:
        return self._dragging

    def update(self, dt: float) -> None:
        self.time += dt
        for name in list(self._pressed):
            self._pressed[name] -= dt
            if self._pressed[name] <= 0.0:
                del self._pressed[name]

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(gfx.gradient(DESK.size, (58, 62, 70), (30, 32, 38)), DESK.topleft)
        pygame.draw.line(surface, (110, 116, 128), DESK.topleft, DESK.topright, 2)
        pygame.draw.line(surface, (16, 17, 20), (0, DESK.top + 2), (DESK.right, DESK.top + 2), 2)
        self._draw_display(surface)
        self._draw_call_buttons(surface)
        self._draw_speedometer(surface)
        self._draw_force(surface)
        self._draw_doors(surface)
        self._draw_lever(surface)
        self._draw_right(surface)

    def _key_tag(self, surface: pygame.Surface, action: str, corner: tuple[int, int]) -> None:
        """The key that triggers ``action``, as a little label."""
        key = self.hint(action)
        if not key:
            return
        width = gfx.text_width(key, 11) + 8
        tag = pygame.Rect(0, 0, max(16, width), 15)
        tag.bottomright = corner
        pygame.draw.rect(surface, (12, 13, 16), tag, border_radius=4)
        pygame.draw.rect(surface, (120, 126, 138), tag, 1, border_radius=4)
        gfx.text(surface, key, tag.center, 11, TEXT, "center")

    def _cap(
        self,
        surface: pygame.Surface,
        name: str,
        colour: Colour,
        *,
        lit: bool = False,
        round_cap: bool = False,
    ) -> pygame.Rect:
        """A push button.  Returns the rectangle of its top face."""
        rect = self.buttons[name]
        down = name in self._pressed
        face = rect.move(0, 3 if down else 0)
        tone = lighten(colour, 0.35) if lit or down else colour
        radius = rect.width // 2 if round_cap else 9
        pygame.draw.rect(surface, (10, 11, 13), rect.move(0, 5), border_radius=radius)
        pygame.draw.rect(surface, darken(colour, 0.45), rect.move(0, 4), border_radius=radius)
        pygame.draw.rect(surface, tone, face, border_radius=radius)
        pygame.draw.rect(surface, lighten(tone, 0.35), face, 2, border_radius=radius)
        if lit:
            pygame.draw.rect(surface, ACCENT, face.inflate(8, 8), 3, border_radius=radius + 4)
        return face

    # ------------------------------------------------------------- the display
    def status(self) -> tuple[str, Colour]:
        """One line that says what the train is doing."""
        sim = self.sim
        train, doors = sim.train, sim.doors
        station = sim.at_station
        if sim.finished:
            return "END OF THE RUN", LCD_INK
        if train.emergency:
            return "EMERGENCY BRAKE", BAD
        if not sim.driver.in_cab:
            return "DRIVER OUTSIDE - PARKING BRAKE ON", WARN
        if doors.state is DoorState.OPENING:
            return "DOORS OPENING", LCD_INK
        if doors.state is DoorState.WARNING:
            return "DOOR SIGNAL - STAND CLEAR", WARN
        if doors.state is DoorState.CLOSING:
            return "DOORS CLOSING", WARN
        if doors.state is DoorState.OPEN:
            if station is sim.line.terminus:
                return "TERMINUS - EVERYBODY OFF", LCD_INK
            if sim.ready_to_depart:
                return "READY - CLOSE THE DOORS", GOOD
            if not sim.passengers.boarding_done:
                return "PASSENGERS BOARDING ...", LCD_INK
            return "WAIT FOR THE DEPARTURE TIME", LCD_INK
        if sim.holds:
            return f"HELD: {sorted(sim.holds)[0].replace('_', ' ').upper()}", WARN
        if train.is_stopped:
            if station is None:
                return "STOPPED BETWEEN STATIONS", LCD_INK
            if station.index in sim.served:
                return "DOORS CLOSED - READY TO GO", GOOD
            return "AT THE PLATFORM - OPEN THE DOORS", GOOD
        if train.lever > 0.02:
            return "POWER", LCD_INK
        if train.lever < -0.02:
            return "BRAKING", LCD_INK
        return "COASTING", LCD_INK

    def _draw_display(self, surface: pygame.Surface) -> None:
        sim = self.sim
        pygame.draw.rect(surface, (8, 9, 10), LCD.inflate(8, 8), border_radius=8)
        pygame.draw.rect(surface, (14, 30, 22), LCD, border_radius=5)
        pygame.draw.rect(surface, (40, 70, 54), LCD, 1, border_radius=5)
        text, tone = self.status()
        gfx.text(
            surface, gfx.fit_text(text, 15, LCD.width - 20), (LCD.left + 10, LCD.top + 9), 15, tone
        )
        pygame.draw.line(
            surface, LCD_DIM, (LCD.left + 8, LCD.top + 31), (LCD.right - 8, LCD.top + 31)
        )
        row = LCD.top + 38
        if self.autopilot and int(self.time * 2) % 2 == 0:
            gfx.text(surface, "AUTOPILOT", (LCD.right - 10, row), 12, WARN, "topright")
        log = sim.stage.message_log
        if log:
            message = log[-1]
            live = sim.stage.current_message is message
            ink = LCD_INK if live else LCD_DIM
            gfx.text(surface, f"RADIO  {message.speaker.upper()}", (LCD.left + 10, row), 12, ink)
            row += 16
            for line in gfx.wrap(message.text, 13, LCD.width - 20)[:5]:
                gfx.text(surface, line, (LCD.left + 10, row), 13, ink)
                row += 16
        else:
            gfx.text(surface, "RADIO  no messages", (LCD.left + 10, row), 12, LCD_DIM)
        # Passengers on board.
        train = sim.train
        bottom = LCD.bottom - 24
        gfx.text(surface, f"ON BOARD {train.passengers}", (LCD.left + 10, bottom), 12, LCD_INK)
        bar = pygame.Rect(LCD.left + 126, bottom + 2, LCD.width - 138, 9)
        share = train.passengers / max(1, train.capacity)
        gfx.progress_bar(surface, bar, share, LCD_INK, (10, 22, 16), LCD_DIM)

    # ----------------------------------------------------------------- buttons
    def _draw_call_buttons(self, surface: pygame.Surface) -> None:
        dialog = self.sim.stage.dialog
        wanted = dialog.button if dialog is not None and dialog.kind == "button" else None
        blink = int(self.time * 4) % 2 == 0
        for name, label, colour in CALL_BUTTONS:
            face = self._cap(surface, name, colour, lit=name == wanted and blink)
            self._icon(surface, name, face.center, gfx.readable_on(colour))
            rect = self.buttons[name]
            gfx.text(surface, label, (rect.centerx, rect.bottom + 9), 11, TEXT, "midtop")
            self._key_tag(surface, name, (rect.right + 3, rect.bottom + 7))

    def _icon(
        self, surface: pygame.Surface, name: str, centre: tuple[int, int], ink: Colour
    ) -> None:
        x, y = centre
        if name == "call_police":
            gfx.star(surface, ink, (x, y), 15)
        elif name == "call_fire":
            flame = [
                (x, y - 17),
                (x + 9, y - 2),
                (x + 11, y + 8),
                (x + 4, y + 15),
                (x - 5, y + 15),
                (x - 11, y + 7),
                (x - 7, y - 3),
                (x - 3, y + 2),
            ]
            pygame.draw.polygon(surface, ink, flame)
            pygame.draw.circle(surface, (255, 190, 60), (x, y + 8), 5)
        elif name == "call_ambulance":
            pygame.draw.rect(surface, (214, 44, 40), (x - 5, y - 15, 10, 30))
            pygame.draw.rect(surface, (214, 44, 40), (x - 15, y - 5, 30, 10))
        elif name == "call_control":
            pygame.draw.arc(surface, ink, (x - 14, y - 12, 28, 26), 0.2, math.pi - 0.2, 3)
            pygame.draw.rect(surface, ink, (x - 16, y - 2, 7, 13), border_radius=3)
            pygame.draw.rect(surface, ink, (x + 9, y - 2, 7, 13), border_radius=3)
            pygame.draw.line(surface, ink, (x + 12, y + 10), (x + 2, y + 15), 2)
        elif name == "announce":
            horn = [
                (x - 14, y - 4),
                (x - 6, y - 4),
                (x + 4, y - 13),
                (x + 4, y + 13),
                (x - 6, y + 4),
                (x - 14, y + 4),
            ]
            pygame.draw.polygon(surface, ink, horn)
            pygame.draw.arc(surface, ink, (x, y - 10, 14, 20), -1.0, 1.0, 2)
        elif name == "horn":
            pygame.draw.polygon(
                surface, ink, [(x - 15, y - 3), (x + 4, y - 12), (x + 4, y + 12), (x - 15, y + 3)]
            )
            for offset in (-8, 0, 8):
                pygame.draw.line(surface, ink, (x + 8, y + offset), (x + 15, y + offset * 1.5), 2)

    # ------------------------------------------------------------ speedometer
    def _angle(self, kmh: float) -> float:
        """Where the needle points for a speed, in degrees."""
        share = max(0.0, min(1.0, kmh / self.dial_max))
        return 225.0 - 270.0 * share

    def _on_dial(self, kmh: float, radius: float) -> tuple[float, float]:
        angle = math.radians(self._angle(kmh))
        return (
            DIAL_CENTRE[0] + math.cos(angle) * radius,
            DIAL_CENTRE[1] - math.sin(angle) * radius,
        )

    def _draw_speedometer(self, surface: pygame.Surface) -> None:
        sim = self.sim
        train = sim.train
        centre, radius = DIAL_CENTRE, DIAL_RADIUS
        speed = train.speed_kmh
        limit = sim.speed_limit_kmh
        pygame.draw.circle(surface, (10, 11, 13), (centre[0], centre[1] + 3), radius + 9)
        pygame.draw.circle(surface, (150, 156, 168), centre, radius + 7)
        pygame.draw.circle(surface, (18, 20, 24), centre, radius + 4)
        # Above the speed limit the rim is red.
        arc_band(
            surface,
            (150, 30, 26),
            centre,
            radius + 2,
            8,
            self._angle(self.dial_max),
            self._angle(limit),
        )
        arc_band(surface, (40, 110, 66), centre, radius + 2, 8, self._angle(limit), self._angle(0))
        marker = sim.stage.speed_marker
        if marker is not None:
            # A speed an extension wants the player to watch (e.g. "stay above 30").
            arc_band(
                surface,
                (60, 140, 255),
                centre,
                radius + 2,
                8,
                self._angle(marker[0]),
                self._angle(0),
            )
        step = 10
        for value in range(0, int(self.dial_max) + 1, 5):
            major = value % step == 0
            inner = self._on_dial(value, radius - (15 if major else 9))
            pygame.draw.line(
                surface,
                TEXT if major else MUTED,
                inner,
                self._on_dial(value, radius - 5),
                2 if major else 1,
            )
            if value % 20 == 0:
                gfx.text(surface, str(value), self._on_dial(value, radius - 27), 14, TEXT, "center")
        # The limit that is coming up, if it is lower.
        warning = self.next_limit()
        if warning is not None and int(self.time * 3) % 2 == 0:
            tip = self._on_dial(warning[1], radius - 3)
            gfx.triangle(surface, WARN, tip, 9, self._angle(warning[1]) + 180)
        tip = self._on_dial(limit, radius + 3)
        gfx.triangle(surface, BAD, tip, 8, self._angle(limit) + 180)
        if marker is not None:
            gfx.triangle(
                surface,
                (120, 180, 255),
                self._on_dial(marker[0], radius - 3),
                9,
                self._angle(marker[0]) + 180,
            )
            gfx.text(
                surface,
                marker[1],
                self._on_dial(marker[0], radius - 44),
                12,
                (150, 200, 255),
                "center",
            )
        # The needle.
        needle = self._on_dial(speed, radius - 12)
        pygame.draw.line(surface, (255, 120, 50), centre, needle, 4)
        pygame.draw.circle(surface, (70, 74, 82), centre, 9)
        pygame.draw.circle(surface, (160, 166, 178), centre, 4)
        over = speed > limit + OVERSPEED_TOLERANCE
        tone = BAD if over and int(self.time * 5) % 2 == 0 else TEXT
        gfx.text(surface, f"{speed:.0f}", (centre[0], centre[1] + 40), 34, tone, "center")
        gfx.text(surface, "km/h", (centre[0], centre[1] + 62), 12, MUTED, "center")
        gfx.text(
            surface,
            f"LIMIT {limit:.0f}",
            (centre[0] - radius - 6, DESK.bottom - 20),
            13,
            BAD,
            "topleft",
        )
        if warning is not None:
            text = f"{warning[1]:.0f} in {warning[0]:.0f} m"
            gfx.text(
                surface, text, (centre[0] + radius + 6, DESK.bottom - 20), 13, WARN, "topright"
            )

    def next_limit(self) -> tuple[float, float] | None:
        """A lower speed limit that the driver should start braking for.

        Returns ``(distance in metres, limit in km/h)`` or ``None``.
        """
        sim = self.sim
        train = sim.train
        current = sim.speed_limit_kmh
        for position, limit in sim.line.limit_changes_ahead(train.position, 600.0):
            if limit < current:
                distance = position - train.position
                target = limit / 3.6
                needed = max(0.0, train.speed * train.speed - target * target) / (
                    2.0 * train.spec.comfort_brake * 0.7
                )
                if distance <= needed + 160.0:
                    return distance, limit
                return None
            current = limit
        return None

    def _draw_force(self, surface: pygame.Surface) -> None:
        """How hard the train accelerates or brakes, and what passengers put up with."""
        train = self.sim.train
        spec = train.spec
        bar = pygame.Rect(762, 546, 14, 150)
        middle = bar.centery
        scale = (bar.height / 2 - 2) / max(spec.emergency_brake, spec.max_acceleration)
        pygame.draw.rect(surface, (12, 13, 16), bar.inflate(6, 6), border_radius=5)
        pygame.draw.rect(surface, (52, 26, 24), bar, border_radius=3)
        comfort = pygame.Rect(bar.left, 0, bar.width, 0)
        comfort.top = round(middle - spec.comfort_acceleration * scale)
        comfort.height = round((spec.comfort_acceleration + spec.comfort_brake) * scale)
        pygame.draw.rect(surface, (24, 60, 38), comfort)
        value = train.acceleration
        height = round(abs(value) * scale)
        harsh = value > spec.comfort_acceleration or -value > spec.comfort_brake
        tone = BAD if harsh else GOOD
        if value >= 0:
            pygame.draw.rect(surface, tone, (bar.left, middle - height, bar.width, height))
        else:
            pygame.draw.rect(surface, tone, (bar.left, middle, bar.width, height))
        pygame.draw.line(surface, TEXT, (bar.left - 4, middle), (bar.right + 4, middle), 2)
        gfx.text(surface, "+", (bar.centerx, bar.top - 13), 12, MUTED, "midtop")
        gfx.text(surface, "-", (bar.centerx, bar.bottom + 1), 12, MUTED, "midtop")

    # -------------------------------------------------------------------- doors
    def _lamp(
        self, surface: pygame.Surface, centre: tuple[int, int], colour: Colour, on: bool, label: str
    ) -> None:
        pygame.draw.circle(surface, (10, 11, 13), centre, 9)
        if on:
            gfx.glow(surface, colour, centre, 20)
            pygame.draw.circle(surface, colour, centre, 7)
            pygame.draw.circle(surface, lighten(colour, 0.6), (centre[0] - 2, centre[1] - 2), 2)
        else:
            pygame.draw.circle(surface, darken(colour, 0.75), centre, 7)
        gfx.text(surface, label, (centre[0], centre[1] + 12), 10, MUTED, "midtop")

    def _draw_doors(self, surface: pygame.Surface) -> None:
        sim = self.sim
        doors = sim.doors
        allowed, _reason = sim.door_permission()
        can_open = allowed and doors.state in (
            DoorState.CLOSED,
            DoorState.CLOSING,
            DoorState.WARNING,
        )
        blink = int(self.time * 3) % 2 == 0
        face = self._cap(
            surface, "doors_open", (46, 150, 78), lit=can_open and doors.is_closed and blink
        )
        gfx.text(surface, "OPEN", (face.centerx, face.centery - 9), 16, (255, 255, 255), "center")
        gfx.text(surface, "DOORS", (face.centerx, face.centery + 9), 12, (220, 250, 228), "center")
        self._key_tag(surface, "doors_open", (face.right - 3, face.bottom - 3))
        face = self._cap(surface, "doors_close", (196, 52, 44), lit=sim.ready_to_depart and blink)
        gfx.text(surface, "CLOSE", (face.centerx, face.centery - 9), 16, (255, 255, 255), "center")
        gfx.text(surface, "DOORS", (face.centerx, face.centery + 9), 12, (255, 224, 220), "center")
        self._key_tag(surface, "doors_close", (face.right - 3, face.bottom - 3))

        train = sim.train
        self._lamp(surface, (822, 620), (80, 230, 120), doors.is_closed, "CLOSED")
        self._lamp(
            surface, (876, 620), (120, 190, 255), allowed and sim.at_station is not None, "PLATFORM"
        )
        locked = bool(train.traction_lock)
        self._lamp(surface, (930, 620), BAD if locked else (80, 230, 120), True, "TRACTION")
        self._lamp(surface, (984, 620), BAD, train.emergency and blink, "EMERG.")

        # How long the doors have been open, against the shortest stop allowed.
        bar = pygame.Rect(800, 668, 202, 10)
        station = sim.at_station
        if station is not None and not doors.is_closed and station is not sim.line.terminus:
            share = doors.open_duration / max(1.0, station.min_dwell)
            done = share >= 1.0
            gfx.progress_bar(surface, bar, share, GOOD if done else WARN)
            left = sim.timetable.departure(station.index) - sim.time
            if sim.ready_to_depart:
                text, tone = "ready to depart", GOOD
            elif not done:
                text, tone = (
                    f"doors open {doors.open_duration:.0f} s of {station.min_dwell:.0f} s",
                    WARN,
                )
            elif not sim.passengers.boarding_done:
                text, tone = "passengers are boarding", WARN
            else:
                text, tone = f"departure in {max(0.0, left):.0f} s", TEXT
            gfx.text(surface, text, (bar.left, bar.bottom + 5), 12, tone)
        else:
            gfx.progress_bar(surface, bar, 0.0, GOOD)
            gfx.text(surface, "station stop", (bar.left, bar.bottom + 5), 12, (96, 102, 112))
        gfx.text(surface, "DOORS", (bar.left, bar.top - 14), 10, MUTED)

    # -------------------------------------------------------------------- lever
    def _draw_lever(self, surface: pygame.Surface) -> None:
        sim = self.sim
        train = sim.train
        spec = train.spec
        slot = pygame.Rect(LEVER_X - 7, LEVER_MIDDLE - LEVER_REACH - 6, 14, LEVER_REACH * 2 + 12)
        pygame.draw.rect(surface, (22, 24, 28), self.lever_slot.inflate(40, 6), border_radius=10)
        pygame.draw.rect(surface, EDGE, self.lever_slot.inflate(40, 6), 1, border_radius=10)
        pygame.draw.rect(surface, (6, 7, 8), slot, border_radius=7)
        # Green above the middle (power), red below (brake).
        pygame.draw.rect(
            surface,
            (30, 84, 50),
            (slot.left + 4, slot.top + 6, 6, LEVER_REACH - 4),
            border_radius=3,
        )
        pygame.draw.rect(
            surface,
            (100, 34, 30),
            (slot.left + 4, LEVER_MIDDLE + 4, 6, LEVER_REACH - 4),
            border_radius=3,
        )
        marks = [(0.0, "N")]
        marks += [(n / spec.traction_notches, f"T{n}") for n in range(1, spec.traction_notches + 1)]
        marks += [(-n / spec.brake_notches, f"B{n}") for n in range(1, spec.brake_notches + 1)]
        current = train.notch
        for value, label in marks:
            y = round(LEVER_MIDDLE - value * LEVER_REACH)
            active = label == current
            tone = ACCENT if active else MUTED
            pygame.draw.line(
                surface, tone, (LEVER_X - 22, y), (LEVER_X - 10, y), 2 if active else 1
            )
            gfx.text(surface, label, (LEVER_X - 26, y), 12 if active else 11, tone, "midright")
        # The handle follows what the player asks for.
        wanted = sim.controls.lever if sim.driver.in_cab else 0.0
        y = round(LEVER_MIDDLE - wanted * LEVER_REACH)
        tone = (
            (70, 190, 110)
            if wanted > 0.02
            else ((220, 80, 60) if wanted < -0.02 else (150, 156, 168))
        )
        pygame.draw.rect(
            surface, (10, 11, 13), (LEVER_X - 4, min(y, LEVER_MIDDLE), 8, abs(y - LEVER_MIDDLE) + 2)
        )
        grip = pygame.Rect(0, 0, 58, 22)
        grip.center = (LEVER_X + 12, y)
        pygame.draw.rect(surface, (10, 11, 13), grip.move(0, 3), border_radius=8)
        pygame.draw.rect(surface, tone, grip, border_radius=8)
        pygame.draw.rect(surface, lighten(tone, 0.4), grip, 2, border_radius=8)
        for groove in (-10, 0, 10):
            pygame.draw.line(
                surface,
                darken(tone, 0.35),
                (grip.centerx + groove, grip.top + 5),
                (grip.centerx + groove, grip.bottom - 5),
                2,
            )
        label = "EB" if train.emergency else current
        gfx.text(
            surface,
            label,
            (LEVER_X + 30, DESK.bottom - 12),
            18,
            BAD if train.emergency else TEXT,
            "midbottom",
        )
        gfx.text(surface, "LEVER", (LEVER_X - 44, DESK.top + 8), 10, MUTED)
        up, down = self.hint("lever_up"), self.hint("lever_down")
        if up or down:
            gfx.text(surface, f"{up} / {down}", (LEVER_X + 46, DESK.top + 8), 10, MUTED, "topright")

    # --------------------------------------------------------- emergency, cab
    def _draw_right(self, surface: pygame.Surface) -> None:
        sim = self.sim
        rect = self.buttons["emergency_brake"]
        pygame.draw.circle(surface, (236, 196, 40), rect.center, rect.width // 2 + 5)
        pygame.draw.circle(surface, (30, 30, 32), rect.center, rect.width // 2 + 5, 2)
        face = self._cap(
            surface, "emergency_brake", (206, 36, 30), lit=sim.train.emergency, round_cap=True
        )
        gfx.text(
            surface, "EMERGENCY", (face.centerx, face.centery - 8), 11, (255, 255, 255), "center"
        )
        gfx.text(surface, "BRAKE", (face.centerx, face.centery + 7), 13, (255, 255, 255), "center")
        self._key_tag(surface, "emergency_brake", (rect.right + 6, rect.bottom + 4))

        driver = sim.driver
        near_cab = abs(driver.x - sim.cab_door_x) <= CAB_REACH
        if driver.in_cab:
            label, usable = "LEAVE THE CAB", sim.train.is_stopped
        else:
            label, usable = "BACK INTO THE CAB", near_cab
        self._flat_button(surface, "cab", label, usable)
        target = sim.stage.nearest_actor(driver.x) if driver.is_outside else None
        self._flat_button(
            surface, "action", "USE / ACTION", driver.is_outside and target is not None
        )

    def _flat_button(self, surface: pygame.Surface, name: str, label: str, usable: bool) -> None:
        rect = self.buttons[name]
        down = name in self._pressed
        fill = (70, 76, 88) if usable else (40, 43, 50)
        if down:
            fill = lighten(fill, 0.3)
        pygame.draw.rect(surface, fill, rect, border_radius=6)
        pygame.draw.rect(surface, EDGE if not usable else (150, 156, 168), rect, 1, border_radius=6)
        key = self.hint(name)
        room = rect.width - 12 - (gfx.text_width(key, 11) + 12 if key else 0)
        tone = TEXT if usable else (110, 116, 126)
        gfx.text(
            surface,
            gfx.fit_text(label, 11, room),
            (rect.left + 7, rect.centery),
            11,
            tone,
            "midleft",
        )
        self._key_tag(surface, name, (rect.right - 4, rect.bottom - 7))
