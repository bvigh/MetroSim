"""The driving screen: this is where the game is played."""

from __future__ import annotations

import pygame

from ..core.autopilot import AutoDriver
from ..core.sim import BUTTONS
from ..core.units import format_delta
from ..input.bindings import ACTION_NAMES
from ..input.manager import InputManager
from ..session import DriveOptions, create_game
from . import gfx
from .app import App, Scene
from .desk import Desk
from .hud import Hud, short_name
from .layout import ACCENT, BAD, EDGE, GOOD, MUTED, SIZE, TEXT, WARN, WORLD
from .widgets import Menu, MenuItem, key_cap
from .world import ZOOMS, WorldView

#: Colour of everything that belongs to the joystick.
JOYSTICK_TONE = (120, 190, 255)

#: The simulation always moves in steps of this many seconds.
STEP = 1.0 / 60.0

#: What the help screen shows: heading, then the actions below it.
HELP = [
    ("DRIVING", ["lever_up", "lever_down", "lever_neutral", "emergency_brake", "horn"]),
    ("DOORS", ["doors_open", "doors_close"]),
    ("OUTSIDE THE CAB", ["cab", "walk_left", "walk_right", "action"]),
    ("CALLING", ["call_police", "call_fire", "call_ambulance", "call_control", "announce"]),
    ("THE GAME", ["pause", "help", "zoom", "autopilot", "fullscreen", "screenshot"]),
    ("FOR EXTENSION WRITERS", ["scenario_menu", "debug", "reload"]),
]

TIPS = [
    "Stop with the nose of the train in the green field at the end of the platform.",
    "Keep the doors open until the bar on the desk is full and everybody is on board.",
    "The strip above the picture shows the track ahead: the blue line is where gentle braking"
    " would stop you.",
]

#: When a scenario starts, in words.
TRIGGER_NAMES = {
    "station": "Starts when the doors open at a station.",
    "departure": "Starts when the doors are about to close.",
    "tunnel": "Starts between two stations.",
    "manual": "Only starts from this menu.",
}

FINISH_TITLES = {
    "terminus": "YOU HAVE ARRIVED",
    "overrun": "YOU RAN PAST THE LAST STATION",
    "crash": "THE RUN ENDED IN A CRASH",
}

CATEGORY_NAMES = {
    "stopping": "Stopping",
    "punctuality": "Punctuality",
    "doors": "Doors",
    "speed": "Speed",
    "comfort": "Comfort",
    "signals": "Signals",
    "scenario": "Events",
    "other": "Other",
}


class DriveScene(Scene):
    """One trip along a line."""

    def __init__(self, app: App, options: DriveOptions) -> None:
        super().__init__(app)
        self.options = options
        self.game = create_game(options)
        self.sim = self.game.sim
        spec = self.sim.train.spec
        self.input = InputManager(app.bindings, spec.traction_notches, spec.brake_notches)
        zoom = app.settings.zoom if app.settings.zoom in ZOOMS else ZOOMS[0]
        self.world = WorldView(self.sim, WORLD.size, ppm=zoom, assets=app.assets)
        self.hud = Hud(self.game, self.input.hint)
        self.desk = Desk(self.game, self.input.hint)
        self.autodriver = AutoDriver(self.sim) if options.autopilot else None
        self.debug = False
        #: ``None`` while driving, else "help", "pause", "scenarios" or "summary".
        self.overlay: str | None = None
        self.menu: Menu | None = None
        self._accumulator = 0.0
        self._finished_for = 0.0
        self._mouse_action = False
        self._throttle_hint = 0.0
        for error in self.game.errors:
            # Extensions that could not even be loaded.
            self.game.events.emit("extension_error", error=error)
        app.audio.attach(self.sim)
        self.game.start()
        if self.input.note:
            app.say(self.input.note, 6.0)
        if app.settings.show_help and not app.headless and not app.help_seen:
            self.overlay = "help"
        app.help_seen = True

    def close(self) -> None:
        # After "Start again" the sound already belongs to the new drive.
        if self.app.audio.sim is self.sim:
            self.app.audio.detach()

    # ------------------------------------------------------------------ input
    def handle(self, event: pygame.event.Event) -> None:
        kind = event.type
        if self.overlay is not None:
            if kind in (pygame.JOYAXISMOTION, pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                self.input.handle(event)  # keep track of the throttle while a menu is open
                if kind == pygame.JOYAXISMOTION and self.overlay != "help":
                    self.menu.handle(event)
                return
            if self.overlay == "help":
                if kind in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN):
                    self._close_overlay()
                return
            back = kind == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            back = back or (
                kind == pygame.JOYBUTTONDOWN
                and self.app.bindings.action_for_button(event.button) == "pause"
            )
            if back:
                if self.overlay == "summary":
                    self._to_menu()
                else:
                    self._close_overlay()
            elif self.menu is not None:
                self.menu.handle(event)
            return

        if kind == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_down(event.pos)
        elif kind == pygame.MOUSEBUTTONUP and event.button == 1:
            self.desk.stop_drag()
            self._mouse_action = False
        elif kind == pygame.MOUSEMOTION and self.desk.dragging:
            value = self.desk.lever_at(event.pos)
            if value is not None:
                self.input.lever.set(value)
        elif kind == pygame.MOUSEWHEEL and self._over_lever(pygame.mouse.get_pos()):
            self.input.lever.step(1 if event.y > 0 else -1)
        for action in self.input.handle(event):
            self.do(action)

    def _over_lever(self, position: tuple[int, int]) -> bool:
        return self.desk.lever_slot.inflate(60, 20).collidepoint(position)

    def _mouse_down(self, position: tuple[int, int]) -> None:
        choice = self.hud.choice_at(position)
        if choice is not None:
            self.game.press(f"choice_{choice + 1}")
            return
        if self.desk.start_drag(position):
            value = self.desk.lever_at(position)
            if value is not None:
                self.input.lever.set(value)
            return
        button = self.desk.button_at(position)
        if button is not None:
            if button == "action":
                self._mouse_action = True
            self.game.press(button)

    def do(self, action: str) -> None:
        """Carry out an action of the player."""
        app = self.app
        if action in BUTTONS:
            self.game.press(action)
        elif action == "pause":
            self._open_pause()
        elif action == "help":
            self._open("help")
        elif action == "scenario_menu":
            self._open_scenarios()
        elif action == "debug":
            self.debug = not self.debug
        elif action == "reload":
            loaded = self.game.extensions.reload()
            # New or changed pictures and sounds are picked up as well.
            app.assets.forget()
            app.audio.forget()
            failed = sum(1 for extension in loaded if not extension.ok)
            text = f"Loaded {len(loaded)} extensions again"
            app.say(text + (f" - {failed} with mistakes (F3)" if failed else "."))
        elif action == "autopilot":
            self.set_autopilot(self.autodriver is None)
        elif action == "fullscreen":
            app.toggle_fullscreen()
        elif action == "screenshot":
            app.say(f"Saved {app.screenshot().name}")
        elif action == "zoom":
            app.settings.zoom = self.world.next_zoom()

    def set_autopilot(self, on: bool) -> None:
        """Let the computer drive (or take over again)."""
        self.autodriver = AutoDriver(self.sim) if on else None
        if not on:
            # Take over with the lever where the computer left it - no jolt.
            self.input.lever.set(self.sim.controls.lever)
        self.app.say(
            "The computer drives. Press the key again to take over." if on else "You drive."
        )

    # --------------------------------------------------------------- overlays
    def _open(self, overlay: str, menu: Menu | None = None) -> None:
        self.overlay = overlay
        self.menu = menu
        self.input.release_all()
        self.desk.stop_drag()
        self._mouse_action = False

    def _close_overlay(self) -> None:
        self.overlay = None
        self.menu = None

    def _open_pause(self) -> None:
        items = [
            MenuItem("Continue", self._close_overlay),
            MenuItem("Show the keys", lambda: self._open("help")),
            MenuItem("Keys and joystick ...", self._to_controls),
            MenuItem("Start again", self.restart),
            MenuItem("Back to the menu", self._to_menu),
            MenuItem("Quit the game", self.app.quit),
        ]
        self._open("pause", Menu(items))

    def _open_scenarios(self) -> None:
        director = self.game.director
        items = []
        for scenario in sorted(director.scenarios, key=lambda cls: cls.display_title()):
            note = " ".join((scenario.description or scenario.__doc__ or "").split())
            note = f"{note}  {TRIGGER_NAMES.get(scenario.trigger, '')}".strip()
            items.append(
                MenuItem(
                    scenario.display_title(),
                    lambda chosen=scenario: self.start_scenario(chosen),
                    note=note,
                )
            )
        if director.active is not None:
            title = director.active.display_title()
            items.append(MenuItem(f"Stop the running one: {title}", self._cancel_scenario))
        items.append(MenuItem("Close", self._close_overlay))
        self._open("scenarios", Menu(items, size=20))

    def fits_now(self, scenario) -> bool:
        """Is this the kind of moment at which the scenario normally begins?"""
        sim = self.sim
        if scenario.trigger == "station":
            return sim.at_station is not None and sim.train.is_stopped
        if scenario.trigger == "tunnel":
            return sim.at_station is None and sim.train.is_moving
        # "departure" stories begin with the door buzzer - that moment has to come first.
        return scenario.trigger == "manual"

    def start_scenario(self, scenario) -> None:
        """Start a scenario now if the moment fits - otherwise at its next opportunity."""
        director = self.game.director
        title = scenario.display_title()
        started = director.start(scenario, check=True) if self.fits_now(scenario) else None
        if started is None:
            director.request(scenario)
            self.app.say(f'"{title}" will start at its next opportunity.')
        else:
            self.app.say(f'Started "{title}".')
        self._close_overlay()

    def _cancel_scenario(self) -> None:
        self.game.director.cancel()
        self._close_overlay()

    def restart(self) -> None:
        self.app.switch(DriveScene(self.app, self.options))

    def _to_menu(self) -> None:
        from .menu import MenuScene

        self.app.switch(MenuScene(self.app, self.options))

    def _to_controls(self) -> None:
        from .menu import ControlsScene

        self.app.audio.update(0.0, paused=True)
        self.app.scene = ControlsScene(self.app, back=self)

    def _open_summary(self) -> None:
        items = [
            MenuItem("Drive again", self.restart),
            MenuItem("Back to the menu", self._to_menu),
            MenuItem("Quit the game", self.app.quit),
        ]
        self._open("summary", Menu(items))

    # ----------------------------------------------------------------- update
    def update(self, dt: float) -> None:
        sim = self.sim
        dialog = sim.stage.dialog
        self.input.choosing = dialog is not None and dialog.kind != "button"
        self.input.update(dt)
        running = self.overlay in (None, "summary")
        if running:
            self._warn_about_throttle(dt)
            controls = sim.controls
            if self.autodriver is None:
                controls.lever = self.input.lever.value
            controls.walk = self.input.walk
            controls.action = self.input.action or self._mouse_action
            self._accumulator += dt
            steps = 0
            while self._accumulator >= STEP - 1e-9 and steps < 6:
                if self.autodriver is not None and not sim.finished:
                    self.autodriver.update(STEP)
                self.game.update(STEP)
                self._accumulator -= STEP
                steps += 1
            if steps == 6:
                self._accumulator = 0.0  # the computer is too slow: do not try to catch up
        self.world.update(dt)
        self.hud.update(dt)
        self.desk.update(dt)
        self.desk.autopilot = self.autodriver is not None
        self.app.audio.update(dt, paused=not running)
        if sim.finished and self.overlay is None:
            self._finished_for += dt
            if self._finished_for > 2.5:
                self._open_summary()

    def _warn_about_throttle(self, dt: float) -> None:
        """A throttle that is parked at "power" is ignored - tell the player why."""
        lever = self.input.lever
        ignored = lever.axis_value is not None and lever.axis_value > 0.0 and not lever.armed
        if not ignored or self.autodriver is not None:
            self._throttle_hint = 0.0
            return
        self._throttle_hint -= dt
        if self._throttle_hint <= 0.0:
            self._throttle_hint = 2.0
            self.hud.say("Pull the throttle back to the middle first.", WARN, 3.0)

    # ------------------------------------------------------------------- draw
    def draw(self, surface: pygame.Surface) -> None:
        self.world.draw(surface, WORLD.topleft)
        self.hud.draw_top(surface)
        self.hud.draw_strip(surface, self.world._objective_x())
        self.hud.draw_overlays(surface)
        if self.debug:
            extensions = self.game.extensions
            extra = [
                f"extensions loaded: {len(extensions.extensions)}",
                f"input: {self.input.device}",
            ]
            self.hud.draw_debug(surface, self.app.fps, extra)
        self.desk.draw(surface)
        if self.overlay == "help":
            self._draw_help(surface)
        elif self.overlay == "pause":
            self._draw_menu(surface, "PAUSE", 420)
        elif self.overlay == "scenarios":
            self._draw_menu(surface, "START A SCENARIO", 620, note_room=50)
        elif self.overlay == "summary":
            self._draw_summary(surface)

    def _veil(self, surface: pygame.Surface, strength: int = 150) -> None:
        veil = pygame.Surface(SIZE, pygame.SRCALPHA)
        veil.fill((6, 8, 12, strength))
        surface.blit(veil, (0, 0))

    def _draw_menu(
        self, surface: pygame.Surface, title: str, width: int, note_room: int = 0
    ) -> None:
        self._veil(surface)
        menu = self.menu
        height = menu.height + 84 + note_room
        box = pygame.Rect(0, 0, width, height)
        box.center = (SIZE[0] // 2, SIZE[1] // 2)
        gfx.panel(surface, box, (24, 27, 34), ACCENT, 14, 250, 3)
        gfx.text(surface, title, (box.centerx, box.top + 20), 26, ACCENT, "midtop")
        menu.draw(surface, pygame.Rect(box.left + 24, box.top + 66, width - 48, menu.height))

    def _draw_help(self, surface: pygame.Surface) -> None:
        self._veil(surface, 190)
        box = pygame.Rect(70, 24, 1140, 672)
        gfx.panel(surface, box, (24, 27, 34), ACCENT, 14, 250, 3)
        gfx.text(surface, "HOW TO DRIVE", (box.centerx, box.top + 14), 28, ACCENT, "midtop")
        joystick = self.input.joystick is not None
        bindings = self.app.bindings
        column_width = (box.width - 60) // 2
        left = box.left + 30
        x, y = left, box.top + 60
        for number, (heading, actions) in enumerate(HELP):
            if number == 3:
                # The answers finish the first column; the second one starts.
                gfx.text(surface, "ANSWERS", (x, y), 14, MUTED)
                key_cap(surface, "1 - 4", (x, y + 22))
                text = "Pick an answer" + (" (or use the little hat)" if joystick else "")
                gfx.text(surface, text, (x + 86, y + 25), 17, TEXT)
                x, y = left + column_width, box.top + 60
            gfx.text(surface, heading, (x, y), 14, MUTED)
            y += 22
            for action in actions:
                key_cap(surface, bindings.key_label(action), (x, y))
                offset = 86
                if joystick:
                    key_cap(surface, bindings.button_label(action), (x + 86, y), JOYSTICK_TONE)
                    offset = 150
                gfx.text(surface, ACTION_NAMES.get(action, action), (x + offset, y + 3), 17, TEXT)
                y += 26
            y += 12
        y = box.bottom - 120
        pygame.draw.line(surface, EDGE, (left, y - 10), (box.right - 30, y - 10))
        for tip in TIPS:
            gfx.text(surface, tip, (left, y), 16, (206, 210, 216))
            y += 22
        if self.input.note:
            gfx.text(surface, self.input.note, (left, y + 2), 15, JOYSTICK_TONE)
        position = (box.centerx, box.bottom - 10)
        gfx.text(surface, "Press any key to drive", position, 18, ACCENT, "midbottom")

    def score_lines(self) -> list[tuple[str, int, int]]:
        """The score sheet: ``(reason, how often, points)``, the biggest first."""
        groups: dict[str, list[int]] = {}
        for entry in self.sim.score.entries:
            reason = entry.reason.split(" (")[0]
            groups.setdefault(reason, []).append(entry.points)
        lines = [(reason, len(points), sum(points)) for reason, points in groups.items()]
        return sorted(lines, key=lambda line: -abs(line[2]))

    def _draw_summary(self, surface: pygame.Surface) -> None:
        self._veil(surface, 175)
        sim = self.sim
        score = sim.score
        line = sim.line
        box = pygame.Rect(140, 30, 1000, 660)
        gfx.panel(surface, box, (24, 27, 34), ACCENT, 14, 250, 3)
        title = FINISH_TITLES.get(
            sim.finish_reason, f"THE RUN IS OVER: {sim.finish_reason.upper()}"
        )
        gfx.text(surface, title, (box.centerx, box.top + 18), 28, ACCENT, "midtop")
        route = f"{line.name}   {short_name(line.origin.name)} - {short_name(line.terminus.name)}"
        gfx.text(surface, route, (box.centerx, box.top + 56), 18, TEXT, "midtop")

        # The grade on the left.
        left = box.left + 40
        top = box.top + 100
        grade_box = pygame.Rect(left, top, 150, 150)
        tone = GOOD if score.stars >= 4 else (WARN if score.stars >= 2 else BAD)
        gfx.panel(surface, grade_box, (16, 18, 22), tone, 16, 255, 4)
        gfx.text(
            surface,
            score.grade if score.possible > 0 else "-",
            grade_box.center,
            96,
            tone,
            "center",
        )
        for star in range(5):
            lit = star < score.stars
            gfx.star(surface, ACCENT if lit else EDGE, (left + 20 + star * 28, top + 174), 12, lit)
        gfx.text(surface, f"{score.total} points", (left, top + 198), 24, TEXT)
        if score.possible > 0:
            gfx.text(surface, f"of {score.possible} possible", (left, top + 228), 15, MUTED)
        last = max(sim.arrival_times) if sim.arrival_times else 0
        taken = sim.arrival_times.get(last, sim.time)
        planned = sim.timetable.arrival(last)
        gfx.text(surface, f"time {format_delta(taken)[1:]}", (left, top + 262), 17, TEXT)
        gfx.text(surface, f"timetable {format_delta(planned)[1:]}", (left, top + 284), 15, MUTED)

        # Points per category in the middle.
        x = box.left + 250
        gfx.text(surface, "POINTS FOR", (x, top - 4), 13, MUTED)
        y = top + 20
        for category, points in sorted(score.by_category().items(), key=lambda item: -item[1]):
            gfx.text(surface, CATEGORY_NAMES.get(category, category.title()), (x, y), 18, TEXT)
            tone = GOOD if points > 0 else (BAD if points < 0 else MUTED)
            gfx.text(surface, f"{points:+d}", (x + 250, y), 18, tone, "topright")
            y += 26

        # The single entries on the right.
        x = box.left + 550
        gfx.text(surface, "WHAT HAPPENED", (x, top - 4), 13, MUTED)
        y = top + 20
        for reason, count, points in self.score_lines()[:11]:
            label = f"{count} x {reason}" if count > 1 else reason
            gfx.text(surface, gfx.fit_text(label, 16, 320), (x, y), 16, TEXT)
            tone = GOOD if points > 0 else BAD
            gfx.text(surface, f"{points:+d}", (x + 410, y), 16, tone, "topright")
            y += 23

        menu = self.menu
        menu.draw(
            surface, pygame.Rect(box.centerx - 190, box.bottom - menu.height - 14, 380, menu.height)
        )
