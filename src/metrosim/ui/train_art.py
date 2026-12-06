"""Pictures of trains, drawn from the ``style`` table of a train type.

A car is painted once and kept; only the doors (which move) and the lights
are drawn again for every frame.
"""

from __future__ import annotations

import pygame

from ..core.train import TrainSpec
from . import gfx
from .gfx import darken, lighten, mix, rgb
from .scenery import Geometry, hash01

#: Measurements that depend on the general shape of the train, in metres.
SHAPES = {
    "modern": {
        "door_width": 1.35,
        "door_height": 1.95,
        "window_bottom": 0.85,
        "window_top": 1.95,
        "wheel": 0.42,
        "body_bottom": 0.42,
        "nose": 0.9,
    },
    "low": {
        "door_width": 1.15,
        "door_height": 1.85,
        "window_bottom": 0.8,
        "window_top": 1.7,
        "wheel": 0.3,
        "body_bottom": 0.22,
        "nose": 0.35,
    },
}

#: How many passengers are shown through the windows, by how full the train is.
CROWDS = (0.0, 0.35, 0.8)


class TrainArt:
    """Draws one type of train at one zoom level."""

    def __init__(self, spec: TrainSpec, geometry: Geometry) -> None:
        self.spec = spec
        self.g = geometry
        style = spec.style
        self.shape = dict(SHAPES.get(style.get("shape", "modern"), SHAPES["modern"]))
        self.height = float(style.get("height", 3.6))
        self.floor = float(style.get("floor_height", 1.1))
        self.body = rgb(style.get("body"), (216, 221, 226))
        self.roof = rgb(style.get("roof"), darken(self.body, 0.3))
        self.skirt = rgb(style.get("skirt"), (42, 46, 51))
        self.window = rgb(style.get("window"), (27, 39, 51))
        self.door = rgb(style.get("door"), self.body)
        self.front = rgb(style.get("front"), self.body)
        self.interior = rgb(style.get("interior"), (233, 228, 216))
        self.window_band = rgb(style["window_band"]) if style.get("window_band") else None
        self.stripe = rgb(style["stripe"]) if style.get("stripe") else None
        self.ppm = geometry.ppm
        self.car_width = round(spec.car_length * self.ppm)
        #: Rows above the rail that the car pictures cover.
        self.top_margin = 6
        self.picture_height = round(self.height * self.ppm) + self.top_margin + 4
        self._cars: dict[tuple[int, int], pygame.Surface] = {}
        self._leaf = self._paint_leaf()
        self._beam_picture: pygame.Surface | None = None
        # Door centres of every car, in metres from the *rear* end of that car.
        self.doors: list[list[float]] = [[] for _ in range(spec.cars)]
        for offset in spec.door_offsets():
            car = min(spec.cars - 1, int(offset // spec.car_length))
            self.doors[car].append((car + 1) * spec.car_length - offset)

    # -------------------------------------------------------------- geometry
    def _y(self, metres: float) -> int:
        """Row inside a car picture for a height above the rails."""
        return self.picture_height - 4 - round(metres * self.ppm)

    def _px(self, metres: float) -> int:
        return round(metres * self.ppm)

    # ---------------------------------------------------------------- painting
    def car(self, index: int, crowd: int) -> pygame.Surface:
        """The picture of car ``index`` (0 = the leading car)."""
        key = (index, crowd)
        if key not in self._cars:
            self._cars[key] = self._paint_car(index, crowd)
        return self._cars[key]

    def _paint_car(self, index: int, crowd: int) -> pygame.Surface:
        spec = self.spec
        shape = self.shape
        width = self.car_width
        surface = pygame.Surface((width, self.picture_height), pygame.SRCALPHA)
        y, px = self._y, self._px
        leading = index == 0
        trailing = index == spec.cars - 1
        low = spec.style.get("shape") == "low"
        body_bottom = shape["body_bottom"]
        gap = 0 if low else px(0.22)  # the gangway between two cars
        left = 0 if trailing else gap
        right = width if leading else width - gap
        nose = px(shape["nose"])

        # --- running gear --------------------------------------------------
        wheel = px(shape["wheel"])
        if low:
            # An articulated unit: neighbouring sections share the bogie between them.
            bogies = [0.22 if trailing else 0.0, 0.78 if leading else 1.0]
        else:
            bogies = [0.17, 0.83]
        tyres = bool(spec.style.get("tyres"))
        if tyres:
            wheel = px(0.5)  # rubber tyres are bigger than steel wheels
        for share in bogies:
            centre = round(width * share)
            pygame.draw.rect(surface, (34, 36, 40), (centre - px(1.25), y(0.62), px(2.5), px(0.3)))
            for side in (-1, 1):
                wheel_x = centre + side * px(0.95)
                pygame.draw.circle(surface, (26, 27, 30), (wheel_x, y(0) - wheel), wheel)
                hub = wheel * 3 // 5 if tyres else wheel // 3
                pygame.draw.circle(surface, (92, 94, 98), (wheel_x, y(0) - wheel), max(2, hub))
                if tyres:
                    # ... with a grey rim, and a little guide wheel lying flat next to them.
                    pygame.draw.circle(surface, (40, 42, 46), (wheel_x, y(0) - wheel), hub // 2)
                    guide = pygame.Rect(0, 0, px(0.5), max(2, px(0.12)))
                    guide.center = (wheel_x + side * px(0.75), y(0.36))
                    pygame.draw.rect(surface, (26, 27, 30), guide, border_radius=2)
        # Equipment boxes under the floor.
        for number in range(3):
            start = 0.32 + number * 0.14
            pygame.draw.rect(
                surface,
                darken(self.skirt, 0.1 * (number % 2)),
                (round(width * start), y(body_bottom + 0.02), px(1.6), px(body_bottom - 0.12)),
            )

        # --- body -----------------------------------------------------------
        body_rect = pygame.Rect(
            left, y(self.height - 0.12), right - left, y(body_bottom) - y(self.height - 0.12)
        )
        if leading or trailing:
            radius = nose
            pygame.draw.rect(
                surface,
                self.body,
                body_rect,
                border_top_right_radius=radius if leading else 0,
                border_bottom_right_radius=radius // 3 if leading else 0,
                border_top_left_radius=radius if trailing and not leading else 0,
                border_bottom_left_radius=radius // 3 if trailing and not leading else 0,
            )
        else:
            pygame.draw.rect(surface, self.body, body_rect)
        # Roof and skirt.
        roof_rect = pygame.Rect(left + (nose // 2 if trailing else 0), y(self.height), 0, px(0.16))
        roof_rect.width = (
            right - left - (nose // 2 if leading else 0) - (nose // 2 if trailing else 0)
        )
        pygame.draw.rect(surface, self.roof, roof_rect, border_radius=3)
        pygame.draw.rect(
            surface, self.skirt, (left + 2, y(body_bottom + 0.14), right - left - 4, px(0.14))
        )
        pygame.draw.line(
            surface,
            lighten(self.body, 0.5),
            (left + 6, y(self.height - 0.14)),
            (right - 6, y(self.height - 0.14)),
        )
        pygame.draw.line(
            surface,
            darken(self.body, 0.2),
            (left + 2, y(self.floor - 0.02)),
            (right - 2, y(self.floor - 0.02)),
        )
        if self.stripe is not None:
            pygame.draw.rect(
                surface, self.stripe, (left, y(self.floor + 0.55), right - left, px(0.22))
            )

        # --- windows --------------------------------------------------------
        window_bottom = self.floor + shape["window_bottom"]
        window_top = self.floor + shape["window_top"]
        cab = px(spec.cab_length)
        usable_left = left + (cab if trailing else px(0.25))
        usable_right = right - (cab if leading else px(0.25))
        if self.window_band is not None:
            pygame.draw.rect(
                surface,
                self.window_band,
                (
                    usable_left - px(0.1),
                    y(window_top + 0.08),
                    usable_right - usable_left + px(0.2),
                    px(window_top - window_bottom + 0.16),
                ),
                border_radius=4,
            )
        door_half = px(shape["door_width"] / 2)
        door_centres = [px(metres) for metres in self.doors[index]]
        edges = sorted(
            [usable_left]
            + [
                edge
                for centre in door_centres
                for edge in (centre - door_half - px(0.12), centre + door_half + px(0.12))
            ]
            + [usable_right]
        )
        lit = mix(self.interior, (255, 240, 200), 0.3)
        for start, end in zip(edges[::2], edges[1::2], strict=False):
            if end - start < px(0.7):
                continue
            panes = max(1, round((end - start) / px(1.5)))
            pane_width = (end - start) / panes
            for pane in range(panes):
                rect = pygame.Rect(
                    round(start + pane * pane_width + 3),
                    y(window_top),
                    round(pane_width - 6),
                    px(window_top - window_bottom),
                )
                pygame.draw.rect(surface, lit, rect, border_radius=3)
                self._paint_riders(surface, rect, index * 31 + pane + start, crowd)
                pygame.draw.rect(surface, self.window, rect, 2, border_radius=3)
                pygame.draw.line(
                    surface,
                    (255, 255, 255, 90),
                    (rect.left + 4, rect.top + 3),
                    (rect.left + rect.width // 3, rect.top + 3),
                )

        # --- doorways (the leaves are drawn separately) ------------------------
        door_top = self.floor + shape["door_height"]
        for centre in door_centres:
            doorway = pygame.Rect(
                centre - door_half, y(door_top), door_half * 2, px(shape["door_height"])
            )
            pygame.draw.rect(surface, lit, doorway)
            pygame.draw.rect(
                surface,
                darken(self.interior, 0.18),
                (doorway.left, doorway.top, doorway.width, px(0.3)),
            )
            pygame.draw.rect(
                surface,
                darken(self.interior, 0.5),
                (doorway.left, doorway.bottom - px(0.1), doorway.width, px(0.1)),
            )
            pygame.draw.rect(
                surface,
                (150, 154, 150),
                (doorway.centerx - 1, doorway.top + px(0.3), 3, doorway.height - px(0.4)),
            )
            pygame.draw.rect(surface, darken(self.body, 0.35), doorway.inflate(4, 2), 2)

        # --- the driver's cab -------------------------------------------------
        if leading:
            self._paint_cab(surface, right, 1)
        if trailing:
            self._paint_cab(surface, left, -1)
        if not leading and not low:
            pygame.draw.rect(
                surface,
                (30, 30, 32),
                (width - gap, y(self.height - 0.4), gap, px(self.height - 0.4 - body_bottom)),
            )
        if not trailing and not low:
            pygame.draw.rect(
                surface,
                (30, 30, 32),
                (0, y(self.height - 0.4), gap, px(self.height - 0.4 - body_bottom)),
            )
        if low and not trailing:
            # The joint of an articulated unit.
            pygame.draw.rect(
                surface,
                darken(self.body, 0.45),
                (0, y(self.height - 0.2), 3, px(self.height - 0.2 - body_bottom)),
            )
        return surface.convert_alpha()

    def _paint_cab(self, surface: pygame.Surface, end: int, direction: int) -> None:
        """The cab at one end of the train; ``direction`` is +1 at the front."""
        y, px = self._y, self._px
        shape = self.shape
        cab = px(self.spec.cab_length)
        window_bottom = self.floor + shape["window_bottom"]
        window_top = self.floor + shape["window_top"]
        nose = px(shape["nose"])
        inner = end - direction * cab
        # A coloured front mask.
        if self.front != self.body:
            mask = pygame.Rect(
                min(end, end - direction * (nose + px(0.5))),
                y(self.height - 0.2),
                nose + px(0.5),
                px(self.height - 0.2 - self.floor + 0.15),
            )
            pygame.draw.rect(
                surface,
                self.front,
                mask,
                border_top_right_radius=nose if direction > 0 else 0,
                border_top_left_radius=nose if direction < 0 else 0,
            )
        # The side window of the cab and its door.
        window = pygame.Rect(
            min(inner, end - direction * px(0.3)) + (2 if direction > 0 else 0),
            y(window_top),
            cab - px(0.45),
            px(window_top - window_bottom),
        )
        if direction < 0:
            window.left = end + px(0.3)
        else:
            window.right = end - px(0.3)
        pygame.draw.rect(
            surface,
            (176, 208, 224),
            window,
            border_top_right_radius=6 if direction > 0 else 0,
            border_top_left_radius=6 if direction < 0 else 0,
        )
        pygame.draw.rect(
            surface,
            self.window,
            window,
            2,
            border_top_right_radius=6 if direction > 0 else 0,
            border_top_left_radius=6 if direction < 0 else 0,
        )
        pygame.draw.line(
            surface,
            darken(self.body, 0.3),
            (inner, y(self.floor + shape["door_height"])),
            (inner, y(self.floor)),
            1,
        )
        # Lamps: white in front, red at the back (switched on while drawing).
        lamp_x = end - direction * px(0.12)
        pygame.draw.circle(surface, (60, 60, 62), (lamp_x, y(self.floor + 0.25)), 4)
        pygame.draw.circle(surface, (60, 60, 62), (lamp_x, y(self.floor + 0.55)), 3)

    def _paint_riders(
        self, surface: pygame.Surface, window: pygame.Rect, seed: float, crowd: int
    ) -> None:
        """Passengers seen through a window - more of them in a full train."""
        density = CROWDS[crowd]
        if density <= 0:
            return
        previous = surface.get_clip()
        surface.set_clip(window)
        size = self.ppm / 34.0
        step = max(6, round(12 * size))
        head = max(3, round(5 * size))
        count = max(1, window.width // step)
        for number in range(count):
            if hash01(int(seed), number, 7) > density:
                continue
            x = window.left + step // 2 + number * step + int(4 * hash01(int(seed), number, 8))
            standing = hash01(int(seed), number, 9) > 0.45
            head_y = window.top + round((9 if standing else 17) * size)
            shirt = [(70, 92, 130), (128, 70, 66), (72, 112, 86), (96, 86, 116), (60, 62, 70)][
                int(hash01(int(seed), number, 10) * 5) % 5
            ]
            pygame.draw.rect(
                surface,
                shirt,
                (x - head - 1, head_y + head, head * 2 + 2, window.height),
                border_radius=4,
            )
            skin = [(236, 200, 170), (198, 150, 116), (140, 98, 72), (244, 214, 190)][
                int(hash01(int(seed), number, 11) * 4) % 4
            ]
            pygame.draw.circle(surface, skin, (x, head_y), head)
            hair = [(40, 32, 28), (96, 64, 36), (180, 150, 90), (70, 70, 74)][
                int(hash01(int(seed), number, 12) * 4) % 4
            ]
            pygame.draw.circle(
                surface, hair, (x, head_y - 2), head, draw_top_left=True, draw_top_right=True
            )
        surface.set_clip(previous)

    def _paint_leaf(self) -> pygame.Surface:
        """One leaf of a double door."""
        shape = self.shape
        width = self._px(shape["door_width"] / 2)
        height = self._px(shape["door_height"])
        leaf = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(leaf, self.door, (0, 0, width, height))
        top = self._px(shape["door_height"] - shape["window_top"])
        glass = pygame.Rect(
            3, top, width - 6, self._px(shape["window_top"] - shape["window_bottom"])
        )
        if self.window_band is not None:
            pygame.draw.rect(leaf, self.window_band, (0, max(0, top - 3), width, glass.height + 6))
        pygame.draw.rect(leaf, mix(self.interior, (255, 240, 200), 0.3), glass, border_radius=2)
        pygame.draw.rect(leaf, self.window, glass, 2, border_radius=2)
        pygame.draw.rect(leaf, darken(self.door, 0.3), (0, 0, width, height), 1)
        return leaf.convert_alpha()

    # ----------------------------------------------------------------- drawing
    def draw(
        self,
        surface: pygame.Surface,
        front_x: float,
        rail_y: int,
        *,
        door_progress: float = 0.0,
        door_warning: bool = False,
        load: float = 0.0,
        headlights: bool = True,
        driver_in_cab: bool = True,
        time: float = 0.0,
        dark: float = 0.0,
        clip: pygame.Rect | None = None,
    ) -> None:
        """Draw the train with its nose at screen column ``front_x``.

        ``door_progress`` is 0.0 for closed doors and 1.0 for fully open ones;
        ``load`` says how full the train is (0.0 to 1.0).
        """
        spec = self.spec
        crowd = 0 if load < 0.08 else (1 if load < 0.45 else 2)
        top = rail_y - (self.picture_height - 4)
        view = clip or surface.get_rect()
        shape = self.shape
        door_half = self._px(shape["door_width"] / 2)
        door_top = top + self._y(self.floor + shape["door_height"])
        slide = round(door_half * 0.94 * max(0.0, min(1.0, door_progress)))
        blink = door_warning and int(time * 4) % 2 == 0
        for index in range(spec.cars):
            left = round(front_x - (index + 1) * spec.car_length * self.ppm)
            if left > view.right or left + self.car_width < view.left:
                continue
            surface.blit(self.car(index, crowd), (left, top))
            for metres in self.doors[index]:
                centre = left + self._px(metres)
                surface.blit(self._leaf, (centre - door_half - slide, door_top))
                surface.blit(self._leaf, (centre + slide, door_top))
                lamp = (centre, door_top - 5)
                if blink:
                    gfx.glow(surface, (255, 60, 40), lamp, 12)
                    pygame.draw.circle(surface, (255, 80, 60), lamp, 3)
                elif door_progress > 0.02:
                    pygame.draw.circle(surface, (120, 220, 130), lamp, 3)
                else:
                    pygame.draw.circle(surface, (70, 72, 76), lamp, 2)
        # The driver, seen through the side window of the cab.
        nose_x = round(front_x)
        cab_left = nose_x - self._px(spec.cab_length)
        if driver_in_cab and nose_x - 60 < view.right:
            head = (cab_left + self._px(spec.cab_length * 0.55), top + self._y(self.floor + 1.45))
            r = max(3, round(6 * self.ppm / 34.0))
            pygame.draw.rect(
                surface,
                (38, 58, 110),
                (head[0] - r - 1, head[1] + r - 1, r * 2 + 2, r * 3),
                border_radius=4,
            )
            pygame.draw.circle(surface, (236, 200, 170), head, r)
            pygame.draw.rect(
                surface,
                (30, 44, 86),
                (head[0] - r - 1, head[1] - r - 2, r * 2 + 3, r),
                border_radius=2,
            )
        # Lights.
        lamp_y = top + self._y(self.floor + 0.25)
        if headlights:
            lamp = (nose_x - self._px(0.12), lamp_y)
            pygame.draw.circle(surface, (255, 250, 220), lamp, 4)
            gfx.glow(surface, (255, 244, 200), lamp, 16 + 22 * dark)
            if dark > 0.3:
                surface.blit(self._beam(), (lamp[0], lamp[1] - 60))
        tail_x = round(front_x - spec.length * self.ppm) + self._px(0.12)
        if view.left - 20 < tail_x < view.right + 20:
            pygame.draw.circle(surface, (255, 40, 30), (tail_x, lamp_y), 4)
            gfx.glow(surface, (255, 40, 30), (tail_x, lamp_y), 12)

    def _beam(self) -> pygame.Surface:
        """The cone of light in front of the train; it gets weaker with the distance."""
        if self._beam_picture is None:
            length, height = self._px(11.0), 120
            beam = pygame.Surface((length, height), pygame.SRCALPHA)
            for x in range(0, length, 3):
                share = x / length
                spread = 5 + share * 55
                alpha = round(34 * (1.0 - share) ** 1.4)
                pygame.draw.rect(
                    beam, (255, 244, 200, alpha), (x, height / 2 - spread, 3, spread * 2 + 1)
                )
            self._beam_picture = beam.convert_alpha()
        return self._beam_picture

    def cab_door_x(self, front_x: float) -> int:
        """Screen column of the door of the driver's cab."""
        return round(front_x - self._px(self.spec.cab_length))
