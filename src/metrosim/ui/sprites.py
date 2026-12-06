"""Little pictures of everybody and everything that stands on a platform.

All of them are drawn with simple shapes, so the game needs no image files.
To give an actor a picture of your own, save a PNG called ``<kind>.png`` in
an ``assets/sprites`` folder (see ``docs/assets.md``); actors the game has no
picture for are shown as a sign with their name, so nothing is ever invisible.
"""

from __future__ import annotations

import math

import pygame

from . import gfx
from .gfx import Colour, darken, lighten
from .scenery import hash01

SKIN = [(244, 214, 190), (236, 200, 170), (214, 170, 132), (176, 128, 96), (128, 90, 66)]
HAIR = [(38, 30, 26), (84, 56, 34), (150, 104, 54), (196, 164, 96), (110, 110, 114), (190, 60, 40)]
SHIRTS = [
    (70, 100, 150),
    (150, 70, 66),
    (78, 128, 92),
    (110, 90, 140),
    (60, 64, 74),
    (196, 150, 60),
    (160, 164, 170),
    (40, 120, 130),
    (190, 104, 120),
]
TROUSERS = [(44, 52, 70), (60, 60, 64), (84, 70, 54), (36, 40, 46), (70, 86, 110)]

#: The clothes of the people extensions can spawn.
OUTFITS: dict[str, dict] = {
    "driver": {
        "shirt": (38, 78, 160),
        "trousers": (26, 34, 60),
        "hat": "cap",
        "hat_colour": (26, 40, 96),
    },
    "police": {
        "shirt": (26, 36, 76),
        "trousers": (20, 26, 52),
        "hat": "cap",
        "hat_colour": (20, 26, 52),
        "badge": True,
    },
    "firefighter": {
        "shirt": (58, 52, 46),
        "trousers": (58, 52, 46),
        "hat": "helmet",
        "hat_colour": (214, 58, 40),
        "stripes": (238, 214, 60),
    },
    "worker": {
        "shirt": (244, 128, 30),
        "trousers": (40, 52, 80),
        "hat": "helmet",
        "hat_colour": (246, 208, 50),
        "stripes": (232, 236, 238),
    },
    "thief": {
        "shirt": (236, 236, 236),
        "trousers": (30, 30, 34),
        "hat": "beanie",
        "hat_colour": (26, 26, 28),
        "mask": True,
        "hoops": (26, 26, 28),
        "sack": True,
    },
    "person": {},
}

#: Height of a grown-up in metres.
PERSON_HEIGHT = 1.74


def outfit_for(look: int) -> dict:
    """The clothes of an ordinary passenger - the same every time for one ``look``."""
    return {
        "skin": SKIN[int(hash01(look, 1) * len(SKIN)) % len(SKIN)],
        "hair": HAIR[int(hash01(look, 2) * len(HAIR)) % len(HAIR)],
        "shirt": SHIRTS[int(hash01(look, 3) * len(SHIRTS)) % len(SHIRTS)],
        "trousers": TROUSERS[int(hash01(look, 4) * len(TROUSERS)) % len(TROUSERS)],
        "hat": "beanie" if hash01(look, 5) > 0.88 else None,
        "hat_colour": SHIRTS[int(hash01(look, 6) * len(SHIRTS)) % len(SHIRTS)],
        "bag": hash01(look, 7) > 0.62,
        "long_hair": hash01(look, 8) > 0.55,
        "height": 0.9 + 0.2 * hash01(look, 9),
    }


def draw_person(
    surface: pygame.Surface,
    x: float,
    feet_y: float,
    height: float,
    look: int = 0,
    *,
    facing: int = 1,
    walking: float | None = None,
    outfit: dict | None = None,
    mood: str = "neutral",
    alpha: float = 1.0,
    item: str | None = None,
    using: bool = False,
    time: float = 0.0,
) -> pygame.Rect:
    """Draw a person standing at ``(x, feet_y)``.

    ``height`` is the height of the figure in pixels, ``walking`` the distance
    walked so far in metres (it moves the legs) or ``None`` when standing.
    Returns the rectangle the figure covers.
    """
    clothes = outfit_for(look)
    if outfit:
        clothes.update(outfit)
    unit = height * clothes.get("height", 1.0) / 58.0
    if alpha < 0.999:
        # Draw on a see-through layer first (used when stepping through a door).
        layer = pygame.Surface((int(60 * unit) + 4, int(70 * unit) + 4), pygame.SRCALPHA)
        rect = draw_person(
            layer,
            layer.get_width() / 2,
            layer.get_height() - 2,
            height,
            look,
            facing=facing,
            walking=walking,
            outfit=outfit,
            mood=mood,
            item=item,
            using=using,
            time=time,
        )
        layer.set_alpha(int(255 * max(0.0, alpha)))
        surface.blit(layer, (x - layer.get_width() / 2, feet_y - layer.get_height() + 2))
        return rect.move(x - layer.get_width() / 2, feet_y - layer.get_height() + 2)

    def u(value: float) -> int:
        return round(value * unit)

    swing = math.sin(walking * 5.2) if walking is not None else 0.0
    skin, shirt, trousers = clothes["skin"], clothes["shirt"], clothes["trousers"]
    hip_y = feet_y - u(24)
    shoulder_y = feet_y - u(45)
    head_y = feet_y - u(51)
    # Legs.
    for side, phase in ((-1, swing), (1, -swing)):
        foot_x = x + side * u(3) + phase * u(6)
        pygame.draw.line(
            surface, trousers, (x + side * u(3), hip_y), (foot_x, feet_y - u(2)), max(2, u(6))
        )
        pygame.draw.ellipse(
            surface, (30, 28, 28), (foot_x - u(3) + facing * u(2), feet_y - u(4), u(8), u(4))
        )
    # A bag on the far side, the body, then the near arm.
    if clothes.get("sack"):
        pygame.draw.circle(
            surface, (150, 124, 84), (round(x - facing * u(11)), shoulder_y + u(8)), u(10)
        )
        pygame.draw.line(
            surface,
            (112, 90, 60),
            (x - facing * u(9), shoulder_y + u(1)),
            (x - facing * u(4), shoulder_y + u(2)),
            2,
        )
    body = pygame.Rect(0, 0, u(17), u(24))
    body.midtop = (round(x), shoulder_y)
    pygame.draw.rect(surface, shirt, body, border_radius=u(5))
    if clothes.get("hoops"):
        for row in range(3):
            pygame.draw.rect(
                surface,
                clothes["hoops"],
                (body.left, body.top + u(4) + row * u(7), body.width, u(3)),
            )
    if clothes.get("stripes"):
        pygame.draw.rect(
            surface, clothes["stripes"], (body.left, body.top + u(13), body.width, u(3))
        )
        pygame.draw.rect(surface, clothes["stripes"], (body.left + u(3), body.top, u(3), u(13)))
        pygame.draw.rect(surface, clothes["stripes"], (body.right - u(6), body.top, u(3), u(13)))
    if clothes.get("badge"):
        pygame.draw.circle(
            surface, (236, 204, 80), (round(x + facing * u(4)), shoulder_y + u(6)), max(1, u(2))
        )
    arm_swing = -swing * u(5)
    hand = (x + facing * u(4) + arm_swing, shoulder_y + u(21))
    if using:
        hand = (x + facing * u(14), shoulder_y + u(9))
    pygame.draw.line(
        surface, darken(shirt, 0.18), (x + facing * u(2), shoulder_y + u(4)), hand, max(2, u(5))
    )
    pygame.draw.circle(surface, skin, (round(hand[0]), round(hand[1])), max(2, u(3)))
    if clothes.get("bag") and not outfit:
        pygame.draw.rect(
            surface,
            darken(shirt, 0.45),
            (hand[0] - u(5), hand[1] + u(2), u(10), u(8)),
            border_radius=2,
        )
    if item:
        draw_item(surface, item, hand[0] + facing * u(3), hand[1], unit, facing, using, time)
    # Head.
    pygame.draw.circle(surface, skin, (round(x), head_y), u(7))
    hair = clothes["hair"]
    hat = clothes.get("hat")
    if hat is None:
        pygame.draw.circle(
            surface, hair, (round(x), head_y - u(1)), u(7), draw_top_left=True, draw_top_right=True
        )
        pygame.draw.circle(
            surface,
            hair,
            (round(x - facing * u(3)), head_y),
            u(6),
            draw_top_left=facing > 0,
            draw_top_right=facing < 0,
            draw_bottom_left=facing > 0,
            draw_bottom_right=facing < 0,
        )
        if clothes.get("long_hair"):
            pygame.draw.rect(
                surface,
                hair,
                (
                    x - facing * u(7) - (u(4) if facing < 0 else 0) + (0 if facing < 0 else 0),
                    head_y,
                    u(4),
                    u(10),
                ),
                border_radius=2,
            )
    else:
        colour = clothes.get("hat_colour", (40, 40, 40))
        pygame.draw.circle(
            surface,
            colour,
            (round(x), head_y - u(1)),
            u(8),
            draw_top_left=True,
            draw_top_right=True,
        )
        if hat == "cap":
            pygame.draw.rect(
                surface,
                colour,
                (x - u(8) + (facing > 0) * u(4), head_y - u(3), u(12), u(3)),
                border_radius=1,
            )
            pygame.draw.rect(
                surface, lighten(colour, 0.5), (x - u(7), head_y - u(4), u(14), max(1, u(1)))
            )
        elif hat == "helmet":
            pygame.draw.rect(
                surface, colour, (x - u(9), head_y - u(3), u(18), u(3)), border_radius=1
            )
    eye_x = x + facing * u(3)
    if clothes.get("mask"):
        pygame.draw.rect(surface, (20, 20, 22), (x - u(7), head_y - u(2), u(14), u(4)))
        pygame.draw.circle(surface, (240, 240, 240), (round(eye_x), head_y), max(1, u(1)))
    else:
        pygame.draw.circle(surface, (30, 26, 24), (round(eye_x), head_y), max(1, round(1.2 * unit)))
    if mood == "angry":
        pygame.draw.line(
            surface, (30, 26, 24), (eye_x - u(3), head_y - u(4)), (eye_x + u(2), head_y - u(2)), 2
        )
        pygame.draw.line(
            surface, (200, 40, 30), (x - u(2), head_y + u(4)), (x + u(3), head_y + u(4)), 2
        )
    return pygame.Rect(round(x - u(12)), round(feet_y - u(60)), u(24), u(60))


def draw_item(
    surface: pygame.Surface,
    item: str,
    x: float,
    y: float,
    unit: float,
    facing: int,
    using: bool,
    time: float,
) -> None:
    """Something a person carries.  Unknown items become a small parcel."""

    def u(value: float) -> int:
        return round(value * unit)

    if "extinguisher" in item:
        pygame.draw.rect(surface, (206, 40, 34), (x - u(3), y - u(4), u(6), u(13)), border_radius=2)
        pygame.draw.rect(surface, (40, 40, 42), (x - u(2), y - u(7), u(4), u(3)))
        pygame.draw.line(surface, (40, 40, 42), (x, y - u(6)), (x + facing * u(7), y - u(8)), 2)
        if using:
            # A cloud of foam, puffing out in front.
            for puff in range(7):
                age = (time * 2.2 + puff / 7) % 1.0
                px = x + facing * (u(9) + age * u(46))
                py = y - u(8) + math.sin(puff * 2.1 + time * 9) * u(4) * age
                radius = max(2, u(2 + 6 * age))
                cloud = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
                pygame.draw.circle(
                    cloud, (246, 248, 250, int(210 * (1 - age))), (radius, radius), radius
                )
                surface.blit(cloud, (px - radius, py - radius))
    elif "food" in item or "can" in item:
        pygame.draw.rect(
            surface, (196, 200, 204), (x - u(3), y - u(1), u(7), u(7)), border_radius=1
        )
        pygame.draw.rect(surface, (222, 120, 50), (x - u(3), y + u(1), u(7), u(3)))
    else:
        pygame.draw.rect(surface, (168, 130, 84), (x - u(4), y - u(1), u(9), u(8)), border_radius=1)
        pygame.draw.line(surface, (110, 84, 52), (x, y - u(1)), (x, y + u(7)), 1)


# --------------------------------------------------------------------- actors
def draw_cat(
    surface: pygame.Surface,
    x: float,
    feet_y: float,
    unit: float,
    facing: int,
    state: str,
    time: float,
) -> None:
    def u(value: float) -> int:
        return round(value * unit)

    fur, dark, belly = (226, 138, 52), (176, 96, 30), (250, 232, 208)
    walking = state in ("walk", "run")
    eating = state == "eat"
    bob = math.sin(time * 9) * u(1) if walking else 0
    # Tail.
    tail_tip = math.sin(time * 3.1) * u(4)
    points = [
        (x - facing * u(10), feet_y - u(8)),
        (x - facing * u(17), feet_y - u(13)),
        (x - facing * u(19) + tail_tip, feet_y - u(22)),
    ]
    pygame.draw.lines(surface, fur, False, points, max(2, u(3)))
    if walking:
        for index, offset in enumerate((-7, -2, 4, 8)):
            swing = math.sin(time * 11 + index * 1.7) * u(3)
            pygame.draw.line(
                surface,
                dark,
                (x + facing * u(offset), feet_y - u(6)),
                (x + facing * u(offset) + swing, feet_y),
                max(2, u(2)),
            )
        pygame.draw.ellipse(surface, fur, (x - u(12), feet_y - u(14) + bob, u(24), u(10)))
    else:
        # Sitting: an upright body on its haunches.
        pygame.draw.ellipse(surface, fur, (x - u(9), feet_y - u(15), u(17), u(15)))
        pygame.draw.ellipse(surface, belly, (x - u(3) + facing * u(3), feet_y - u(11), u(7), u(10)))
        pygame.draw.ellipse(surface, dark, (x - u(8), feet_y - u(3), u(16), u(4)))
    for stripe in (-4, 0, 4):
        pygame.draw.line(
            surface,
            dark,
            (x + u(stripe), feet_y - u(14) + bob),
            (x + u(stripe) - u(1), feet_y - u(10) + bob),
            max(1, u(1)),
        )
    head_y = feet_y - (u(8) if eating else u(19)) + bob
    head_x = x + facing * (u(12) if eating else u(7))
    pygame.draw.circle(surface, fur, (round(head_x), round(head_y)), u(6))
    for side in (-1, 1):
        ear = [
            (head_x + side * u(5), head_y - u(3)),
            (head_x + side * u(4), head_y - u(10)),
            (head_x + side * u(1), head_y - u(5)),
        ]
        pygame.draw.polygon(surface, fur, ear)
    pygame.draw.circle(surface, belly, (round(head_x + facing * u(3)), round(head_y + u(2))), u(3))
    pygame.draw.circle(
        surface, (40, 30, 24), (round(head_x + facing * u(2)), round(head_y - u(1))), max(1, u(1))
    )
    pygame.draw.circle(
        surface,
        (230, 120, 130),
        (round(head_x + facing * u(5)), round(head_y + u(1))),
        max(1, u(1)),
    )
    if eating:
        pygame.draw.ellipse(
            surface, (180, 184, 190), (head_x + facing * u(2) - u(7), feet_y - u(4), u(14), u(5))
        )
        pygame.draw.ellipse(
            surface, (150, 96, 60), (head_x + facing * u(2) - u(5), feet_y - u(5), u(10), u(3))
        )


def draw_fire(
    surface: pygame.Surface,
    x: float,
    feet_y: float,
    unit: float,
    size: float,
    state: str,
    time: float,
) -> None:
    def u(value: float) -> int:
        return round(value * unit)

    # The rubbish bin that is burning.
    pygame.draw.rect(
        surface, (74, 78, 84), (x - u(8), feet_y - u(18), u(16), u(18)), border_radius=2
    )
    pygame.draw.rect(
        surface, (52, 56, 60), (x - u(9), feet_y - u(20), u(18), u(4)), border_radius=2
    )
    size = max(0.0, size)
    if size <= 0.02:
        return
    reach = u(16 + 44 * size)
    gfx.glow(surface, (255, 150, 40), (x, feet_y - u(22)), reach * 1.2)
    for layer, colour in enumerate(((226, 60, 24), (246, 140, 30), (252, 220, 80))):
        scale = 1.0 - layer * 0.28
        tongues = 5
        points = [(x - u(9) * scale - reach * 0.22 * scale, feet_y - u(18))]
        for tongue in range(tongues):
            share = tongue / (tongues - 1)
            flicker = 0.75 + 0.25 * math.sin(time * (9 + tongue * 1.7) + tongue * 2.3 + layer)
            tip_x = x + (share - 0.5) * reach * 0.8 * scale + math.sin(time * 6 + tongue) * u(2)
            tip_y = (
                feet_y - u(18) - reach * scale * flicker * (0.65 + 0.35 * math.sin(share * math.pi))
            )
            points.append((tip_x, tip_y))
            if tongue < tongues - 1:
                points.append((tip_x + reach * 0.1 * scale, feet_y - u(18) - reach * 0.3 * scale))
        points.append((x + u(9) * scale + reach * 0.22 * scale, feet_y - u(18)))
        pygame.draw.polygon(surface, colour, points)
    if state == "sprayed":
        for puff in range(6):
            age = (time * 1.4 + puff / 6) % 1.0
            radius = max(2, u(4 + 8 * age))
            cloud = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(
                cloud, (240, 242, 244, int(190 * (1 - age))), (radius, radius), radius
            )
            surface.blit(
                cloud,
                (x + math.sin(puff * 2.4) * u(12) - radius, feet_y - u(24) - age * u(34) - radius),
            )


def draw_bomb(surface: pygame.Surface, x: float, y: float, unit: float, time: float) -> None:
    def u(value: float) -> int:
        return round(value * unit)

    pygame.draw.circle(surface, (24, 24, 28), (round(x), round(y)), u(9))
    pygame.draw.circle(surface, (70, 70, 78), (round(x - u(3)), round(y - u(3))), u(3))
    pygame.draw.rect(surface, (60, 60, 66), (x - u(3), y - u(13), u(6), u(5)))
    pygame.draw.line(surface, (150, 120, 80), (x, y - u(13)), (x + u(6), y - u(19)), 2)
    if int(time * 4) % 2 == 0:
        gfx.glow(surface, (255, 60, 40), (x + u(6), y - u(19)), u(9))
        pygame.draw.circle(
            surface, (255, 220, 120), (round(x + u(6)), round(y - u(19))), max(2, u(2))
        )


def draw_placeholder(
    surface: pygame.Surface, x: float, feet_y: float, unit: float, kind: str
) -> None:
    """A sign with the name of a kind of actor the game has no picture for."""
    label = gfx.font(max(11, round(13 * unit))).render(kind, True, (30, 30, 30))
    board = pygame.Rect(0, 0, max(round(30 * unit), label.get_width() + 10), round(26 * unit))
    board.midbottom = (round(x), round(feet_y - 16 * unit))
    pygame.draw.rect(surface, (90, 70, 50), (x - 2, board.bottom, 4, round(16 * unit)))
    pygame.draw.rect(surface, (246, 222, 120), board, border_radius=3)
    pygame.draw.rect(surface, (60, 50, 30), board, 2, border_radius=3)
    surface.blit(label, label.get_rect(center=board.center))


# -------------------------------------------------------------------- bubbles
BUBBLE_COLOURS: dict[str, tuple[Colour, Colour, Colour]] = {
    # style: (fill, edge, ink)
    "speech": ((255, 255, 255), (40, 40, 44), (24, 24, 28)),
    "shout": ((255, 240, 150), (196, 50, 30), (120, 20, 10)),
    "thought": ((232, 238, 246), (110, 124, 142), (60, 70, 86)),
}


def draw_bubble(
    surface: pygame.Surface,
    text: str,
    anchor: tuple[float, float],
    style: str = "speech",
    bounds: pygame.Rect | None = None,
    alpha: float = 1.0,
    avoid: list[pygame.Rect] | None = None,
) -> pygame.Rect:
    """A speech bubble whose tail points at ``anchor`` (the speaker's head).

    ``avoid`` is a list of rectangles (other bubbles) this one must not cover:
    it moves up until it is free.  Returns the rectangle of the bubble.
    """
    size = 17 if style == "shout" else 15
    lines = gfx.wrap(text.upper() if style == "shout" else text, size, 230)
    line_height = gfx.font(size).get_height() + 1
    width = max(gfx.font(size).size(line)[0] for line in lines) + 18
    height = line_height * len(lines) + 12
    bounds = (bounds or surface.get_rect()).inflate(-8, -8)
    box = pygame.Rect(0, 0, width, height)
    box.midbottom = (round(anchor[0] + 12), round(anchor[1] - 12))
    box.clamp_ip(bounds)
    for _attempt in range(5):
        hit = box.collidelist(avoid) if avoid else -1
        if hit < 0:
            break
        box.bottom = avoid[hit].top - 5
        if box.top < bounds.top:
            box.top = bounds.top
            break
    fill, edge, ink = BUBBLE_COLOURS.get(style, BUBBLE_COLOURS["speech"])
    tail_length = int(max(8, min(70, anchor[1] - 3 - box.bottom)))
    layer = pygame.Surface((box.width + 4, box.height + tail_length + 6), pygame.SRCALPHA)
    local = pygame.Rect(2, 2, box.width, box.height)
    tail_x = int(max(12, min(box.width - 12, anchor[0] - box.left)))
    tip_x = int(max(2, min(box.width, anchor[0] - box.left)))
    if style == "thought":
        pygame.draw.rect(layer, fill, local, border_radius=12)
        pygame.draw.rect(layer, edge, local, 2, border_radius=12)
        for step, radius in enumerate((4, 3, 2)):
            share = (step + 1) / 4
            centre = (
                round(tail_x + (tip_x - tail_x) * share),
                round(local.bottom + 3 + (tail_length - 4) * share),
            )
            pygame.draw.circle(layer, fill, centre, radius)
            pygame.draw.circle(layer, edge, centre, radius, 1)
    else:
        tip = (tip_x, local.bottom + tail_length)
        outline = [
            (tail_x - 8, local.bottom - 2),
            (tail_x + 9, local.bottom - 2),
            (tip[0], tip[1] + 3),
        ]
        pygame.draw.polygon(layer, edge, outline)
        pygame.draw.rect(layer, fill, local, border_radius=9)
        pygame.draw.rect(layer, edge, local, 2, border_radius=9)
        pygame.draw.polygon(
            layer, fill, [(tail_x - 6, local.bottom - 2), (tail_x + 7, local.bottom - 2), tip]
        )
    y = local.top + 6
    for line in lines:
        image = gfx.font(size).render(line, True, ink)
        layer.blit(image, image.get_rect(midtop=(local.centerx, y)))
        y += line_height
    if alpha < 0.999:
        layer.set_alpha(int(255 * max(0.0, alpha)))
    surface.blit(layer, (box.left - 2, box.top - 2))
    return box


# -------------------------------------------------------------------- effects
def draw_effect(
    surface: pygame.Surface,
    kind: str,
    x: float,
    y: float,
    progress: float,
    seed: int,
    unit: float,
    data: dict,
) -> None:
    """One frame of a visual effect; ``progress`` runs from 0.0 to 1.0."""

    def u(value: float) -> int:
        return round(value * unit)

    fade = max(0.0, 1.0 - progress)
    if kind == "explosion":
        radius = u(20 + 90 * progress)
        layer = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        centre = (radius + 2, radius + 2)
        pygame.draw.circle(layer, (255, 120, 30, int(220 * fade)), centre, radius)
        pygame.draw.circle(layer, (255, 210, 90, int(240 * fade)), centre, int(radius * 0.66))
        pygame.draw.circle(layer, (255, 255, 230, int(255 * fade)), centre, int(radius * 0.3))
        surface.blit(layer, (x - centre[0], y - centre[1]))
        for ray in range(12):
            angle = ray * math.pi / 6 + seed
            length = radius * (1.1 + 0.4 * hash01(seed, ray))
            end = (x + math.cos(angle) * length, y + math.sin(angle) * length)
            start = (x + math.cos(angle) * radius * 0.7, y + math.sin(angle) * radius * 0.7)
            pygame.draw.line(surface, (255, 220, 120), start, end, 2)
    elif kind == "smoke":
        for puff in range(8):
            age = min(1.0, progress * 1.3 + hash01(seed, puff) * 0.25)
            radius = u(8 + 26 * age)
            cloud = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            grey = 90 + int(70 * hash01(seed, puff, 2))
            pygame.draw.circle(
                cloud, (grey, grey, grey + 4, int(170 * fade)), (radius, radius), radius
            )
            px = x + (hash01(seed, puff, 3) - 0.5) * u(50) + math.sin(progress * 4 + puff) * u(6)
            surface.blit(cloud, (px - radius, y - u(10) - age * u(110) - radius))
    elif kind == "confetti":
        colours = [
            (236, 70, 110),
            (250, 200, 60),
            (80, 180, 230),
            (120, 210, 120),
            (190, 120, 230),
            (255, 255, 255),
        ]
        for piece in range(70):
            angle = hash01(seed, piece, 1) * math.tau
            speed = 0.4 + hash01(seed, piece, 2)
            burst = min(1.0, progress * 4)
            px = x + math.cos(angle) * u(150) * speed * burst
            py = y + math.sin(angle) * u(70) * speed * burst + u(190) * progress * progress
            colour = colours[piece % len(colours)]
            width = u(4) if int(progress * 20 + piece) % 2 else u(2)
            pygame.draw.rect(surface, colour, (px, py, max(2, width), max(2, u(4))))
    elif kind == "sparks":
        for spark in range(14):
            angle = hash01(seed, spark, 1) * math.tau
            length = u(10 + 40 * progress) * (0.5 + hash01(seed, spark, 2))
            start = (x + math.cos(angle) * length * 0.5, y + math.sin(angle) * length * 0.5)
            end = (x + math.cos(angle) * length, y + math.sin(angle) * length)
            pygame.draw.line(surface, (255, 230, 120), start, end, 2)
    elif kind not in ("shake", "flash"):
        # An effect the game does not know: a ring, so that something is visible.
        radius = u(12 + 40 * progress)
        pygame.draw.circle(surface, (255, 255, 255), (round(x), round(y)), radius, 2)
        gfx.text(surface, kind, (x, y - radius - 4), 13, (255, 255, 255), "midbottom")
