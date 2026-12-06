---
name: check-visuals
description: Look at what MetroSim draws without opening a window - take screenshots of a station, a scenario, the menu or a whole drive, and judge them. Use after any change to rendering, the HUD, the driver's desk, a line file's style, or an extension that shows something; and whenever asked "what does it look like".
---

# Check the visuals

The game can run without a window and save what it would have shown.  Use
this instead of starting the real game from an automated session - never open
a window on the owner's desktop unasked.

## One picture

```bash
uv run metrosim --line budapest_m1 --autopilot --events off --screenshot shot.png --frames 600
```

- `--screenshot FILE` runs headless (no window, no sound) and writes a PNG of
  1280 x 720 pixels.
- `--frames N` is how long to run first: 60 frames are one second of game
  time.  The autopilot needs about 40 seconds (2400 frames) to leave the
  first station and 1 to 2 minutes per station after that.
- Without `--line` (or another drive option) the picture shows the **menu**.

Then read the PNG with the image-reading tool and actually look at it.

| To see ... | Add |
|---|---|
| a certain station | `--from "Opera"` (the drive starts there, doors closed) - 200 frames are enough |
| the other direction | `--reverse` |
| a scenario | `--scenario hungry_cat --autopilot` and enough frames to reach its trigger: a `station` scenario starts when the doors open at the *second* station |
| chaos | `--events chaos --seed 3` (the same seed gives the same run) |
| the game with replaced pictures | `--assets docs/examples/assets` |
| own extensions or lines | `--extensions FOLDER`, `--lines FOLDER` |
| no built-in extensions | `--no-builtin` |

Scratch pictures do not belong in the repository: write them to a temporary
folder.  Pictures for the documentation go to `docs/images/`.

## What to look for

Go through this list on every picture - most rendering bugs are one of these:

1. **Text**: cut off, overlapping, outside its box, unreadable on its
   background.  Long station names ("Charles de Gaulle – Étoile") are the
   test case.
2. **Layers**: the train in front of the far wall and behind the near
   platform; people on the platform, not floating; signs not behind posters.
3. **Edges**: where a station begins and ends, where a tunnel becomes
   daylight - no gaps, no seams every 12 m (the world is painted in chunks).
4. **The line diagram** at the top: every station has a dot, the train marker
   is at the right place, labels do not collide.
5. **The distance** to the next station counts down and reads `0.0 m` at a
   perfect stop.
6. **The desk**: lever position matches the notch label, lamps match the
   state of the doors.
7. **Both zoom levels** if the change is about the world (`Z` in the game;
   the zoom is a setting, so test it in a rendering test rather than by
   screenshot).

A blinking element (the "AUTOPILOT" label, warning lamps) may be off in the
frame you caught - take another frame before calling it a bug.

## Many pictures

For a contact sheet of several stations, write a short script outside the
repository that builds a `WorldView` directly:

```python
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame

from metrosim.core.line import load_line
from metrosim.core.sim import Simulation
from metrosim.ui.world import WorldView

pygame.init()
pygame.display.set_mode((1280, 720))
line = load_line("paris_m1")
sim = Simulation(line, seed=3)
sim.start()
view = WorldView(sim, (1280, 370))
for station in line.stations:
    sim.passengers.prepare(station)
    sim.train.position = station.position - 45  # the train half-way in
    view.update(0.5)
    picture = pygame.Surface((1280, 370))
    view.draw(picture)
    pygame.image.save(picture, f"/tmp/{station.id}.png")
```

## A whole drive

To be sure a change did not break a line, let the computer drive it to the
end through the real game.  The slow tests do exactly that:

```bash
uv run pytest tests/integration -q
```

## Turning a look into a test

A bug found by looking should not come back.  Rendering tests live in
`tests/ui/test_rendering.py`; they draw to an off-screen surface and assert
on **colours in a region** or on geometry (a plaque is narrower than its bay,
a label does not leave its box) - never on exact pixels of text, which differ
between font versions.
