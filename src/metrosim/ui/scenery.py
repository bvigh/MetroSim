"""Stations, tunnels and open-air stretches: everything that does not move.

The line is cut into *chunks* of a few metres.  A chunk is painted once (when
it first scrolls into view) and then kept as a picture, so drawing the scenery
costs only a handful of blits per frame.

Each chunk has two pictures:

``background``
    Everything behind the train: walls, ceiling, the track itself.
``foreground``
    Everything in front of the train: the platform the camera stands on.

How a station looks is decided by its *style*: the theme of the line, the
``[style]`` table of the line file and the ``style`` of the station, in that
order (the later ones win).  See ``docs/lines.md``.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field

import pygame

from ..core.line import Line, Station
from . import gfx
from .gfx import Colour, darken, lighten, mix, rgb

#: Width of one chunk in metres.
CHUNK = 12.0
#: How many painted chunks are kept in memory.
CACHE_SIZE = 24
#: The station walls continue this far beyond the platform ends, metres.
END_WALL = 1.2

#: Looks that are used when neither the line nor the station says otherwise.
DEFAULT_STYLE = {
    "kind": "box",
    "wall": "#D9D5CB",
    "wall_pattern": "panels",
    "band": "#2E77BB",
    "band_text": "#FFFFFF",
    "ceiling": "#3A3D42",
    "column": "#B8B4AA",
    "floor": "#A9A59B",
    "trim": "#6B6F75",
    "sign": "band",
    "tunnel": "#17181B",
    "bench": "#6A4B33",
    "header": "soil",
    "power": "third_rail",
}

#: Height of the ceiling above the rails for each kind of station, metres.
CEILING_HEIGHT = {"historic": 2.9, "box": 4.9, "vault": 6.3, "columns": 5.4, "surface": 5.1}


def hash01(*numbers: int) -> float:
    """A repeatable "random" number between 0 and 1 for a few integers."""
    value = 2166136261
    for number in numbers:
        value = ((value ^ (int(number) & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        value ^= value >> 13
    value = (value * 1274126177) & 0xFFFFFFFF
    return ((value ^ (value >> 16)) & 0xFFFF) / 65536.0


def station_style(line: Line, station: Station | None) -> dict:
    """The complete style of a station (or of the line, without a station)."""
    style = dict(DEFAULT_STYLE)
    style.update(line.style)
    if station is not None:
        style.update(station.style)
    return style


@dataclass
class Geometry:
    """Where things are on the screen, vertically.

    Heights are measured in metres above the top of the rails.
    """

    ppm: float
    #: Height of the world view in pixels.
    height: int
    #: Screen row of the platform surface (the camera stands on the platform).
    platform_y: int
    #: Height of the train floor - and of the platforms - above the rails.
    floor_height: float

    @property
    def rail_y(self) -> int:
        return self.platform_y + round(self.floor_height * self.ppm)

    def y(self, metres: float) -> int:
        """Screen row for a height above the rails."""
        return self.rail_y - round(metres * self.ppm)

    def px(self, metres: float) -> int:
        return round(metres * self.ppm)


@dataclass
class Span:
    """A stretch of the line that is painted in one way."""

    start: float
    end: float
    kind: str
    station: Station | None = None
    style: dict = field(default_factory=dict)


class Pen:
    """Draws onto one chunk in world coordinates (metres)."""

    def __init__(self, surface: pygame.Surface, geometry: Geometry, x0: float) -> None:
        self.surface = surface
        self.g = geometry
        self.x0 = x0

    def x(self, metres: float) -> int:
        return round((metres - self.x0) * self.g.ppm)

    def rect(self, colour: Colour, start: float, end: float, low: float, high: float) -> None:
        """A box from ``start`` to ``end`` metres and from ``low`` to ``high`` above the rails."""
        left, right = self.x(start), self.x(end)
        top, bottom = self.g.y(high), self.g.y(low)
        if right > left and bottom > top:
            pygame.draw.rect(self.surface, colour, (left, top, right - left, bottom - top))

    def rows(self, colour: Colour, start: float, end: float, top: int, bottom: int) -> None:
        """A box given in screen rows instead of heights."""
        left, right = self.x(start), self.x(end)
        if right > left and bottom > top:
            pygame.draw.rect(self.surface, colour, (left, top, right - left, bottom - top))

    def hline(
        self, colour: Colour, start: float, end: float, height: float, width: int = 1
    ) -> None:
        y = self.g.y(height)
        pygame.draw.line(self.surface, colour, (self.x(start), y), (self.x(end), y), width)

    def vline(self, colour: Colour, at: float, low: float, high: float, width: int = 1) -> None:
        x = self.x(at)
        pygame.draw.line(self.surface, colour, (x, self.g.y(low)), (x, self.g.y(high)), width)

    def steps(self, start: float, end: float, spacing: float, offset: float = 0.0):
        """World positions ``offset + k * spacing`` between ``start`` and ``end``."""
        first = int((start - offset) // spacing) - 1
        last = int((end - offset) // spacing) + 1
        for number in range(first, last + 1):
            position = offset + number * spacing
            if start - spacing <= position <= end + spacing:
                yield number, position


class Scenery:
    """Paints the surroundings of a line and remembers the pictures."""

    def __init__(self, line: Line, geometry: Geometry) -> None:
        self.line = line
        self.g = geometry
        self.spans = self._build_spans()
        self.band_top = geometry.platform_y - 2
        self._background: OrderedDict[int, pygame.Surface] = OrderedDict()
        self._foreground: OrderedDict[int, pygame.Surface] = OrderedDict()

    # ------------------------------------------------------------------ spans
    def _build_spans(self) -> list[Span]:
        line = self.line
        spans: list[Span] = []
        cursor = -400.0
        for station in line.stations:
            start = station.platform_start - END_WALL
            end = station.platform_end + END_WALL
            spans.extend(self._open_track(cursor, start))
            spans.append(Span(start, end, "station", station, station_style(line, station)))
            cursor = end
        spans.extend(self._open_track(cursor, line.length + 400.0))
        return spans

    def _open_track(self, start: float, end: float) -> list[Span]:
        """Tunnel and open-air spans between two stations."""
        line = self.line
        edges = {start, end}
        for zone in line.scenery:
            for edge in (zone.start, zone.end):
                if start < edge < end:
                    edges.add(edge)
        ordered = sorted(edges)
        style = station_style(line, None)
        spans = []
        for low, high in zip(ordered, ordered[1:], strict=False):
            if high - low > 0.01:
                spans.append(Span(low, high, line.scenery_at((low + high) / 2), None, style))
        return spans

    def span_at(self, x: float) -> Span:
        for span in self.spans:
            if span.start <= x < span.end:
                return span
        return self.spans[-1]

    def spans_between(self, start: float, end: float) -> list[Span]:
        return [span for span in self.spans if span.end > start and span.start < end]

    # ----------------------------------------------------------------- chunks
    def background(self, index: int) -> pygame.Surface:
        """The picture of everything behind the train for chunk ``index``."""
        return self._cached(self._background, index, self._paint_background)

    def foreground(self, index: int) -> pygame.Surface:
        """The picture of the platform in front of the train for chunk ``index``."""
        return self._cached(self._foreground, index, self._paint_foreground)

    def _cached(self, cache: OrderedDict, index: int, paint) -> pygame.Surface:
        if index in cache:
            cache.move_to_end(index)
            return cache[index]
        picture = paint(index)
        cache[index] = picture
        while len(cache) > CACHE_SIZE:
            cache.popitem(last=False)
        return picture

    def prepare(self, index: int) -> bool:
        """Paint chunk ``index`` ahead of time.  Returns ``True`` if there was work to do."""
        if index in self._background and index in self._foreground:
            return False
        self.background(index)
        self.foreground(index)
        return True

    @property
    def chunk_width(self) -> int:
        return round(CHUNK * self.g.ppm)

    def _paint_background(self, index: int) -> pygame.Surface:
        g = self.g
        x0 = index * CHUNK
        surface = pygame.Surface((self.chunk_width, g.height))
        pen = Pen(surface, g, x0)
        for span in self.spans_between(x0, x0 + CHUNK):
            left = max(0, pen.x(span.start))
            right = min(self.chunk_width, pen.x(span.end))
            if right <= left:
                continue
            surface.set_clip(pygame.Rect(left, 0, right - left, g.height))
            low, high = max(span.start, x0) - 1.0, min(span.end, x0 + CHUNK) + 1.0
            if span.kind == "station":
                paint_station_background(pen, span, low, high)
            elif span.kind in ("surface", "bridge"):
                paint_open_air(pen, span, low, high)
            else:
                paint_tunnel(pen, span, low, high)
        surface.set_clip(None)
        return surface.convert()

    def _paint_foreground(self, index: int) -> pygame.Surface:
        g = self.g
        x0 = index * CHUNK
        height = g.height - self.band_top
        surface = pygame.Surface((self.chunk_width, height), pygame.SRCALPHA)
        band = Geometry(g.ppm, height, g.platform_y - self.band_top, g.floor_height)
        pen = Pen(surface, band, x0)
        for span in self.spans_between(x0, x0 + CHUNK):
            left = max(0, pen.x(span.start))
            right = min(self.chunk_width, pen.x(span.end))
            if right <= left:
                continue
            surface.set_clip(pygame.Rect(left, 0, right - left, height))
            low, high = max(span.start, x0) - 1.0, min(span.end, x0 + CHUNK) + 1.0
            if span.kind == "station":
                paint_platform(pen, span, low, high)
            else:
                paint_trackside(pen, span, low, high)
        surface.set_clip(None)
        return surface.convert_alpha()


# ==========================================================================
# Painters.  Each one fills the part of a chunk between ``low`` and ``high``.
# ==========================================================================


def paint_track(pen: Pen, span: Span, low: float, high: float, bed: Colour, lit: float) -> None:
    """The track bed, the sleepers and the rails."""
    g = pen.g
    rail = mix((70, 72, 76), (190, 192, 196), lit)
    pen.rows(bed, low, high, g.rail_y - 12, g.height)
    pen.rows(darken(bed, 0.25), low, high, g.rail_y + 9, g.height)
    sleeper = darken(bed, 0.35)
    for _number, position in pen.steps(low, high, 0.65):
        x = pen.x(position)
        pygame.draw.polygon(
            pen.surface,
            sleeper,
            [
                (x + 3, g.rail_y - 9),
                (x + 9, g.rail_y - 9),
                (x + 6, g.rail_y + 4),
                (x, g.rail_y + 4),
            ],
        )
    power = span.style.get("power", "third_rail")
    if power == "third_rail":
        pen.rows((196, 160, 40), low, high, g.rail_y - 17, g.rail_y - 14)
        pen.rows((60, 52, 30), low, high, g.rail_y - 14, g.rail_y - 12)
        for _number, position in pen.steps(low, high, 4.0):
            pen.rows((50, 50, 52), position, position + 0.12, g.rail_y - 14, g.rail_y - 8)
    elif power == "guide_bar":
        # Rubber-tyred metro: wide running pads and a guide bar on each side.
        pen.rows(darken(rail, 0.3), low, high, g.rail_y - 16, g.rail_y - 12)
        for _number, position in pen.steps(low, high, 3.0):
            pen.rows((60, 60, 62), position, position + 0.1, g.rail_y - 12, g.rail_y - 7)
    pen.rows(darken(rail, 0.35), low, high, g.rail_y - 8, g.rail_y - 6)  # the far rail
    pen.rows(rail, low, high, g.rail_y - 1, g.rail_y + 2)  # the near rail
    pen.rows(darken(rail, 0.5), low, high, g.rail_y + 2, g.rail_y + 4)


def paint_soil(pen: Pen, low: float, high: float, bottom: int, seed: int = 0) -> None:
    """Earth above an underground station or tunnel, down to screen row ``bottom``."""
    if bottom <= 0:
        return
    top_colour, bottom_colour = (38, 30, 25), (58, 46, 37)
    for row in range(0, bottom, 6):
        colour = mix(top_colour, bottom_colour, row / max(1, bottom))
        pen.rows(colour, low, high, row, min(bottom, row + 6))
    for number, position in pen.steps(low, high, 1.7):
        if hash01(number, seed, 1) < 0.55:
            y = int(hash01(number, seed, 2) * max(1, bottom - 8))
            size = 2 + int(hash01(number, seed, 3) * 5)
            x = pen.x(position + hash01(number, seed, 4))
            pygame.draw.ellipse(pen.surface, (72, 60, 50), (x, y, size * 2, size))


def paint_street(pen: Pen, low: float, high: float, bottom: int, station: Station | None) -> None:
    """A street above a shallow tunnel: sky, houses, trees, the road."""
    g = pen.g
    if bottom <= 8:
        return
    road = bottom - 7
    sky = gfx.gradient((8, max(1, road)), (150, 196, 232), (222, 236, 244))
    left, right = pen.x(low), pen.x(high)
    pen.surface.blit(pygame.transform.scale(sky, (max(1, right - left), max(1, road))), (left, 0))
    # A row of town houses, 14 m wide each.
    for number, position in pen.steps(low - 14, high, 14.0):
        tone = hash01(number, 11)
        wall = mix((214, 200, 172), (186, 170, 150), tone)
        height = int(road * (0.62 + 0.25 * hash01(number, 12)))
        x, width = pen.x(position), g.px(14.0)
        top = road - height
        pygame.draw.rect(pen.surface, wall, (x, top, width - 2, height))
        pygame.draw.rect(pen.surface, darken(wall, 0.25), (x - 2, top - 4, width + 2, 5))
        pygame.draw.rect(pen.surface, darken(wall, 0.12), (x, top + height // 3, width - 2, 2))
        columns = 5
        for row in range(3):
            for column in range(columns):
                wx = x + 8 + column * (width - 16) // columns
                wy = top + 8 + row * max(10, (height - 24) // 3)
                if wy + 12 < road - 12:
                    lit = hash01(number, row, column) > 0.8
                    glass = (250, 226, 150) if lit else (86, 100, 116)
                    pygame.draw.rect(pen.surface, glass, (wx, wy, 7, 11))
        pygame.draw.rect(pen.surface, darken(wall, 0.35), (x + width // 2 - 5, road - 16, 10, 16))
    # Trees along the avenue.
    for number, position in pen.steps(low - 9, high + 9, 9.0, offset=4.0):
        x = pen.x(position)
        crown = 11 + int(hash01(number, 21) * 5)
        pygame.draw.rect(pen.surface, (84, 62, 44), (x - 1, road - 24, 3, 24))
        pygame.draw.circle(pen.surface, (70, 122, 62), (x, road - 28), crown)
        pygame.draw.circle(pen.surface, (92, 146, 78), (x - 3, road - 31), crown - 4)
    # The entrance of a station: yellow railings and a sign with its name.
    if station is not None:
        middle = station.center
        x = pen.x(middle)
        pygame.draw.rect(pen.surface, (40, 40, 40), (x - 1, road - 44, 3, 44))
        label = gfx.font(15).render(station.name, True, (25, 25, 25))
        plate = pygame.Rect(0, 0, label.get_width() + 12, label.get_height() + 6)
        plate.midbottom = (x, road - 42)
        pygame.draw.rect(pen.surface, (255, 216, 0), plate, border_radius=3)
        pygame.draw.rect(pen.surface, (25, 25, 25), plate, 1, border_radius=3)
        pen.surface.blit(label, label.get_rect(center=plate.center))
        for side in (-1, 1):
            rail_x = pen.x(middle + side * 7.0)
            pygame.draw.rect(pen.surface, (222, 186, 20), (rail_x - 22, road - 12, 44, 2))
            for post in range(-22, 23, 11):
                pygame.draw.rect(pen.surface, (222, 186, 20), (rail_x + post, road - 12, 2, 12))
    pen.rows((84, 84, 88), low, high, road, road + 3)  # the road surface
    pen.rows((122, 118, 110), low, high, road + 3, bottom)  # the slab above the tunnel


def paint_header(pen: Pen, span: Span, low: float, high: float, bottom: int, seed: int) -> None:
    if span.style.get("header") == "street":
        paint_street(pen, low, high, bottom, span.station)
    else:
        paint_soil(pen, low, high, bottom, seed)


def paint_tunnel(pen: Pen, span: Span, low: float, high: float) -> None:
    """A tunnel: dark walls, cables, a lamp now and then."""
    g = pen.g
    style = span.style
    wall = rgb(style.get("tunnel"), (23, 24, 27))
    ceiling = float(style.get("tunnel_height", style.get("ceiling_height", 4.9)))
    top = g.y(ceiling)
    paint_header(pen, span, low, high, top, 5)
    pen.rows(darken(wall, 0.45), low, high, top, top + 5)
    pen.rows(wall, low, high, top + 5, g.rail_y - 12)
    pen.rows(lighten(wall, 0.05), low, high, g.y(1.1), g.rail_y - 12)
    # Tunnel lining segments and cables.
    joint = lighten(wall, 0.06)
    for _number, position in pen.steps(low, high, 1.5):
        pen.vline(joint, position, 0.4, ceiling - 0.2)
    for height, tone in ((ceiling - 0.9, 0.2), (ceiling - 1.1, 0.12), (ceiling - 1.3, 0.16)):
        if height > 1.2:
            pen.hline(lighten(wall, tone), low, high, height, 2)
    for _number, position in pen.steps(low, high, 3.0):
        if ceiling - 1.4 > 1.2:
            pen.vline(lighten(wall, 0.25), position, ceiling - 1.4, ceiling - 0.8, 2)
    # Lamps.
    for _number, position in pen.steps(low - 3, high + 3, 24.0, offset=7.0):
        centre = (pen.x(position), g.y(ceiling - 0.55))
        gfx.glow(pen.surface, (255, 214, 150), centre, g.px(1.4))
        pygame.draw.circle(pen.surface, (255, 236, 200), centre, 3)
    # A little plate every hundred metres.
    for number, position in pen.steps(low, high, 100.0):
        x, y = pen.x(position), g.y(1.6)
        pygame.draw.rect(pen.surface, (214, 214, 206), (x - 13, y - 8, 26, 15))
        gfx.text(pen.surface, f"{number % 100:02d}", (x, y), 13, (20, 20, 20), "center")
    if style.get("power") == "overhead":
        pen.hline((120, 96, 70), low, high, ceiling - 0.22, 1)
    paint_track(pen, span, low, high, mix(wall, (70, 62, 54), 0.35), 0.15)


def paint_open_air(pen: Pen, span: Span, low: float, high: float) -> None:
    """A stretch in daylight: sky, houses and trees behind a fence."""
    g = pen.g
    horizon = g.y(1.4)
    left, right = pen.x(low), pen.x(high)
    sky = gfx.gradient((8, max(1, horizon)), (118, 176, 226), (214, 232, 244))
    pen.surface.blit(pygame.transform.scale(sky, (max(1, right - left), horizon)), (left, 0))
    for number, position in pen.steps(low - 30, high + 30, 37.0):
        if hash01(number, 31) < 0.7:
            x = pen.x(position + 20 * hash01(number, 32))
            y = 14 + int(hash01(number, 33) * horizon * 0.35)
            for dx, dy, r in ((0, 0, 15), (16, 3, 12), (-15, 4, 11), (6, -7, 11)):
                pygame.draw.circle(pen.surface, (246, 248, 250), (x + dx, y + dy), r)
    # Distant blocks of flats, then trees.
    for number, position in pen.steps(low - 20, high + 20, 17.0):
        tone = hash01(number, 41)
        height = int(horizon * (0.25 + 0.3 * hash01(number, 42)))
        x, width = pen.x(position), g.px(11.0 + 5 * hash01(number, 43))
        colour = mix((174, 182, 192), (150, 160, 172), tone)
        pygame.draw.rect(pen.surface, colour, (x, horizon - height, width, height))
        for row in range(4, height - 6, 9):
            pygame.draw.rect(
                pen.surface, darken(colour, 0.12), (x + 3, horizon - height + row, width - 6, 3)
            )
    for number, position in pen.steps(low - 6, high + 6, 5.5):
        if hash01(number, 51) < 0.75:
            x = pen.x(position + 2 * hash01(number, 52))
            r = 14 + int(hash01(number, 53) * 10)
            pygame.draw.circle(pen.surface, (72, 128, 70), (x, horizon - r + 6), r)
            pygame.draw.circle(pen.surface, (96, 150, 86), (x - 4, horizon - r + 1), r - 5)
    # Embankment, fence and ballast.
    pen.rows((96, 140, 84), low, high, horizon, g.rail_y - 12)
    fence = (112, 118, 124)
    pen.hline(fence, low, high, 1.25, 2)
    pen.hline(fence, low, high, 0.75, 1)
    for _number, position in pen.steps(low, high, 2.5):
        pen.vline(fence, position, 0.25, 1.35, 2)
    paint_track(pen, span, low, high, (136, 126, 112), 0.8)


def paint_trackside(pen: Pen, span: Span, low: float, high: float) -> None:
    """The strip in front of the train where there is no platform."""
    g = pen.g
    top = g.rail_y + 22
    if span.kind in ("surface", "bridge"):
        pen.rows((116, 108, 96), low, high, top, top + 5)
        pen.rows((92, 132, 80), low, high, top + 5, g.height)
        for number, position in pen.steps(low, high, 3.3):
            if hash01(number, 61) < 0.6:
                x = pen.x(position)
                pygame.draw.circle(
                    pen.surface, (70, 116, 66), (x, top + 18 + int(20 * hash01(number, 62))), 9
                )
        return
    wall = rgb(span.style.get("tunnel"), (23, 24, 27))
    pen.rows(lighten(wall, 0.1), low, high, top, top + 3)
    pen.rows(darken(wall, 0.2), low, high, top + 3, g.height)
    pen.rows(darken(wall, 0.5), low, high, top + 34, g.height)
    for _number, position in pen.steps(low, high, 6.0):
        pen.rows(lighten(wall, 0.08), position, position + 0.2, top + 3, top + 34)


# ------------------------------------------------------------------ stations
def paint_wall_pattern(
    pen: Pen, pattern: str, wall: Colour, low: float, high: float, bottom: float, top: float
) -> None:
    """The joints of tiles, panels, stone slabs or planks on a wall."""
    if top - bottom < 0.3:
        return
    line_colour = darken(wall, 0.1)
    if pattern == "tiles":
        row_height = 0.3
        rows = int((top - bottom) / row_height) + 1
        for row in range(rows):
            height = bottom + row * row_height
            if height < top:
                pen.hline(line_colour, low, high, height)
            shift = 0.3 if row % 2 else 0.0
            for _number, position in pen.steps(low, high, 0.6, offset=shift):
                pen.vline(line_colour, position, height, min(top, height + row_height))
    elif pattern == "bevel_tiles":
        for row in range(int((top - bottom) / 0.24) + 1):
            height = bottom + row * 0.24
            if height < top:
                pen.hline(line_colour, low, high, height)
                pen.hline(lighten(wall, 0.5), low, high, height - 0.03)
            shift = 0.24 if row % 2 else 0.0
            for _number, position in pen.steps(low, high, 0.48, offset=shift):
                pen.vline(line_colour, position, height, min(top, height + 0.24))
    elif pattern == "panels":
        for _number, position in pen.steps(low, high, 1.25):
            pen.vline(line_colour, position, bottom, top)
            pen.vline(lighten(wall, 0.4), position + 0.04, bottom, top)
        pen.hline(line_colour, low, high, (bottom + top) / 2)
    elif pattern == "stone":
        row_height = 0.8
        for row in range(int((top - bottom) / row_height) + 1):
            height = bottom + row * row_height
            shift = 0.9 if row % 2 else 0.0
            for number, position in pen.steps(low, high, 1.8, offset=shift):
                tone = (hash01(number, row, 71) - 0.5) * 0.12
                colour = lighten(wall, tone) if tone > 0 else darken(wall, -tone)
                pen.rect(colour, position, position + 1.8, height, min(top, height + row_height))
                pen.vline(line_colour, position, height, min(top, height + row_height))
            if height < top:
                pen.hline(line_colour, low, high, height)
    elif pattern == "wood":
        for number, position in pen.steps(low, high, 0.28):
            tone = (hash01(number, 81) - 0.5) * 0.2
            colour = lighten(wall, tone) if tone > 0 else darken(wall, -tone)
            pen.rect(colour, position, position + 0.28, bottom, top)
            pen.vline(darken(wall, 0.25), position, bottom, top)
    elif pattern == "glass":
        for _number, position in pen.steps(low, high, 1.6):
            pen.vline((96, 104, 112), position, bottom, top, 3)
        pen.hline((96, 104, 112), low, high, top, 3)
        pen.hline((96, 104, 112), low, high, bottom + 1.0, 2)


def paint_posters(pen: Pen, station: Station, low: float, high: float, bottom: float) -> None:
    """Advertising posters along the wall (with nothing readable on them)."""
    palette = [(196, 62, 54), (52, 110, 168), (236, 186, 60), (70, 146, 104), (136, 86, 150)]
    for number, position in pen.steps(low - 3, high + 3, 9.0, offset=station.platform_start + 5.5):
        if not station.platform_start + 2 < position < station.platform_end - 4:
            continue
        seed = station.index * 97 + number
        colour = palette[int(hash01(seed, 91) * len(palette)) % len(palette)]
        width, height = 2.2, 1.35
        pen.rect(
            (236, 232, 222),
            position - 0.06,
            position + width + 0.06,
            bottom - 0.06,
            bottom + height + 0.06,
        )
        pen.rect(colour, position, position + width, bottom, bottom + height)
        pen.rect(
            lighten(colour, 0.45),
            position + 0.2,
            position + width - 0.2,
            bottom + 0.85,
            bottom + 1.1,
        )
        pen.rect(
            darken(colour, 0.3),
            position + 0.2,
            position + width * hash01(seed, 92),
            bottom + 0.2,
            bottom + 0.6,
        )


def paint_name_signs(pen: Pen, span: Span, low: float, high: float, wall_bottom: float) -> None:
    """The name of the station on the wall, in the way of the line."""
    station = span.station
    style = span.style
    kind = style.get("sign", "band")
    if station is None or kind == "band":
        return
    g = pen.g
    for _number, position in pen.steps(low - 6, high + 6, 9.0, offset=station.platform_start + 2.5):
        if not station.platform_start + 0.5 < position < station.platform_end - 3.5:
            continue
        x, y = pen.x(position + 1.5), g.y(wall_bottom + 1.75)
        if kind == "tablet":
            trim = rgb(style.get("trim"), (91, 35, 28))
            label = gfx.font(max(12, g.px(0.36))).render(station.name.upper(), True, trim)
            plate = pygame.Rect(0, 0, label.get_width() + 22, label.get_height() + 14)
            plate.center = (x, y)
            pygame.draw.rect(pen.surface, trim, plate.inflate(8, 8))
            pygame.draw.rect(pen.surface, (238, 226, 196), plate.inflate(2, 2))
            pygame.draw.rect(pen.surface, trim, plate, 2)
            pygame.draw.rect(pen.surface, (250, 248, 240), plate.inflate(-6, -6))
            pen.surface.blit(label, label.get_rect(center=plate.center))
        elif kind == "paris":
            label = gfx.font(max(12, g.px(0.4))).render(station.name.upper(), True, (255, 255, 255))
            plate = pygame.Rect(0, 0, label.get_width() + 26, label.get_height() + 16)
            plate.center = (x, y)
            pygame.draw.rect(pen.surface, (245, 245, 240), plate.inflate(8, 8))
            pygame.draw.rect(pen.surface, (24, 56, 132), plate)
            pygame.draw.rect(pen.surface, (245, 245, 240), plate.inflate(-6, -6), 1)
            pen.surface.blit(label, label.get_rect(center=plate.center))
        else:  # a plain plate
            label = gfx.font(max(11, g.px(0.3))).render(station.name, True, (245, 245, 245))
            plate = pygame.Rect(0, 0, label.get_width() + 14, label.get_height() + 8)
            plate.center = (x, y)
            pygame.draw.rect(pen.surface, (34, 36, 40), plate, border_radius=2)
            pen.surface.blit(label, label.get_rect(center=plate.center))


def paint_band(pen: Pen, span: Span, low: float, high: float, bottom: float, top: float) -> None:
    """The coloured band along the wall that carries the station name."""
    station = span.station
    style = span.style
    if station is None or not style.get("band") or style.get("sign", "band") != "band":
        return
    g = pen.g
    band = rgb(style.get("band"))
    pen.rect(band, low, high, bottom, top)
    pen.hline(darken(band, 0.25), low, high, bottom, 1)
    size = max(12, min(g.px(top - bottom) - 2, 22))
    label = gfx.font(size).render(station.name, True, rgb(style.get("band_text"), (255, 255, 255)))
    middle = g.y((bottom + top) / 2)
    for _number, position in pen.steps(
        low - 9, high + 9, 13.0, offset=station.platform_start + 6.5
    ):
        if station.platform_start + 2 < position < station.platform_end - 2:
            pen.surface.blit(label, label.get_rect(center=(pen.x(position), middle)))


def paint_light_strip(pen: Pen, low: float, high: float, height: float) -> None:
    g = pen.g
    y = g.y(height)
    pen.rows((255, 250, 226), low, high, y, y + 3)
    glow = pygame.Surface((max(1, pen.x(high) - pen.x(low)), 14), pygame.SRCALPHA)
    glow.fill((255, 246, 210, 26))
    pen.surface.blit(glow, (pen.x(low), y + 3))


def paint_stop_board(pen: Pen, station: Station, floor: float, ceiling: float) -> None:
    """A board on the far wall: the front of the train should stop right in front of it."""
    g = pen.g
    top = g.y(min(ceiling - 0.45, floor + 2.75))
    x = pen.x(station.position)
    half = max(7, g.px(0.28))
    board = pygame.Rect(x - half, top, half * 2, half * 2)
    pygame.draw.rect(pen.surface, (22, 22, 24), board.inflate(4, 4), border_radius=2)
    pygame.draw.rect(pen.surface, (250, 250, 244), board, border_radius=2)
    pygame.draw.polygon(
        pen.surface,
        (22, 22, 24),
        [(x - half + 3, top + 4), (x + half - 3, top + 4), (x, top + half * 2 - 4)],
    )


def paint_station_background(pen: Pen, span: Span, low: float, high: float) -> None:
    """A station seen from its platform: the wall behind the track."""
    g = pen.g
    station = span.station
    style = span.style
    kind = style.get("kind", "box")
    floor = g.floor_height
    ceiling = float(style.get("ceiling_height", CEILING_HEIGHT.get(kind, 4.9)))
    wall = rgb(style.get("wall"))
    ceiling_colour = rgb(style.get("ceiling"))
    trim = rgb(style.get("trim"))
    pattern = style.get("wall_pattern", "panels")
    roof_top = floor + 2.75  # just above a standing train's roof
    seed = station.index if station is not None else 0

    if kind == "surface":
        paint_open_air(pen, span, low, high)
        column = rgb(style.get("column"))
        # A glass wall behind the track and a canopy on slim columns.
        if pattern == "glass":
            glass = pygame.Surface((max(1, pen.x(high) - pen.x(low)), g.px(2.2)), pygame.SRCALPHA)
            glass.fill((210, 232, 240, 70))
            pen.surface.blit(glass, (pen.x(low), g.y(floor + 2.4)))
            paint_wall_pattern(pen, "glass", wall, low, high, floor + 0.2, floor + 2.4)
        else:
            pen.rect(wall, low, high, floor, floor + 2.3)
            paint_wall_pattern(pen, pattern, wall, low, high, floor, floor + 2.3)
            pen.rect(trim, low, high, floor + 1.0, floor + 1.15)
        for _number, position in pen.steps(
            low - 1, high + 1, 8.0, offset=station.platform_start + 4.0
        ):
            pen.rect(column, position - 0.16, position + 0.16, floor, ceiling)
            pen.rect(darken(column, 0.2), position + 0.08, position + 0.16, floor, ceiling)
        pen.rect((226, 230, 232), low, high, ceiling, ceiling + 0.28)
        pen.rect((150, 158, 164), low, high, ceiling + 0.28, ceiling + 0.36)
        paint_band(pen, span, low, high, ceiling - 0.5, ceiling)
        if style.get("sign", "band") != "band":
            paint_name_signs(pen, span, low, high, floor)
        paint_stop_board(pen, station, floor, ceiling)
        return

    paint_header(pen, span, low, high, g.y(ceiling), seed)

    if kind == "vault":
        spring = min(roof_top + 0.55, ceiling - 1.2)
        # The curved ceiling, lighter where the lamps are.
        steps = 12
        for step in range(steps):
            bottom = spring + (ceiling - spring) * step / steps
            top = spring + (ceiling - spring) * (step + 1) / steps
            shade = abs(step - steps * 0.45) / steps
            pen.rect(darken(ceiling_colour, 0.05 + shade * 0.35), low, high, bottom, top + 0.02)
        rib = darken(ceiling_colour, 0.22)
        for _number, position in pen.steps(low, high, 1.0):
            pen.vline(rib, position, spring, ceiling)
        paint_light_strip(pen, low, high, spring + (ceiling - spring) * 0.5)
        pen.rect(wall, low, high, floor - 0.2, spring)
        paint_wall_pattern(pen, pattern, wall, low, high, floor, spring - 0.5)
        paint_band(pen, span, low, high, spring - 0.5, spring)
    elif kind == "historic":
        # A flat ceiling on riveted beams, white tiles with dark borders.
        pen.rect(ceiling_colour, low, high, ceiling - 0.2, ceiling)
        column = rgb(style.get("column"))
        for _number, position in pen.steps(low, high, 1.0):
            pen.rect(column, position - 0.08, position + 0.08, ceiling - 0.2, ceiling - 0.02)
        pen.rect(wall, low, high, floor - 0.1, ceiling - 0.2)
        paint_wall_pattern(pen, pattern, wall, low, high, floor, ceiling - 0.2)
        pen.rect(trim, low, high, floor + 0.95, floor + 1.07)
        pen.rect(trim, low, high, ceiling - 0.36, ceiling - 0.26)
        pen.rect(darken(wall, 0.1), low, high, floor - 0.1, floor + 0.12)
        # The other platform and the row of columns between the two tracks.
        pen.rect(mix(rgb(style.get("floor")), (60, 60, 60), 0.2), low, high, floor - 0.12, floor)
        accent = rgb(style.get("column_trim"), lighten(column, 0.25))
        for _number, position in pen.steps(
            low - 1, high + 1, 4.0, offset=station.platform_start + 2.0
        ):
            pen.rect(darken(column, 0.15), position - 0.09, position + 0.09, 0.0, ceiling - 0.2)
            pen.rect(accent, position - 0.16, position + 0.16, ceiling - 0.42, ceiling - 0.3)
            pen.rect(accent, position - 0.14, position + 0.14, 0.0, 0.14)
        # Oak benches along the far wall.
        wood = rgb(style.get("wood"), (168, 116, 58))
        for _number, position in pen.steps(
            low - 4, high + 4, 12.0, offset=station.platform_start + 7.0
        ):
            if station.platform_start + 2 < position < station.platform_end - 4:
                pen.rect(wood, position, position + 2.2, floor + 0.38, floor + 0.48)
                pen.rect(darken(wood, 0.2), position, position + 2.2, floor + 0.5, floor + 0.9)
                for leg in (0.1, 2.0):
                    pen.rect(
                        darken(wood, 0.4), position + leg, position + leg + 0.1, floor, floor + 0.38
                    )
    else:  # "box" and "columns": a flat (or gently curved) ceiling
        slab = darken(ceiling_colour, 0.3) if kind == "box" else ceiling_colour
        pen.rect(slab, low, high, ceiling - 0.3, ceiling)
        if kind == "columns":
            for step in range(6):
                bottom = roof_top + 0.5 + (ceiling - 0.3 - roof_top - 0.5) * step / 6
                top = roof_top + 0.5 + (ceiling - 0.3 - roof_top - 0.5) * (step + 1) / 6
                pen.rect(
                    darken(ceiling_colour, 0.04 + 0.05 * abs(step - 3)),
                    low,
                    high,
                    bottom,
                    top + 0.02,
                )
            paint_light_strip(
                pen, low, high, roof_top + 0.5 + (ceiling - 0.3 - roof_top - 0.5) * 0.55
            )
            wall_top = roof_top + 0.5
        else:
            pen.rect(ceiling_colour, low, high, ceiling - 0.55, ceiling - 0.3)
            for _number, position in pen.steps(low, high, 0.5):
                pen.vline(darken(ceiling_colour, 0.3), position, ceiling - 0.55, ceiling - 0.3)
            for _number, position in pen.steps(
                low - 2, high + 2, 4.0, offset=station.platform_start + 1.0
            ):
                pen.rect((255, 250, 226), position, position + 1.6, ceiling - 0.6, ceiling - 0.52)
            wall_top = ceiling - 0.55
        pen.rect(wall, low, high, floor - 0.2, wall_top)
        band_top = min(wall_top, roof_top + 0.55)
        has_band = bool(style.get("band")) and style.get("sign", "band") == "band"
        has_band = has_band and band_top - 0.5 > floor + 2.2
        paint_wall_pattern(
            pen, pattern, wall, low, high, floor, band_top - 0.5 if has_band else wall_top
        )
        if has_band:
            paint_band(pen, span, low, high, band_top - 0.5, band_top)
        if style.get("trim") and kind == "box" and ceiling < 3.6:
            pen.rect(trim, low, high, floor + 0.95, floor + 1.03)

    if style.get("mural"):
        paint_mural(pen, station, style.get("mural"), low, high, floor + 0.55)
    else:
        paint_posters(pen, station, low, high, floor + 0.7)
    paint_name_signs(pen, span, low, high, floor)
    paint_stop_board(pen, station, floor, ceiling)

    # Head walls where the station meets the tunnel.
    frame = darken(wall, 0.45)
    pen.rect(frame, span.start, span.start + END_WALL * 0.8, floor - 0.2, ceiling)
    pen.rect(frame, span.end - END_WALL * 0.8, span.end, floor - 0.2, ceiling)
    paint_track(pen, span, low, high, (86, 80, 74), 0.7)
    if style.get("power") == "overhead":
        pen.hline((150, 120, 84), low, high, ceiling - 0.3, 1)


def paint_mural(
    pen: Pen, station: Station, kind: str, low: float, high: float, bottom: float
) -> None:
    """A long picture on the wall behind the track."""
    seed = station.index * 131
    start, end = station.platform_start + 3.0, station.platform_end - 3.0
    if kind == "geometric":
        palette = [(214, 70, 52), (240, 190, 60), (56, 120, 176), (236, 232, 222), (70, 150, 110)]
        for number, position in pen.steps(low, high, 1.1, offset=start):
            if start <= position < end:
                colour = palette[int(hash01(number, seed, 1) * len(palette)) % len(palette)]
                pen.rect(colour, position, position + 1.1, bottom, bottom + 1.5)
                other = palette[int(hash01(number, seed, 2) * len(palette)) % len(palette)]
                x, y = pen.x(position), pen.g.y(bottom + 1.5)
                size = pen.g.px(1.1)
                corners = [(x, y), (x + size, y), (x, y + pen.g.px(1.5))]
                if hash01(number, seed, 3) > 0.5:
                    corners = [(x + size, y), (x + size, y + pen.g.px(1.5)), (x, y + pen.g.px(1.5))]
                pygame.draw.polygon(pen.surface, other, corners)
    else:  # "photo": blue and yellow panels, like a long photo montage
        for number, position in pen.steps(low, high, 2.6, offset=start):
            if start <= position < end - 2.0:
                tone = hash01(number, seed, 4)
                colour = mix((36, 78, 140), (232, 196, 70), 1.0 if tone > 0.62 else 0.0)
                pen.rect(colour, position + 0.05, position + 2.55, bottom, bottom + 1.5)
                pen.rect(
                    lighten(colour, 0.3),
                    position + 0.3,
                    position + 2.55 * (0.3 + 0.5 * tone),
                    bottom + 0.5,
                    bottom + 0.75,
                )
                pen.rect(
                    darken(colour, 0.35),
                    position + 0.4,
                    position + 1.6,
                    bottom + 0.95,
                    bottom + 1.25,
                )


def paint_platform(pen: Pen, span: Span, low: float, high: float) -> None:
    """The platform in front of the train - the camera stands on it."""
    g = pen.g
    station = span.station
    style = span.style
    floor = rgb(style.get("floor"))
    top = g.platform_y
    start, end = station.platform_start, station.platform_end
    # Beyond the ends of the platform there is only the track.
    beyond = "surface" if style.get("kind") == "surface" else "tunnel"
    if low < start:
        paint_trackside(pen, Span(low, start, beyond, None, style), low, start)
    if high > end:
        paint_trackside(pen, Span(end, high, beyond, None, style), end, high)
    left, right = max(low, start), min(high, end)
    if right <= left:
        return
    surface_kind = style.get("kind") == "surface"
    shade = 0.0 if surface_kind else 0.08
    pen.rows(darken(floor, shade), left, right, top, g.height)
    pen.rows(lighten(floor, 0.12), left, right, top + 16, top + 60)
    pen.rows(darken(floor, 0.2 + shade), left, right, top + 96, g.height)
    stripe = style.get("floor_stripe")
    joint = darken(floor, 0.18)
    for number, position in pen.steps(left, right, 1.5, offset=start):
        x = pen.x(position)
        # Joints fan out towards the camera, which gives the floor some depth.
        lean = (position - (start + end) / 2) * 0.0 + 6
        pygame.draw.line(pen.surface, joint, (x, top + 14), (x - lean, g.height), 1)
        if stripe and number % 3 == 0:
            pygame.draw.polygon(
                pen.surface,
                rgb(stripe),
                [
                    (x, top + 16),
                    (x + g.px(0.35), top + 16),
                    (x + g.px(0.35) - lean, g.height),
                    (x - lean, g.height),
                ],
            )
    pen.rows(joint, left, right, top + 60, top + 61)
    # The edge: a dark lip, then the safety line passengers must stay behind.
    pen.rows((246, 246, 240), left, right, top, top + 4)
    pen.rows((60, 60, 60), left, right, top - 2, top)
    pen.rows((238, 196, 40), left, right, top + 9, top + 14)
    # The stop marker: stop with the nose of the train in the green field.
    marker = station.position
    for half_width, colour in ((3.0, (226, 120, 40)), (1.5, (236, 200, 50)), (0.5, (60, 170, 90))):
        pen.rows(
            colour, max(left, marker - half_width), min(right, marker + half_width), top, top + 8
        )
    x = pen.x(marker)
    pygame.draw.line(pen.surface, (255, 255, 255), (x, top - 2), (x, top + 12), 2)
    # The ends of the platform.
    for edge in (start, end):
        if low <= edge <= high:
            pen.rows((30, 30, 32), edge - 0.08, edge + 0.08, top - 2, g.height)
            for stripe_number in range(4):
                colour = (236, 196, 40) if stripe_number % 2 == 0 else (30, 30, 32)
                y = top + 18 + stripe_number * 9
                pen.rows(colour, edge - 0.12, edge + 0.12, y, y + 9)
