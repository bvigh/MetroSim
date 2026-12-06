"""Small drawing helpers shared by everything in ``metrosim.ui``.

Colours are plain ``(red, green, blue)`` tuples; :func:`rgb` turns the
``"#RRGGBB"`` texts of the data files into such tuples.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import pygame

Colour = tuple[int, int, int]

WHITE: Colour = (255, 255, 255)
BLACK: Colour = (0, 0, 0)

#: Extra folders that are searched for fonts (set by the asset loader).
_font_file: Path | None = None


# ------------------------------------------------------------------ colours
def rgb(value: str | tuple | list | None, default: Colour = (128, 128, 128)) -> Colour:
    """``"#E41F18"`` -> ``(228, 31, 24)``.  Tuples are passed through."""
    if value is None:
        return default
    if isinstance(value, (tuple, list)):
        return (int(value[0]), int(value[1]), int(value[2]))
    text = value.strip().lstrip("#")
    try:
        if len(text) == 3:
            text = "".join(ch * 2 for ch in text)
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except (ValueError, IndexError):
        return default


def mix(first: Colour, second: Colour, amount: float) -> Colour:
    """Blend two colours: 0.0 gives ``first``, 1.0 gives ``second``."""
    amount = max(0.0, min(1.0, amount))
    return (
        round(first[0] + (second[0] - first[0]) * amount),
        round(first[1] + (second[1] - first[1]) * amount),
        round(first[2] + (second[2] - first[2]) * amount),
    )


def lighten(colour: Colour, amount: float) -> Colour:
    return mix(colour, WHITE, amount)


def darken(colour: Colour, amount: float) -> Colour:
    return mix(colour, BLACK, amount)


def brightness(colour: Colour) -> float:
    """Perceived brightness, 0.0 (black) to 1.0 (white)."""
    return (0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2]) / 255.0


def readable_on(colour: Colour) -> Colour:
    """Black or white, whichever is easier to read on ``colour``."""
    return (20, 20, 20) if brightness(colour) > 0.6 else WHITE


# -------------------------------------------------------------------- fonts
def set_font_file(path: Path | None) -> None:
    """Use a font file instead of the font that comes with pygame."""
    global _font_file
    _font_file = path
    font.cache_clear()


@lru_cache(maxsize=64)
def font(size: int) -> pygame.font.Font:
    """The game's font in the given size (pixels).

    The font that ships with pygame is used on purpose: the game then looks
    the same on every computer, and it has all the letters Hungarian and
    French need.
    """
    if not pygame.font.get_init():
        pygame.font.init()
    return pygame.font.Font(str(_font_file) if _font_file else None, size)


def text(
    surface: pygame.Surface,
    string: str,
    position: tuple[float, float],
    size: int = 18,
    colour: Colour = WHITE,
    anchor: str = "topleft",
    shadow: Colour | None = None,
    alpha: int | None = None,
) -> pygame.Rect:
    """Draw one line of text.  ``anchor`` is any pygame rect attribute name."""
    image = font(size).render(string, True, colour)
    if alpha is not None:
        image.set_alpha(alpha)
    rect = image.get_rect()
    setattr(rect, anchor, (round(position[0]), round(position[1])))
    if shadow is not None:
        shade = font(size).render(string, True, shadow)
        if alpha is not None:
            shade.set_alpha(alpha)
        surface.blit(shade, rect.move(1, 1))
    surface.blit(image, rect)
    return rect


def text_width(string: str, size: int) -> int:
    return font(size).size(string)[0]


def wrap(string: str, size: int, width: int) -> list[str]:
    """Break a text into lines that are at most ``width`` pixels wide."""
    lines: list[str] = []
    for paragraph in string.split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if current and font(size).size(candidate)[0] > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        lines.append(current)
    return lines


def fit_text(string: str, size: int, width: int) -> str:
    """Shorten a text with "..." until it fits into ``width`` pixels."""
    if font(size).size(string)[0] <= width:
        return string
    while len(string) > 1 and font(size).size(string + "...")[0] > width:
        string = string[:-1]
    return string.rstrip() + "..."


def paragraph(
    surface: pygame.Surface,
    string: str,
    rect: pygame.Rect,
    size: int = 18,
    colour: Colour = WHITE,
    line_gap: int = 3,
    align: str = "left",
    max_lines: int | None = None,
) -> int:
    """Draw wrapped text inside ``rect``.  Returns the height that was used."""
    lines = wrap(string, size, rect.width)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = fit_text(lines[-1] + " ...", size, rect.width)
    step = font(size).get_height() + line_gap
    y = rect.top
    for line in lines:
        if align == "center":
            text(surface, line, (rect.centerx, y), size, colour, "midtop")
        else:
            text(surface, line, (rect.left, y), size, colour)
        y += step
    return y - rect.top


# ------------------------------------------------------------------- shapes
def panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    colour: Colour,
    border: Colour | None = None,
    radius: int = 8,
    alpha: int = 255,
    width: int = 2,
) -> None:
    """A rounded box, optionally see-through and with a border."""
    if alpha >= 255:
        pygame.draw.rect(surface, colour, rect, border_radius=radius)
    else:
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(layer, (*colour, alpha), layer.get_rect(), border_radius=radius)
        surface.blit(layer, rect)
    if border is not None:
        pygame.draw.rect(surface, border, rect, width, border_radius=radius)


@lru_cache(maxsize=32)
def gradient(size: tuple[int, int], top: Colour, bottom: Colour) -> pygame.Surface:
    """A surface that fades from ``top`` to ``bottom``."""
    width, height = size
    column = pygame.Surface((1, max(1, height)))
    for y in range(height):
        column.set_at((0, y), mix(top, bottom, y / max(1, height - 1)))
    return pygame.transform.scale(column, (max(1, width), max(1, height)))


def triangle(
    surface: pygame.Surface, colour: Colour, centre: tuple[float, float], size: float, angle: float
) -> None:
    """A filled triangle pointing in direction ``angle`` (degrees, 0 = right)."""
    points = []
    for offset in (0.0, 140.0, 220.0):
        radians = math.radians(angle + offset)
        points.append((centre[0] + math.cos(radians) * size, centre[1] + math.sin(radians) * size))
    pygame.draw.polygon(surface, colour, points)


def star(
    surface: pygame.Surface,
    colour: Colour,
    centre: tuple[float, float],
    radius: float,
    filled: bool = True,
) -> None:
    """A five-pointed star."""
    points = []
    for index in range(10):
        r = radius if index % 2 == 0 else radius * 0.45
        radians = math.radians(-90 + index * 36)
        points.append((centre[0] + math.cos(radians) * r, centre[1] + math.sin(radians) * r))
    pygame.draw.polygon(surface, colour, points, 0 if filled else 2)


@lru_cache(maxsize=128)
def _glow_picture(colour: Colour, radius: int) -> pygame.Surface:
    """A round light that fades out smoothly towards its edge."""
    layer = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for r in range(radius, 0, -1):
        share = 1.0 - r / radius
        pygame.draw.circle(layer, (*colour, round(150 * share * share)), (radius, radius), r)
    return layer


def glow(
    surface: pygame.Surface, colour: Colour, centre: tuple[float, float], radius: float
) -> None:
    """A soft light, e.g. around a lamp or a signal."""
    size = max(2, int(radius))
    surface.blit(_glow_picture(colour, size), (round(centre[0]) - size, round(centre[1]) - size))


def progress_bar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fraction: float,
    colour: Colour,
    background: Colour = (40, 44, 50),
    border: Colour | None = (90, 96, 104),
) -> None:
    pygame.draw.rect(surface, background, rect, border_radius=3)
    fraction = max(0.0, min(1.0, fraction))
    if fraction > 0:
        inner = pygame.Rect(rect.left, rect.top, max(1, round(rect.width * fraction)), rect.height)
        pygame.draw.rect(surface, colour, inner, border_radius=3)
    if border is not None:
        pygame.draw.rect(surface, border, rect, 1, border_radius=3)
