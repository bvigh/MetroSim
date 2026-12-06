"""The main menu and the screen for the keys and the joystick."""

from __future__ import annotations

from dataclasses import replace

import pygame

from .. import __version__
from ..api.director import LEVELS
from ..core.autopilot import AutoDriver
from ..core.line import Line, build_line, load_trains, slugify
from ..core.sim import Simulation
from ..input.bindings import (
    ACTION_NAMES,
    ACTIONS,
    AxisBinding,
    AxisFinder,
    ps3_mode_warning,
)
from ..input.manager import InputManager
from ..session import DriveOptions, available_lines
from . import gfx
from .app import App, Scene
from .hud import short_name
from .layout import ACCENT, BAD, EDGE, GOOD, MUTED, PANEL_LIGHT, SIZE, TEXT, WARN
from .widgets import Menu, MenuItem, key_cap
from .world import ZOOMS, WorldView

STEP = 1.0 / 60.0
JOYSTICK_TONE = (120, 190, 255)
SKY = (18, 21, 28)

#: Where the picture of the line starts on the menu screen.
SCENE_TOP = 350

LEVEL_NOTES = {
    "off": "No surprises: just you, the train and the timetable.",
    "calm": "Now and then something unexpected happens.",
    "normal": "A cat, a fire, a thief ... be ready for anything.",
    "chaos": "Something happens at nearly every station. Good luck!",
}


class MenuScene(Scene):
    """Choose what to drive.  A train runs along the chosen line behind the menu."""

    def __init__(self, app: App, options: DriveOptions | None = None) -> None:
        super().__init__(app)
        self.options = replace(options) if options is not None else DriveOptions()
        self.lines = available_lines(self.options)
        if self.options.line not in self.lines:
            self.options.line = next(iter(self.lines))
            self.options.start = self.options.end = None
        self.trains = load_trains()
        self.input = InputManager(app.bindings)  # opens the joystick for the menu
        self.line: Line | None = None
        self.sim: Simulation | None = None
        self.world: WorldView | None = None
        self.autodriver: AutoDriver | None = None
        self.problem = ""
        self._accumulator = 0.0
        self._finished_for = 0.0
        self._level_item = MenuItem("Surprises", value=self.level_text, change=self.change_level)
        self._level_item.note = LEVEL_NOTES.get(self.options.level, "")
        self.menu = Menu(
            [
                MenuItem("Drive!", self.drive),
                MenuItem("Line", value=self.line_text, change=self.change_line),
                MenuItem("Towards", value=self.direction_text, change=self.change_direction),
                MenuItem("From", value=self.start_text, change=self.change_start),
                MenuItem("To", value=self.end_text, change=self.change_end),
                self._level_item,
                MenuItem(
                    "Driver",
                    value=lambda: "the computer" if self.options.autopilot else "you",
                    change=self.change_driver,
                    note="Let the computer drive to see how it is done. F9 swaps during a drive.",
                ),
                MenuItem("Volume", value=self.volume_text, change=self.change_volume),
                MenuItem("Keys and joystick ...", self.controls),
                MenuItem("Quit", app.quit),
            ]
        )
        self.rebuild()

    # ---------------------------------------------------------------- the trip
    def names(self) -> list[str]:
        """The station names of the chosen line, in the direction of travel."""
        names = [station["name"] for station in self.lines[self.options.line].get("stations", [])]
        return names[::-1] if self.options.reverse else names

    def _index(self, name: str | None, default: int) -> int:
        if name is not None:
            wanted = slugify(name)
            for index, other in enumerate(self.names()):
                if slugify(other) == wanted:
                    return index
        return default

    def trip(self) -> tuple[int, int]:
        """Indexes of the first and the last station of the trip."""
        last = len(self.names()) - 1
        first = min(self._index(self.options.start, 0), last - 1)
        return first, max(first + 1, self._index(self.options.end, last))

    def rebuild(self) -> None:
        """Build the chosen trip and put a train on it for the backdrop."""
        options = self.options
        self.problem = ""
        self.line = self.sim = self.world = self.autodriver = None
        try:
            self.line = build_line(
                self.lines[options.line],
                self.trains,
                reverse=options.reverse,
                start=options.start,
                end=options.end,
            )
            self.sim = Simulation(self.line, seed=1)
        except (KeyError, ValueError, IndexError, TypeError) as error:
            # (str() of a KeyError would put quotes around the message.)
            self.problem = f"This line cannot be driven: {error.args[0] if error.args else error}"
            return
        zoom = self.app.settings.zoom if self.app.settings.zoom in ZOOMS else ZOOMS[0]
        size = (SIZE[0], SIZE[1] - SCENE_TOP)
        self.world = WorldView(self.sim, size, ppm=zoom, assets=self.app.assets)
        self.autodriver = AutoDriver(self.sim)
        self.sim.start()
        self._finished_for = 0.0

    # -------------------------------------------------------------- menu items
    def line_text(self) -> str:
        data = self.lines[self.options.line]
        name = str(data.get("name", self.options.line))
        if name.isdigit():
            name = f"line {name}"
        city = str(data.get("city", ""))
        return f"{city} {name}" if city else name

    def change_line(self, direction: int) -> None:
        ids = list(self.lines)
        self.options.line = ids[(ids.index(self.options.line) + direction) % len(ids)]
        self.options.start = self.options.end = None
        self.rebuild()

    def direction_text(self) -> str:
        names = self.names()
        return short_name(names[-1]) if names else "-"

    def change_direction(self, direction: int) -> None:
        self.options.reverse = not self.options.reverse
        self.options.start = self.options.end = None
        self.rebuild()

    def start_text(self) -> str:
        names = self.names()
        return short_name(names[self.trip()[0]]) if len(names) > 1 else "-"

    def end_text(self) -> str:
        names = self.names()
        return short_name(names[self.trip()[1]]) if len(names) > 1 else "-"

    def change_start(self, direction: int) -> None:
        names = self.names()
        first, last = self.trip()
        first = (first + direction) % (len(names) - 1)
        self.options.start = names[first] if first > 0 else None
        if last <= first:
            self.options.end = None
        self.rebuild()

    def change_end(self, direction: int) -> None:
        names = self.names()
        first, last = self.trip()
        count = len(names) - 1 - first  # how many stations can be the last one
        last = first + 1 + (last - first - 1 + direction) % count
        self.options.end = names[last] if last < len(names) - 1 else None
        self.rebuild()

    def level_text(self) -> str:
        return self.options.level

    def change_level(self, direction: int) -> None:
        levels = list(LEVELS)
        now = levels.index(self.options.level) if self.options.level in levels else 0
        self.options.level = levels[(now + direction) % len(levels)]
        self._level_item.note = LEVEL_NOTES.get(self.options.level, "")

    def change_driver(self, direction: int) -> None:
        self.options.autopilot = not self.options.autopilot

    def volume_text(self) -> str:
        if not self.app.audio.enabled:
            return "no sound"
        return f"{round(self.app.settings.volume * 100)} %"

    def change_volume(self, direction: int) -> None:
        settings = self.app.settings
        settings.volume = max(0.0, min(1.0, round(settings.volume * 10 + direction) / 10))
        self.app.audio.set_volume(settings.volume)
        self.app.audio.play("click")

    def drive(self) -> None:
        if self.sim is None:
            self.app.say(self.problem or "This line cannot be driven.")
            return
        settings = self.app.settings
        settings.line = self.options.line
        settings.reverse = self.options.reverse
        settings.level = self.options.level
        from .drive import DriveScene

        self.app.switch(DriveScene(self.app, replace(self.options)))

    def controls(self) -> None:
        self.app.switch(ControlsScene(self.app, back=self))

    # ------------------------------------------------------------------ events
    def handle(self, event: pygame.event.Event) -> None:
        if event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
            self.input.handle(event)
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.menu.selected = len(self.menu.items) - 1  # "Quit" - Enter confirms
                return
            if event.key == pygame.K_F11:
                self.app.toggle_fullscreen()
                return
            if event.key == pygame.K_F12:
                self.app.say(f"Saved {self.app.screenshot().name}")
                return
        self.menu.handle(event)

    def update(self, dt: float) -> None:
        sim = self.sim
        if sim is None or self.world is None or self.autodriver is None:
            return
        self._accumulator = min(self._accumulator + dt, 6 * STEP)
        while self._accumulator >= STEP - 1e-9:
            self.autodriver.update(STEP)
            sim.update(STEP)
            self._accumulator -= STEP
        self.world.update(dt)
        if sim.finished:
            self._finished_for += dt
            if self._finished_for > 4.0:
                self.rebuild()

    # ----------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(gfx.gradient(SIZE, (30, 35, 46), SKY), (0, 0))
        if self.world is not None:
            self.world.draw(surface, (0, SCENE_TOP))
            surface.blit(_fade(SIZE[0], 70, SKY), (0, SCENE_TOP))
        self._draw_title(surface)
        self._draw_menu(surface)
        self._draw_line(surface)
        hint = "UP / DOWN: choose      LEFT / RIGHT: change      ENTER: go"
        box = pygame.Rect(0, 0, gfx.text_width(hint, 14) + 28, 26)
        box.bottomright = (SIZE[0] - 20, SIZE[1] - 12)
        gfx.panel(surface, box, (16, 18, 24), None, 8, 200)
        gfx.text(surface, hint, box.center, 14, (206, 210, 216), "center")

    def _draw_title(self, surface: pygame.Surface) -> None:
        colour = gfx.rgb(self.lines[self.options.line].get("color"), ACCENT)
        pygame.draw.rect(surface, colour, pygame.Rect(40, 34, 10, 64), border_radius=4)
        gfx.text(surface, "MetroSim", (64, 24), 64, TEXT)
        tagline = "Drive the metro. Keep to the timetable. Expect surprises."
        gfx.text(surface, tagline, (66, 88), 19, MUTED)
        gfx.text(surface, f"version {__version__}", (SIZE[0] - 24, 16), 14, MUTED, "topright")

    def _draw_menu(self, surface: pygame.Surface) -> None:
        box = pygame.Rect(40, 128, 500, 572)
        gfx.panel(surface, box, (24, 27, 34), EDGE, 14, 238, 2)
        menu = self.menu
        menu.draw(surface, pygame.Rect(box.left + 16, box.top + 16, box.width - 32, menu.height))
        joystick = self.input.joystick_name
        if joystick:
            text, tone = f"Joystick: {joystick}", JOYSTICK_TONE
        else:
            text, tone = "No joystick found - plug one in whenever you like.", MUTED
        text = gfx.fit_text(text, 14, box.width - 40)
        gfx.text(surface, text, (box.left + 20, box.bottom - 12), 14, tone, "bottomleft")

    def _draw_line(self, surface: pygame.Surface) -> None:
        data = self.lines[self.options.line]
        box = pygame.Rect(580, 128, 660, 212)
        gfx.panel(surface, box, (24, 27, 34), EDGE, 14, 238, 2)
        colour = gfx.rgb(data.get("color"), (128, 128, 128))
        name = str(data.get("name", self.options.line))
        badge = pygame.Rect(box.left + 20, box.top + 18, max(64, gfx.text_width(name, 30) + 28), 44)
        pygame.draw.rect(surface, colour, badge, border_radius=10)
        badge_text = gfx.rgb(data.get("text_color"), gfx.readable_on(colour))
        gfx.text(surface, name, badge.center, 30, badge_text, "center")
        x = badge.right + 16
        title = gfx.fit_text(str(data.get("long_name", name)), 24, box.right - x - 16)
        gfx.text(surface, title, (x, box.top + 16), 24, TEXT)
        place = ", ".join(str(data[key]) for key in ("city", "country") if data.get(key))
        gfx.text(surface, place, (x, box.top + 46), 15, MUTED)
        inner = pygame.Rect(box.left + 20, box.top + 78, box.width - 40, 60)
        if self.problem or self.line is None or self.sim is None:
            gfx.paragraph(surface, self.problem, inner, 16, BAD, max_lines=5)
            return
        used = gfx.paragraph(
            surface, str(data.get("description", "")), inner, 16, TEXT, max_lines=3
        )
        line = self.line
        y = inner.top + max(used, 22) + 10
        length = (line.terminus.position - line.origin.position) / 1000.0
        minutes = self.sim.timetable.duration / 60.0
        facts = f"{len(line.stations)} stations     {length:.1f} km     about {minutes:.0f} minutes"
        gfx.text(surface, facts, (inner.left, y), 16, ACCENT)
        train = line.train
        text = f"Train: {train.name} ({train.cars} cars, {train.length:.0f} m)"
        gfx.text(surface, gfx.fit_text(text, 15, inner.width), (inner.left, y + 24), 15, MUTED)
        era = str(data.get("era", ""))
        if era:
            gfx.text(surface, gfx.fit_text(era, 15, inner.width), (inner.left, y + 44), 15, MUTED)


def _fade(width: int, height: int, colour: tuple[int, int, int]) -> pygame.Surface:
    """A strip that fades from ``colour`` at the top to nothing at the bottom."""
    key = (width, height, colour)
    if key not in _FADES:
        strip = pygame.Surface((width, height), pygame.SRCALPHA)
        for y in range(height):
            alpha = round(255 * (1.0 - y / height) ** 2)
            pygame.draw.line(strip, (*colour, alpha), (0, y), (width, y))
        _FADES[key] = strip
    return _FADES[key]


_FADES: dict[tuple, pygame.Surface] = {}


# ============================================================ keys and joystick
#: The order of the actions on the controls screen.
ORDER = [
    "lever_up",
    "lever_down",
    "lever_neutral",
    "emergency_brake",
    "horn",
    "doors_open",
    "doors_close",
    "cab",
    "walk_left",
    "walk_right",
    "action",
    "call_control",
    "call_police",
    "call_fire",
    "call_ambulance",
    "announce",
    "choice_1",
    "choice_2",
    "choice_3",
    "choice_4",
    "pause",
    "help",
    "zoom",
    "autopilot",
    "fullscreen",
    "screenshot",
    "scenario_menu",
    "debug",
    "reload",
]

#: Actions whose key cannot be changed (Esc must always get you out).
FIXED_KEYS = ("pause",)

#: How long an axis must be held at its end before it is taken (seconds).
AXIS_HOLD = 0.8

AXIS_NAMES = {"lever": "Lever axis (throttle)", "walk": "Walking axis (stick)"}
AXIS_PROMPTS = {
    "lever": "Push the throttle to FULL POWER and hold it there ...",
    "walk": "Push the stick towards the FRONT of the train (right) and hold it ...",
}
AXIS_DEADZONES = {"lever": 0.12, "walk": 0.35}


class ControlsScene(Scene):
    """Change the keys and joystick buttons, and watch what the joystick sends."""

    #: The first column holds everything about driving; the rest goes into the second.
    FIRST_COLUMN = 16
    ROW_HEIGHT = 24
    TOP = 104

    def __init__(self, app: App, back: Scene) -> None:
        super().__init__(app)
        self.back = back
        self.bindings = app.bindings
        self.input = InputManager(app.bindings)
        actions = ORDER + [action for action in ACTIONS if action not in ORDER]
        #: Every line of the list: ``(kind, name)``.
        self.rows: list[tuple[str, str]] = [("action", action) for action in actions]
        self.rows += [
            ("axis", "lever"),
            ("flip", "lever"),
            ("axis", "walk"),
            ("command", "reset"),
            ("command", "back"),
        ]
        self.selected = 0
        #: ``True`` while the screen waits for the new key, button or axis.
        self.capturing = False
        self.message = ""
        self._time = 0.0
        self._rects: list[pygame.Rect] = []
        self._finder = AxisFinder(AXIS_HOLD)
        self._stick_ready = True

    # ------------------------------------------------------------------ helpers
    @property
    def joystick(self):
        return self.input.joystick

    def leave(self) -> None:
        """Remember the bindings and go back to where the player came from."""
        self.app.settings.bindings = self.bindings.to_dict()
        if not self.app.options.ignore_settings:
            self.app.settings.save()
        self.app.switch(self.back)

    def move(self, step: int) -> None:
        self.selected = (self.selected + step) % len(self.rows)

    def other_column(self) -> None:
        first = self.FIRST_COLUMN
        if self.selected < first:
            self.selected = min(self.selected + first, len(self.rows) - 1)
        else:
            self.selected = min(self.selected - first, first - 1)

    def activate(self) -> None:
        """Enter was pressed on the selected line."""
        kind, name = self.rows[self.selected]
        self.message = ""
        if kind == "action":
            self.capturing = True
        elif kind == "axis":
            if self.joystick is None:
                self.message = "Plug in a joystick first."
                return
            self.capturing = True
            self._finder = AxisFinder(AXIS_HOLD)
        elif kind == "flip":
            axis = self.bindings.profile.lever_axis
            if axis is not None:
                self.bindings.bind_axis("lever", replace(axis, invert=not axis.invert))
        elif name == "reset":
            self.bindings.reset()
            self.message = "All keys and buttons are back to what the game started with."
        elif name == "back":
            self.leave()

    # ------------------------------------------------------------------- events
    def handle(self, event: pygame.event.Event) -> None:
        kind = event.type
        if kind in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
            self.input.handle(event)
            return
        if self.capturing:
            self._capture(event)
            return
        if kind == pygame.KEYDOWN:
            key = event.key
            if key == pygame.K_ESCAPE:
                self.leave()
            elif key in (pygame.K_UP, pygame.K_w):
                self.move(-1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.move(+1)
            elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
                self.other_column()
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate()
        elif kind == pygame.JOYHATMOTION:
            x, y = event.value
            if y:
                self.move(-y)
            elif x:
                self.other_column()
        elif kind == pygame.JOYAXISMOTION and event.axis == 1:
            if abs(event.value) < 0.35:
                self._stick_ready = True
            elif self._stick_ready and abs(event.value) > 0.7:
                self._stick_ready = False
                self.move(1 if event.value > 0 else -1)
        elif kind == pygame.JOYBUTTONDOWN and event.button == 0:
            self.activate()
        elif kind == pygame.MOUSEMOTION:
            for index, rect in enumerate(self._rects):
                if rect.collidepoint(event.pos):
                    self.selected = index
        elif kind == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, rect in enumerate(self._rects):
                if rect.collidepoint(event.pos):
                    self.selected = index
                    self.activate()

    def _capture(self, event: pygame.event.Event) -> None:
        """The player presses the new key or button for the selected line."""
        kind, name = self.rows[self.selected]
        escape = event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
        if escape or event.type == pygame.MOUSEBUTTONDOWN:
            self.capturing = False
        elif kind != "action":
            return  # an axis is found in update()
        elif event.type == pygame.KEYDOWN:
            if name in FIXED_KEYS:
                self.message = "Esc always pauses the game. You can choose a joystick button."
                return
            self.bindings.bind_key(name, pygame.key.name(event.key))
            self.capturing = False
        elif event.type == pygame.JOYBUTTONDOWN:
            self.bindings.bind_button(name, event.button)
            self.capturing = False

    def update(self, dt: float) -> None:
        self._time += dt
        self.app.audio.update(dt, paused=True)
        kind, name = self.rows[self.selected]
        joystick = self.joystick
        if not self.capturing or kind != "axis":
            return
        if joystick is None:
            self.capturing = False
            return
        readings = [joystick.get_axis(index) for index in range(joystick.get_numaxes())]
        found = self._finder.update(readings, dt)
        if found is not None:
            axis, invert = found
            self.bindings.bind_axis(name, AxisBinding(axis, invert, AXIS_DEADZONES[name]))
            self.capturing = False
            self.message = f"{AXIS_NAMES[name]}: axis {axis + 1}."

    # ------------------------------------------------------------------ drawing
    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(gfx.gradient(SIZE, (30, 35, 46), SKY), (0, 0))
        gfx.text(surface, "KEYS AND JOYSTICK", (40, 22), 30, ACCENT)
        hint = "ENTER: change the selected line, then press the new key or button.     ESC: back"
        gfx.text(surface, hint, (40, 60), 15, MUTED)
        self._draw_rows(surface)
        self._draw_monitor(surface)

    def _column(self, index: int) -> pygame.Rect:
        column, row = (0, index) if index < self.FIRST_COLUMN else (1, index - self.FIRST_COLUMN)
        return pygame.Rect(
            40 + column * 610, self.TOP + row * self.ROW_HEIGHT, 590, self.ROW_HEIGHT - 2
        )

    def _draw_rows(self, surface: pygame.Surface) -> None:
        for column in range(2):
            x = 40 + column * 610
            gfx.text(surface, "WHAT", (x + 10, self.TOP - 18), 12, MUTED)
            gfx.text(surface, "KEY", (x + 340, self.TOP - 18), 12, MUTED)
            gfx.text(surface, "JOYSTICK", (x + 450, self.TOP - 18), 12, JOYSTICK_TONE)
        self._rects = []
        blink = int(self._time * 3) % 2 == 0
        profile = self.bindings.profile
        for index, (kind, name) in enumerate(self.rows):
            rect = self._column(index)
            self._rects.append(rect)
            chosen = index == self.selected
            if chosen:
                gfx.panel(surface, rect, PANEL_LIGHT, ACCENT, 6, 235, 2)
            tone = TEXT if chosen else (206, 210, 216)
            middle = rect.centery
            left = rect.left + 10
            if chosen and self.capturing:
                prompt = AXIS_PROMPTS[name] if kind == "axis" else "Press the new key or button ..."
                label = AXIS_NAMES[name] if kind == "axis" else ACTION_NAMES.get(name, name)
                gfx.text(surface, gfx.fit_text(label, 15, 180), (left, middle), 15, tone, "midleft")
                if blink or kind == "axis":
                    width = rect.width - 210
                    prompt = gfx.fit_text(prompt, 14, width)
                    gfx.text(surface, prompt, (rect.left + 200, middle), 14, ACCENT, "midleft")
                continue
            if kind == "action":
                gfx.text(surface, ACTION_NAMES.get(name, name), (left, middle), 16, tone, "midleft")
                key = self.bindings.key_label(name)
                key_cap(surface, key, (rect.left + 340, rect.top), size=12)
                button = self.bindings.button_label(name)
                key_cap(surface, button, (rect.left + 450, rect.top), JOYSTICK_TONE, 12)
            elif kind == "axis":
                gfx.text(surface, AXIS_NAMES[name], (left, middle), 16, tone, "midleft")
                axis = getattr(profile, f"{name}_axis")
                value = f"axis {axis.axis + 1}" if axis is not None else "none"
                gfx.text(surface, value, (rect.left + 450, middle), 15, JOYSTICK_TONE, "midleft")
            elif kind == "flip":
                gfx.text(
                    surface, "Lever: pushing forward gives", (left, middle), 16, tone, "midleft"
                )
                axis = profile.lever_axis
                value = "-" if axis is None else ("power" if axis.invert else "brake")
                gfx.text(surface, value, (rect.left + 450, middle), 15, JOYSTICK_TONE, "midleft")
            elif name == "reset":
                gfx.text(
                    surface, "Put everything back as it was", (left, middle), 16, tone, "midleft"
                )
            else:
                gfx.text(surface, "Back", (left, middle), 16, tone, "midleft")
        if self.message:
            gfx.text(surface, self.message, (SIZE[0] - 40, 30), 15, WARN, "topright")

    def _draw_monitor(self, surface: pygame.Surface) -> None:
        box = pygame.Rect(40, 548, 1200, 156)
        gfx.panel(surface, box, (24, 27, 34), EDGE, 12, 238, 2)
        joystick = self.joystick
        x, y = box.left + 18, box.top + 12
        if joystick is None:
            gfx.text(surface, "NO JOYSTICK FOUND", (x, y), 14, MUTED)
            text = (
                "Plug one in - the game notices it at once. With a Thrustmaster T.Flight Hotas X "
                'set the switch at the back to "PC" before you plug it in.'
            )
            gfx.paragraph(surface, text, pygame.Rect(x, y + 26, box.width - 36, 60), 16, TEXT)
            return
        name = joystick.get_name()
        axes = joystick.get_numaxes()
        gfx.text(surface, gfx.fit_text(name.upper(), 14, 560), (x, y), 14, JOYSTICK_TONE)
        warning = ps3_mode_warning(name, axes)
        if warning:
            gfx.text(
                surface, gfx.fit_text(warning, 14, 600), (box.right - 18, y), 14, WARN, "topright"
            )
        # The axes as little sliders.
        profile = self.bindings.profile
        jobs = {}
        if profile.lever_axis is not None:
            jobs[profile.lever_axis.axis] = "lever"
        if profile.walk_axis is not None:
            jobs[profile.walk_axis.axis] = "walk"
        for index in range(min(axes, 8)):
            value = joystick.get_axis(index)
            left = x + (index % 4) * 150
            top = y + 30 + (index // 4) * 34
            job = jobs.get(index, "")
            tone = JOYSTICK_TONE if job else MUTED
            gfx.text(surface, f"axis {index + 1} {job}", (left, top), 12, tone)
            slot = pygame.Rect(left, top + 16, 130, 8)
            pygame.draw.rect(surface, (40, 44, 50), slot, border_radius=3)
            pygame.draw.line(
                surface, EDGE, (slot.centerx, slot.top - 2), (slot.centerx, slot.bottom + 1)
            )
            knob = slot.centerx + round(value * (slot.width / 2 - 4))
            pygame.draw.circle(surface, tone, (knob, slot.centery), 6)
        # The buttons as lamps.
        left = box.left + 640
        gfx.text(surface, "buttons", (left, y + 30), 12, MUTED)
        for index in range(min(joystick.get_numbuttons(), 16)):
            centre = (left + 14 + (index % 8) * 34, y + 62 + (index // 8) * 34)
            down = bool(joystick.get_button(index))
            pygame.draw.circle(surface, GOOD if down else (40, 44, 50), centre, 13)
            pygame.draw.circle(surface, EDGE, centre, 13, 1)
            tone = (16, 18, 22) if down else (206, 210, 216)
            gfx.text(surface, str(index + 1), centre, 13, tone, "center")
        # The hat switch.
        if joystick.get_numhats() > 0:
            hat_x, hat_y = joystick.get_hat(0)
            centre = (box.left + 970, y + 80)
            gfx.text(surface, "hat", (centre[0], y + 30), 12, MUTED, "midtop")
            pygame.draw.circle(surface, (40, 44, 50), centre, 26)
            pygame.draw.circle(surface, EDGE, centre, 26, 1)
            spot = (centre[0] + hat_x * 16, centre[1] - hat_y * 16)
            pygame.draw.circle(surface, GOOD if (hat_x or hat_y) else MUTED, spot, 7)
        # What the game makes of it.
        right = box.right - 18
        gfx.text(surface, "the game reads", (right, y + 30), 12, MUTED, "topright")
        gfx.text(surface, self.lever_text(), (right, y + 50), 18, TEXT, "topright")
        gfx.text(surface, self.walk_text(), (right, y + 78), 15, MUTED, "topright")

    def lever_text(self) -> str:
        """What the throttle means right now: ``"62 % power"``."""
        axis = self.bindings.profile.lever_axis
        joystick = self.joystick
        if axis is None or joystick is None or axis.axis >= joystick.get_numaxes():
            return "no lever axis"
        value = axis.read(joystick.get_axis(axis.axis))
        if value > 0:
            return f"{value * 100:.0f} % power"
        if value < 0:
            return f"{-value * 100:.0f} % brake"
        return "neutral"

    def walk_text(self) -> str:
        axis = self.bindings.profile.walk_axis
        joystick = self.joystick
        if axis is None or joystick is None or axis.axis >= joystick.get_numaxes():
            return ""
        value = axis.read(joystick.get_axis(axis.axis))
        if value > 0:
            return "walking to the front"
        if value < 0:
            return "walking to the rear"
        return "standing"
