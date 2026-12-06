"""Where the parts of the driving screen are.

The game always draws a picture of 1280 x 720 pixels; pygame stretches it to
the size of the window.  So these numbers are right on every monitor.
"""

from __future__ import annotations

import pygame

#: Size of the picture the game draws.
SIZE = (1280, 720)

#: The line diagram, the clock and the distance to the next station.
TOP = pygame.Rect(0, 0, 1280, 112)
#: The "look ahead" strip: the next few hundred metres of track.
STRIP = pygame.Rect(0, 112, 1280, 38)
#: The side view of the train.
WORLD = pygame.Rect(0, 150, 1280, 370)
#: The driver's desk.
DESK = pygame.Rect(0, 520, 1280, 200)

# Colours that are used all over the screen.
PANEL = (24, 27, 32)
PANEL_LIGHT = (38, 42, 50)
EDGE = (70, 76, 86)
TEXT = (236, 238, 240)
MUTED = (150, 156, 166)
GOOD = (96, 214, 124)
WARN = (255, 190, 60)
BAD = (255, 92, 72)
ACCENT = (255, 222, 60)
