"""The side view of the world: scenery, the train, people, actors and effects.

:class:`WorldView` only *reads* the simulation; it never changes it.  That
keeps the rules of the game in ``metrosim.core`` and the pictures here.

The camera stands on the platform and looks across it at the train.  Things
are drawn from the back to the front:

1. the wall behind the track (from :mod:`metrosim.ui.scenery`),
2. signals and speed boards,
3. whatever stands on the track ahead,
4. the train (and everybody riding on it),
5. the platform,
6. the people on the platform, the far ones first,
7. effects, pointers and speech bubbles.
"""

from __future__ import annotations

import math

import pygame

from ..core.doors import DoorState
from ..core.line import Signal
from ..core.passengers import STEP_TIME, Passenger
from ..core.sim import Simulation
from ..core.stage import Actor, Bubble
from . import gfx, sprites
from .assets import Assets
from .scenery import CHUNK, Geometry, Scenery, station_style
from .train_art import TrainArt

#: Zoom levels in pixels per metre (the first one is the default).
ZOOMS = (34.0, 24.0)
#: Where the driver's cab is on the screen, as a share of the width.
CAB_AT = 0.72
#: The camera looks ahead when something is coming up, but the cab stays visible.
CAB_AT_LEAST = 0.3
#: Things at most this far ahead (metres) make the camera look forward.
LOOK_AHEAD = 45.0
#: Where the driver walks across the platform (0 = near the camera, 1 = at the train).
DRIVER_DEPTH = 0.72
#: Actors of these kinds are drawn as people.
PEOPLE = ("person", "passenger", "police", "firefighter", "worker", "thief", "driver")
#: How tall a picture file is drawn for the kinds the game knows, metres.
#: People are as tall as the drawn ones; everything else is one metre.
PICTURE_HEIGHT = {"cat": 0.8, "fire": 2.0, "bomb": 0.9}

LAMP_COLOURS = {"green": (60, 224, 112), "yellow": (255, 200, 44), "red": (255, 52, 40)}


class WorldView:
    """Draws the world as the player sees it."""

    def __init__(
        self,
        sim: Simulation,
        size: tuple[int, int] = (1280, 370),
        *,
        ppm: float = ZOOMS[0],
        assets: Assets | None = None,
    ) -> None:
        self.sim = sim
        self.width, self.height = size
        self.assets = assets
        self.surface = pygame.Surface(size)
        #: A clock for animations.  It keeps running while the game is paused.
        self.time = 0.0
        #: Position (metres) of the left edge of the picture.
        self.camera_x = 0.0
        self._camera_px = 0
        self._lead: float | None = None
        self._bubbles: list[tuple[Bubble, float, float]] = []
        self.set_zoom(ppm)

    # ------------------------------------------------------------------- zoom
    def set_zoom(self, ppm: float) -> None:
        """Change the scale of the picture (pixels per metre)."""
        line = self.sim.line
        floor = float(line.train.style.get("floor_height", 1.1))
        self.g = Geometry(ppm, self.height, round(self.height * 0.65), floor)
        self.scenery = Scenery(line, self.g)
        self.art = TrainArt(line.train, self.g)
        self.tunnel_height = float(station_style(line, None).get("tunnel_height", 4.9))
        self.boards = self._speed_boards()
        self._lead = None
        self.update(0.0)

    def next_zoom(self) -> float:
        """Switch to the next zoom level and return it."""
        levels = list(ZOOMS)
        current = levels.index(self.g.ppm) if self.g.ppm in levels else -1
        ppm = levels[(current + 1) % len(levels)]
        self.set_zoom(ppm)
        return ppm

    @property
    def width_m(self) -> float:
        """Width of the picture in metres."""
        return self.width / self.g.ppm

    def _speed_boards(self) -> list[tuple[float, float]]:
        """Where the speed limit changes: ``(position, new limit in km/h)``."""
        line = self.sim.line
        edges = sorted({edge for zone in line.zones for edge in (zone.start, zone.end)})
        boards = []
        current = line.speed_limit_kmh
        for edge in edges:
            limit = line.speed_limit_kmh_at(edge)
            if limit != current:
                boards.append((edge, limit))
                current = limit
        return boards

    # ----------------------------------------------------------------- camera
    def sx(self, x: float) -> int:
        """Screen column of the position ``x`` (metres along the line)."""
        return round(x * self.g.ppm) - self._camera_px

    def is_visible(self, x: float, margin: float = 3.0) -> bool:
        return self.camera_x - margin <= x <= self.camera_x + self.width_m + margin

    def update(self, dt: float) -> None:
        """Move the camera and the animation clock."""
        self.time += dt
        target = self._wanted_lead()
        if self._lead is None:
            self._lead = target
        else:
            self._lead += (target - self._lead) * (1.0 - math.exp(-dt * 2.2))
        self.camera_x = self.sim.train.position + self._lead
        self._camera_px = round(self.camera_x * self.g.ppm)
        # Paint the scenery that is about to scroll into view - one chunk per
        # frame at most, so that the picture never stutters.
        ahead = math.floor((self.camera_x + self.width_m) / CHUNK)
        for index in (ahead + 1, ahead + 2):
            if self.scenery.prepare(index):
                break

    def _wanted_lead(self) -> float:
        """Where the left edge of the picture should be, relative to the train's front."""
        sim = self.sim
        if sim.driver.is_outside:
            return sim.driver.x - sim.train.position - self.width_m * 0.5
        share = CAB_AT
        ahead = self._interesting_ahead()
        if ahead is not None:
            share = max(CAB_AT_LEAST, min(CAB_AT, 1.0 - (ahead + 6.0) / self.width_m))
        return -share * self.width_m

    def _interesting_ahead(self) -> float | None:
        """Distance to the nearest thing ahead that the player should see."""
        sim = self.sim
        front = sim.train.position
        positions: list[float] = []
        target = self._objective_x()
        if target is not None:
            positions.append(target)
        signal = sim.line.next_signal(front)
        if signal is not None and signal.is_red:
            positions.append(signal.position)
        for actor in sim.stage.actors:
            if actor.lane == "track" and actor.visible:
                positions.append(actor.x)
        distances = [x - front for x in positions if 0.0 < x - front <= LOOK_AHEAD]
        return min(distances) if distances else None

    def _objective_x(self) -> float | None:
        objective = self.sim.stage.objective
        if objective is None:
            return None
        try:
            return objective.target_x
        except TypeError:
            return None

    # ----------------------------------------------------------------- places
    def platform_feet(self, depth: float) -> int:
        """Screen row of the feet of somebody standing on the platform."""
        room = min(72, self.height - self.g.platform_y - 52)
        return self.g.platform_y + 8 + round((1.0 - max(0.0, min(1.0, depth))) * room)

    def person_height(self, depth: float = 1.0) -> float:
        """Height in pixels of a grown-up; people near the camera look bigger."""
        near = 1.0 + (1.0 - max(0.0, min(1.0, depth))) * 0.18
        return sprites.PERSON_HEIGHT * self.g.ppm * near

    def _standing_place(self, x: float, depth: float) -> tuple[int, float]:
        """Feet row and nearness for something that stands beside the track at ``x``."""
        if self.sim.line.station_at(x) is not None:
            return self.platform_feet(depth), 1.0 + (1.0 - depth) * 0.18
        # No platform here: the walkway beside the track.
        return self.g.rail_y + 40, 1.08

    def window_y(self) -> int:
        """Screen row of the middle of the train's windows."""
        return self.g.y(self.art.floor + 1.4)

    # ---------------------------------------------------------------- drawing
    def draw(self, target: pygame.Surface, position: tuple[int, int] = (0, 0)) -> None:
        """Draw the world onto ``target`` with its top left corner at ``position``."""
        surface = self.surface
        scenery = self.scenery
        self._bubbles = []
        first = math.floor(self.camera_x / CHUNK)
        last = math.floor((self.camera_x + self.width_m) / CHUNK)
        columns = [
            (index, index * scenery.chunk_width - self._camera_px)
            for index in range(first, last + 1)
        ]

        for index, column in columns:
            surface.blit(scenery.background(index), (column, 0))
        self._draw_wayside(surface)
        self._draw_track_actors(surface)
        self._draw_train(surface)
        for index, column in columns:
            surface.blit(scenery.foreground(index), (column, scenery.band_top))
        self._draw_platform(surface)
        self._draw_effects(surface)
        self._draw_pointer(surface)
        self._draw_bubbles(surface)

        shake = self.sim.stage.shake
        dx = dy = 0
        if shake > 0.01:
            dx = round(math.sin(self.time * 71.0) * 7.0 * shake)
            dy = round(math.cos(self.time * 53.0) * 5.0 * shake)
        clip = target.get_clip()
        target.set_clip(pygame.Rect(position, (self.width, self.height)).clip(clip))
        target.blit(surface, (position[0] + dx, position[1] + dy))
        target.set_clip(clip)

    # --------------------------------------------------------------- trackside
    def _draw_wayside(self, surface: pygame.Surface) -> None:
        """Signals and speed boards on the far wall."""
        g = self.g
        for position, limit in self.boards:
            if not self.is_visible(position):
                continue
            x, y = self.sx(position), g.y(min(self.tunnel_height - 0.9, 2.1))
            half = max(11, g.px(0.36))
            plate = pygame.Rect(x - half, y - half, half * 2, half * 2)
            pygame.draw.rect(surface, (236, 236, 230), plate.inflate(4, 4), border_radius=4)
            pygame.draw.rect(surface, (16, 16, 18), plate, border_radius=3)
            gfx.text(
                surface, f"{limit:.0f}", plate.center, max(14, half + 4), (255, 255, 255), "center"
            )
            pygame.draw.rect(
                surface, (70, 72, 76), (x - 2, plate.bottom + 2, 4, g.rail_y - 12 - plate.bottom)
            )
        for signal in self.sim.line.signals:
            if self.is_visible(signal.position):
                self._draw_signal(surface, signal)

    def signal_head(self, signal: Signal) -> pygame.Rect:
        """The rectangle of the lamp box of a signal on the screen."""
        g = self.g
        radius = max(3, g.px(0.11))
        height = (radius * 2 + 3) * 3 + 5
        top = g.y(min(self.tunnel_height - 0.3, 3.4))
        return pygame.Rect(self.sx(signal.position) - radius - 4, top, radius * 2 + 8, height)

    def _draw_signal(self, surface: pygame.Surface, signal: Signal) -> None:
        g = self.g
        head = self.signal_head(signal)
        radius = max(3, g.px(0.11))
        post = (86, 88, 92)
        if signal.kind == "temporary":
            # A lamp on a tripod that somebody has put between the rails.
            post = (226, 132, 30)
        pygame.draw.rect(
            surface, post, (head.centerx - 2, head.bottom, 4, g.rail_y - 12 - head.bottom)
        )
        pygame.draw.rect(surface, (14, 14, 16), head, border_radius=4)
        pygame.draw.rect(surface, (70, 72, 78), head, 1, border_radius=4)
        for row, aspect in enumerate(("green", "yellow", "red")):
            centre = (head.centerx, head.top + 4 + radius + row * (radius * 2 + 3))
            colour = LAMP_COLOURS[aspect]
            if signal.aspect == aspect:
                gfx.glow(surface, colour, centre, radius * 5)
                pygame.draw.circle(surface, colour, centre, radius)
                pygame.draw.circle(surface, gfx.lighten(colour, 0.6), centre, max(1, radius // 2))
            else:
                pygame.draw.circle(surface, gfx.darken(colour, 0.78), centre, radius)

    def _draw_track_actors(self, surface: pygame.Surface) -> None:
        g = self.g
        for actor in self.sim.stage.actors:
            if actor.lane != "track" or not actor.visible:
                continue
            if actor.kind == "train":
                # Another train.  ``actor.x`` is its tail.
                length = actor.length or self.sim.line.train.length
                if self.is_visible(actor.x, 4.0) or self.is_visible(actor.x + length, 4.0):
                    self.art.draw(
                        surface,
                        self.sx(actor.x + length),
                        g.rail_y,
                        load=0.6,
                        headlights=False,
                        driver_in_cab=False,
                        time=self.time,
                    )
                continue
            if self.is_visible(actor.x):
                self._draw_actor(surface, actor, self.sx(actor.x), g.rail_y + 3, 1.0)

    # --------------------------------------------------------------- the train
    def _draw_train(self, surface: pygame.Surface) -> None:
        sim = self.sim
        g = self.g
        train = sim.train
        doors = sim.doors
        front = self.sx(train.position)
        span = self.scenery.span_at(train.position)
        self.art.draw(
            surface,
            front,
            g.rail_y,
            door_progress=doors.progress,
            door_warning=doors.state in (DoorState.WARNING, DoorState.CLOSING),
            load=train.passengers / max(1, train.capacity),
            driver_in_cab=sim.driver.in_cab,
            time=self.time,
            dark=1.0 if span.kind == "tunnel" else 0.0,
        )
        # Everybody and everything that rides on the train.
        window = self.window_y()
        for actor in sim.stage.actors:
            if actor.lane != "train" or not actor.visible or not self.is_visible(actor.x):
                continue
            x = self.sx(actor.x)
            if actor.kind in PEOPLE:
                # Only head and shoulders show through the window.
                previous = surface.get_clip()
                top = g.y(self.art.floor + 2.0)
                surface.set_clip(pygame.Rect(x - 40, top, 80, g.y(self.art.floor + 0.85) - top))
                self._draw_actor(surface, actor, x, g.y(self.art.floor), 1.0, label=False)
                surface.set_clip(previous)
            else:
                self._draw_actor(surface, actor, x, window + round(12 * g.ppm / 34), 1.0)
        for voice in sim.stage.voices:
            self._bubbles.append(
                (voice.bubble, self.sx(train.position - voice.offset), window - 12)
            )
        if sim.driver.in_cab and sim.driver.bubble is not None:
            cab = self.sx(train.position - train.spec.cab_length * 0.45)
            self._bubbles.append((sim.driver.bubble, cab, window - 10))

    # ------------------------------------------------------------ the platform
    def _draw_platform(self, surface: pygame.Surface) -> None:
        """Passengers, actors and the driver, the far ones first."""
        sim = self.sim
        things: list[tuple[float, int, object]] = []
        for number, person in enumerate(sim.passengers.people):
            if person.state != "gone" and self.is_visible(person.x, 2.0):
                things.append((person.depth, number, person))
        for number, actor in enumerate(sim.stage.actors):
            if actor.lane == "platform" and actor.visible and self.is_visible(actor.x, 4.0):
                things.append((actor.depth, 10_000 + number, actor))
        if sim.driver.is_outside:
            things.append((DRIVER_DEPTH, 20_000, sim.driver))
        things.sort(key=lambda thing: (-thing[0], thing[1]))
        for depth, _number, thing in things:
            if isinstance(thing, Passenger):
                self._draw_passenger(surface, thing)
            elif isinstance(thing, Actor):
                feet, near = self._standing_place(thing.x, depth)
                self._draw_actor(surface, thing, self.sx(thing.x), feet, near)
            else:
                self._draw_driver(surface)

    def _draw_passenger(self, surface: pygame.Surface, person: Passenger) -> None:
        alpha = 1.0
        if person.state == "boarding":
            alpha = max(0.0, min(1.0, person.timer / STEP_TIME))
        elif person.state == "alighting":
            alpha = max(0.0, min(1.0, 1.0 - person.timer / STEP_TIME))
        walking = None
        if person.moving:
            walking = self.time * (2.5 if person.rushing else 1.5) + person.look % 7
        x = self.sx(person.x)
        rect = sprites.draw_person(
            surface,
            x,
            self.platform_feet(person.depth),
            self.person_height(person.depth),
            person.look,
            facing=person.facing,
            walking=walking,
            mood=person.mood,
            alpha=alpha,
        )
        if person.bubble is not None:
            self._bubbles.append((person.bubble, x, rect.top))

    def _draw_driver(self, surface: pygame.Surface) -> None:
        driver = self.sim.driver
        feet, near = self._standing_place(driver.x, DRIVER_DEPTH)
        x = self.sx(driver.x)
        rect = sprites.draw_person(
            surface,
            x,
            feet,
            sprites.PERSON_HEIGHT * self.g.ppm * near,
            7,
            facing=driver.facing,
            walking=self.time * 2.4 if driver.moving else None,
            outfit=sprites.OUTFITS["driver"],
            item=driver.item,
            using=driver.using,
            time=self.time,
        )
        # A little arrow, so that the player finds their own character.
        bounce = math.sin(self.time * 5.0) * 3.0
        gfx.triangle(surface, (20, 20, 24), (x, rect.top - 11 + bounce), 9, 90)
        gfx.triangle(surface, (120, 200, 255), (x, rect.top - 11 + bounce), 6, 90)
        if driver.bubble is not None:
            self._bubbles.append((driver.bubble, x, rect.top - 16))

    def _draw_actor(
        self,
        surface: pygame.Surface,
        actor: Actor,
        x: int,
        feet: int,
        near: float,
        label: bool = True,
    ) -> None:
        """Draw one actor with its feet at ``(x, feet)``."""
        opacity = actor.opacity
        if opacity < 0.999:
            # Fading away: draw on a see-through layer first.
            layer = pygame.Surface((260, 240), pygame.SRCALPHA)
            top = self._paint_actor(layer, actor, 130, 200, near)
            layer.set_alpha(round(255 * opacity))
            surface.blit(layer, (x - 130, feet - 200))
            top += feet - 200
        else:
            top = self._paint_actor(surface, actor, x, feet, near)
        if label and actor.label and actor.kind != "train":
            gfx.text(surface, actor.label, (x, feet + 4), 13, (255, 255, 255), "midtop", (0, 0, 0))
        if actor.bubble is not None:
            self._bubbles.append((actor.bubble, x, top))

    def _paint_actor(
        self, surface: pygame.Surface, actor: Actor, x: int, feet: int, near: float
    ) -> int:
        """The picture of an actor.  Returns the screen row of its top."""
        unit = self.g.ppm / 34.0 * near
        kind = actor.kind
        picture = self.assets.sprite(kind, actor.state) if self.assets is not None else None
        if picture is not None:
            natural = sprites.PERSON_HEIGHT if kind in PEOPLE else PICTURE_HEIGHT.get(kind, 1.0)
            height = float(actor.data.get("height", natural)) * actor.size * self.g.ppm * near
            width = height * picture.get_width() / max(1, picture.get_height())
            image = pygame.transform.smoothscale(
                picture, (max(1, round(width)), max(1, round(height)))
            )
            if actor.facing < 0:
                image = pygame.transform.flip(image, True, False)
            surface.blit(image, image.get_rect(midbottom=(x, feet)))
            return feet - round(height)
        moving = actor.is_walking or abs(actor.velocity) > 0.05
        if kind in PEOPLE:
            state = actor.state
            walking = None
            if moving or state in ("walk", "run"):
                walking = self.time * (2.6 if state == "run" else 1.5) + (id(actor) % 7)
            rect = sprites.draw_person(
                surface,
                x,
                feet,
                sprites.PERSON_HEIGHT * self.g.ppm * near * actor.size,
                actor.data.get("look", abs(hash(kind)) % 9973 + round(actor.depth * 50)),
                facing=actor.facing,
                walking=walking,
                outfit=sprites.OUTFITS.get(kind) or None,
                mood="angry" if state in ("angry", "arrested") else "neutral",
                using=state in ("arrested", "wave", "spray"),
                item=actor.data.get("item"),
                time=self.time,
            )
            return rect.top
        if kind == "cat":
            state = "walk" if moving and actor.state == "idle" else actor.state
            sprites.draw_cat(surface, x, feet, unit * actor.size, actor.facing, state, self.time)
            return feet - round(28 * unit * actor.size)
        if kind == "fire":
            sprites.draw_fire(surface, x, feet, unit, actor.size, actor.state, self.time)
            return feet - round((36 + 44 * max(0.0, actor.size)) * unit)
        if kind == "bomb":
            sprites.draw_bomb(surface, x, feet - round(10 * unit), unit * actor.size, self.time)
            return feet - round(32 * unit * actor.size)
        sprites.draw_placeholder(surface, x, feet, unit, actor.label or kind)
        return feet - round(44 * unit)

    # ----------------------------------------------------------------- effects
    def _lane_row(self, lane: str) -> int:
        """A sensible screen row for an effect in the given lane."""
        if lane == "train":
            return self.window_y()
        if lane == "track":
            return self.g.rail_y - round(self.g.ppm * 0.8)
        return self.platform_feet(0.5) - round(self.g.ppm * 0.9)

    def _draw_effects(self, surface: pygame.Surface) -> None:
        unit = self.g.ppm / 34.0
        for effect in self.sim.stage.effects:
            if effect.kind == "shake":
                continue
            if effect.kind == "flash":
                veil = pygame.Surface(surface.get_size())
                veil.fill(gfx.rgb(effect.data.get("colour"), (255, 255, 255)))
                veil.set_alpha(round(230 * (1.0 - effect.progress) ** 2))
                surface.blit(veil, (0, 0))
                continue
            if not self.is_visible(effect.x, 12.0):
                continue
            sprites.draw_effect(
                surface,
                effect.kind,
                self.sx(effect.x),
                self._lane_row(effect.lane),
                effect.progress,
                round(effect.x * 10) % 997,
                unit * float(effect.data.get("size", 1.0)),
                effect.data,
            )

    def _draw_pointer(self, surface: pygame.Surface) -> None:
        """An arrow that shows where the current objective is."""
        target_x = self._objective_x()
        if target_x is None:
            return
        target = self.sim.stage.objective.target
        x = self.sx(target_x)
        bounce = math.sin(self.time * 6.0) * 4.0
        yellow, dark = (255, 222, 60), (20, 20, 24)
        if 24 <= x <= self.width - 24:
            if isinstance(target, Signal):
                y = self.signal_head(target).top - 14
            elif isinstance(target, Actor) and target.lane == "track":
                y = self.g.rail_y - round(self.g.ppm * 2.4)
            elif isinstance(target, Actor) and target.lane == "train":
                y = self.window_y() - round(self.g.ppm * 1.2)
            else:
                depth = target.depth if isinstance(target, Actor) else 0.5
                feet, near = self._standing_place(target_x, depth)
                y = feet - round(self.person_height() * near) - 26
            gfx.triangle(surface, dark, (x, y + bounce), 13, 90)
            gfx.triangle(surface, yellow, (x, y + bounce), 9, 90)
            return
        # Not in the picture: an arrow at the edge and the distance.
        here = self.sim.driver.x if self.sim.driver.is_outside else self.sim.train.position
        right = x > self.width - 24
        edge = self.width - 26 + bounce if right else 26 - bounce
        y = round(self.height * 0.56)
        gfx.triangle(surface, dark, (edge, y), 15, 0 if right else 180)
        gfx.triangle(surface, yellow, (edge, y), 11, 0 if right else 180)
        gfx.text(
            surface,
            f"{abs(target_x - here):.0f} m",
            (edge + (-20 if right else 20), y),
            18,
            yellow,
            "midright" if right else "midleft",
            dark,
        )

    def _draw_bubbles(self, surface: pygame.Surface) -> None:
        bounds = surface.get_rect()
        placed: list[pygame.Rect] = []
        for bubble, x, y in sorted(self._bubbles, key=lambda item: item[1]):
            if not -60 <= x <= self.width + 60:
                continue
            fade = min(1.0, (bubble.duration - bubble.age) / 0.35, (bubble.age + 0.05) / 0.15)
            anchor = (max(24, min(self.width - 24, x)), max(70, y))
            rect = sprites.draw_bubble(
                surface, bubble.text, anchor, bubble.style, bounds, fade, placed
            )
            placed.append(rect)
