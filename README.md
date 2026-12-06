# MetroSim

A metro driving simulator in 2D.  You are the driver: keep to the timetable,
stop at the mark, mind the doors and the speed limit - and expect surprises,
because a hungry cat, a thief or a call about a bomb can turn up at any time.

The lines are real - **Budapest M1 and M2, Paris line 1** - with their real
stations.  The surprises are small Python files, and writing one is meant to
be a pleasant way to practise Python.

![Arriving at Charles de Gaulle – Étoile on Paris line 1](docs/images/drive-paris-line-1.png)

| | |
|---|---|
| ![The station cat wants to be fed](docs/images/scenario-hungry-cat.png) | ![The menu](docs/images/menu.png) |

- **Drive** with the keyboard, the mouse or a joystick; the Thrustmaster
  T.Flight Hotas X is set up out of the box (the throttle is the lever).
- **See where you are**: the line with all its stations runs along the top of
  the screen, with the distance to the next stop in metres.
- **Be judged**: points for stopping at the mark, being on time, giving
  passengers time to board, keeping to the speed limit and driving gently.
- **Be surprised**: eight extensions come with the game, among them a fire on
  the platform, a police chase and a bomb that must not slow down.
- **Write your own**: an extension is one Python file; the smallest has four
  lines.  [The guide](docs/extension-guide.md) teaches it in nine lessons.

## Contents

- [Getting started](#getting-started)
- [How to drive](#how-to-drive)
- [Keys](#keys)
- [Joystick](#joystick)
- [The lines](#the-lines)
- [How you are judged](#how-you-are-judged)
- [Surprises](#surprises)
- [Write your own extension](#write-your-own-extension)
- [Pictures, sounds and voices](#pictures-sounds-and-voices)
- [The command line](#the-command-line)
- [For developers](#for-developers)
- [What has not been tried yet](#what-has-not-been-tried-yet)
- [Sources and licence](#sources-and-licence)

## Getting started

You need Python 3.11 or newer.  The game runs on Linux (made on Ubuntu) and is
written to run on Windows as well.

**With [uv](https://docs.astral.sh/uv/getting-started/installation/)**
(recommended - it fetches the right Python and everything else by itself):

```bash
git clone https://github.com/bvigh/MetroSim.git
cd MetroSim
uv run metrosim
```

**With plain Python** on Ubuntu:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/metrosim
```

... and on Windows (PowerShell or the command prompt):

```powershell
py -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\metrosim
```

The game opens in a window; **F11** switches to full screen.  The only things
it installs are [pygame-ce](https://pyga.me) and numpy.

*Why not in the browser?*  A joystick, sound without delay and extensions
that are ordinary Python files on your disk are all much easier in a real
program - and that is what makes the game fun to tinker with.

## How to drive

The trip starts at the first station with the doors closed.

1. **Open the doors** (`O`).  Passengers get off and on.
2. **Wait** until the boarding bar is full *and* the departure time has come -
   the top of the screen counts down to it.
3. **Close the doors** (`C`) and wait for the "doors closed" lamp.
4. **Power**: push the lever forward (`↑` or `W`, step by step).  Watch the
   speed limit on the speedometer.
5. **Coast**: put the lever to neutral (`X`).  A metro train rolls a long way.
6. **Brake** (`↓` or `S`) early and gently.  The strip under the line diagram
   shows the platform coming; the big number is the distance to the stop mark.
7. **Stop** with the front of the train at the mark - within half a metre is
   perfect - and open the doors again.

Press **F1** in the game for the keys, **F9** to watch the autopilot do it,
and **Esc** for the pause menu.

## Keys

| | Key | | Key |
|---|---|---|---|
| Lever: more power / less brake | `↑` or `W` | Call the control centre | `R` |
| Lever: less power / more brake | `↓` or `S` | Call the police | `P` |
| Lever to neutral | `X` | Call the fire brigade | `F` |
| Open the doors | `O` | Call an ambulance | `M` |
| Close the doors | `C` | Make an announcement | `N` |
| Emergency brake | `Backspace` | Answers in a dialog | `1` `2` `3` `4` |
| Horn | `H` | Pause | `Esc` |
| Leave / enter the cab | `E` | Show the keys | `F1` |
| Walk (outside the cab) | `←` `→` or `A` `D` | Zoom | `Z` |
| Use / action (hold) | `Space` | Full screen | `F11` |
| | | Save a screenshot | `F12` |

For people who write extensions: `F2` starts a scenario by hand, `F3` shows
what the game is doing, `F5` loads the extensions (and pictures and sounds)
again, `F9` switches the autopilot on and off.

Every key can be changed under **Keys and joystick ...** in the menu.  Every
button of the driver's desk can also be clicked with the mouse.

## Joystick

Plug the joystick in before or while the game runs; it is recognised by
itself.

### Thrustmaster T.Flight Hotas X

**Set the switch at the back to "PC"** before you plug it in (the game tells
you if it finds the stick in "PS3" mode - the buttons are numbered
differently there).

| On the joystick | Does |
|---|---|
| **Throttle** forward / back | power / brake; the notch in the middle is neutral |
| Stick left / right | walk when outside the cab |
| Hat switch | answers in a dialog: up = 1, right = 2, down = 3, left = 4 |
| Button 1 (trigger) | use / action |
| Button 2 | horn |
| Button 3 | open the doors |
| Button 4 | close the doors |
| Button 5 | call the police |
| Button 6 | call the fire brigade |
| Button 7 | call an ambulance |
| Button 8 | call the control centre |
| Button 9 | leave / enter the cab |
| Button 10 | make an announcement |
| Button 11 (SE) | pause |
| Button 12 (ST) | emergency brake |

If the throttle is parked on "power" when a drive begins, the train does not
move until you have pulled it back to the middle once - on purpose.

### Any other joystick or gamepad

It gets a general layout.  Under **Keys and joystick ...** you can give every
action a button (select it, press Enter, press the button) and choose which
axis is the lever.  The choices are remembered per joystick.

## The lines

| | Line | Stations | Length | Train |
|---|---|---|---|---|
| `budapest_m1` | **Budapest M1** - the little yellow underground of 1896 | 11 | 4.2 km | Ganz articulated unit |
| `budapest_m2` | **Budapest M2** - the red line under the Danube | 11 | 10.0 km | Alstom Metropolis |
| `paris_m1` | **Paris line 1** - as it was around 2000-2008, with a driver | 25 | 16.4 km | MP 89, on rubber tyres |

Choose the line, the direction and - for a shorter trip - the first and last
station in the menu.  The stations have their real names and are the right
distance apart; each is painted in the colours and the shape of the real one,
as far as a side view allows.

A line is one small text file, so you can
[add your own](docs/lines.md#your-own-line-in-five-minutes).  The same page
says which numbers are measured and which are estimates.

## How you are judged

| | Points |
|---|---|
| **Stop** within 0.5 m / 1.5 m / 3 m of the mark / further off | +100 / +70 / +40 / +15 |
| A gentle stop | +10 |
| **On time** (up to 10 s late) / up to 30 s late | +50 / +25 |
| More than a minute late | -20 |
| Leaving more than 8 s early | -30 |
| **Doors** closed before the minimum time | -40 |
| Passengers left behind | -5 each (at most -30) |
| Closing the doors on somebody | -15 |
| **Speeding** by more than 3 km/h | -3 per second |
| Speeding by 15 km/h: the train brakes by itself | -50 |
| **Jolts**: harsh braking or acceleration | -10 |
| Emergency brake at speed | -20 |
| Running through a station | -150 |
| Passing a red signal | -100 |
| Hitting something | -200 |

Scenarios give and take points of their own.  At the end of a trip the points
become stars and a grade from A (90 % of what was possible) to F.

## Surprises

Set how often they happen with **Surprises** in the menu: off, calm, normal
or chaos.

| Scenario | What happens |
|---|---|
| **Fire at the station** | A bin burns on the platform.  Call the fire brigade, leave the cab, take the extinguisher and put it out. |
| **Hungry cat** | The station cat is the station master, and there is no departure until it is fed.  Leave the cab and walk up to it. |
| **Emergency in the tunnel** | Workers on the track: stop before the red signal. |
| **Train ahead** | The train in front is stuck.  Stop at the red signal and wait until it has moved on. |
| **Police chase** | A thief jumps on at the last second.  Call the police and tell them which station comes next - quickly, and out of four. |
| **Bomb on the train** | It goes off if the train gets too slow.  Call the police and run through the stations until it is defused. |

Two more extensions give the game its voice: passengers comment on your
driving in speech bubbles, and the stations are announced in Hungarian or
French.

## Write your own extension

Make a file `extensions/hello.py` next to where you start the game:

```python
from metrosim.api import on


@on("doors_opened")
def greet(game, event):
    game.say(f"Hello, {event.station.name}!")
```

Start the game - a passenger now greets every station.  Change the file,
press **F5**, and the change is there without restarting.  A mistake never
breaks the game: it shows a red note with the file and the line number.

A scenario is a small class:

```python
from metrosim.api import Scenario


class LostTeddy(Scenario):
    title = "Lost teddy"
    trigger = "station"

    def start(self, game):
        self.teddy = game.spawn("teddy", label="Teddy")
        game.hold_train("teddy")
        game.objective("Fetch the teddy from the platform.", target=self.teddy)

    def on_driver_action(self, game, event):
        if event.target is self.teddy:
            self.teddy.remove()
            self.succeed(80, "Teddy is safe!")
```

- **[The extension guide](docs/extension-guide.md)** - nine short lessons with
  exercises, from four lines to a tested scenario with its own pictures.
- **[The API reference](docs/api-reference.md)** - every event, every method.
- **[`extensions/_template.py`](extensions/_template.py)** - copy it and begin.
- **[The built-in extensions](src/metrosim/extensions)** - the six scenarios
  above are written with exactly the same API, as examples to read.

## Pictures, sounds and voices

The game needs no media files: it draws everything and computes every sound.
But any figure and any sound can be replaced by a file in an `assets` folder,
and the announcements can get a voice:

```bash
uv run --with piper-tts python -m piper_tts.download_voices hu_HU-anna-medium --data-dir voices
uv run --with piper-tts python tools/voice_announcements.py budapest_m2
```

[docs/assets.md](docs/assets.md) explains all of it - also where free media
can be found, what generated ones cost, which licences are safe, and
[how you can help](docs/assets.md#how-you-can-help).

## The command line

```bash
uv run metrosim --help
```

| | |
|---|---|
| `--line paris_m1 --reverse` | straight into the cab, no menu |
| `--from "Astoria" --to "Keleti pályaudvar"` | a part of the line |
| `--events chaos` | surprises: `off`, `calm`, `normal`, `chaos` |
| `--scenario hungry_cat` | this scenario at its first opportunity |
| `--autopilot` | let the computer drive |
| `--seed 7` | the same number gives the same passengers and the same surprises |
| `--menu` | show the menu even though a line was given |
| `--extensions my_folder` | more extensions (`--no-builtin`: without the built-in ones) |
| `--lines my_lines`, `--assets my_assets` | more line files, more media |
| `--fullscreen`, `--windowed`, `--mute` | window and sound |
| `--list-lines`, `--list-scenarios`, `--list-sounds`, `--list-announcements LINE` | print a list and quit |
| `--screenshot FILE --frames N` | run without a window and save a picture |

Settings and key bindings are remembered in `~/.config/metrosim` (Linux) or
`%APPDATA%\MetroSim` (Windows).

## For developers

```bash
uv sync --extra dev
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The tests need no window and no sound card.  `uv run pytest -m "not slow"`
skips the ones that drive whole lines.

| | |
|---|---|
| `src/metrosim/core` | the simulation: train, doors, passengers, timetable, rules.  Pure Python, never imports pygame. |
| `src/metrosim/api` | what extensions use: `Game`, `Scenario`, `on`, the director that picks scenarios |
| `src/metrosim/extensions` | the built-in scenarios |
| `src/metrosim/ui`, `input`, `audio` | the window, the keys and joystick, the synthesised sound |
| `src/metrosim/data` | the line files and the trains |
| `src/metrosim/testing.py` | `Playtest`: drive the game from a test |
| `tests` | unit tests, extension tests, rendering tests, whole-trip tests and tests that keep the documentation true |
| `docs` | the guide, the reference, the examples the guide quotes |
| `tools` | helper scripts |

[AGENTS.md](AGENTS.md) has the conventions - for people and for coding
assistants.  There are ready-made instructions ("skills") for the two most
common jobs in [`.claude/skills`](.claude/skills): writing an extension and
adding a line.

## What has not been tried yet

The game was developed without a screen, loudspeakers or a joystick attached
- everything was checked through tests and saved pictures.  So, honestly:

- **Nobody has heard the sounds.**  They are synthesised and tested for
  length and loudness, not for beauty.
- **The joystick layout was written from the description of the device** and
  tested with a simulated one.  If a button is wrong, change it under *Keys
  and joystick*, and please tell me.
- **Windows** is covered by the automatic tests once the repository is on
  GitHub, but nobody has played there yet.
- **Colours and several numbers are estimates** - see
  [where the numbers come from](docs/lines.md#where-the-numbers-come-from).

## Sources and licence

The code is under the [MIT licence](LICENSE).

Station names, their order and the distances come from OpenStreetMap
(© OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright)),
Wikipedia, urbanrail.net, metros.hu, villamosok.hu and the operators' pages;
every line file lists its sources.

MetroSim is a hobby project.  It is not connected with BKK, BKV or RATP, and
it was inspired by - but shares nothing with - the old Paris metro simulators
that many of us remember.
