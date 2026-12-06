# Lines and trains

A metro line is one small text file.  This page explains the format, shows how
to add a line of your own, and says honestly which numbers of the lines that
ship with the game are real and which are guesses.

- [The lines that come with the game](#the-lines-that-come-with-the-game)
- [Your own line in five minutes](#your-own-line-in-five-minutes)
- [The line file](#the-line-file)
- [Trains](#trains)
- [What the game works out by itself](#what-the-game-works-out-by-itself)
- [Where the numbers come from](#where-the-numbers-come-from)
- [Adding a real line: a checklist](#adding-a-real-line-a-checklist)

## The lines that come with the game

| `--line` | Line | Stations | Length | Timetable | Train |
|---|---|---|---|---|---|
| `budapest_m1` | Budapest M1, the Millennium Underground of 1896: Vörösmarty tér – Mexikói út | 11 | 4.2 km | 14 min | Ganz articulated unit (MFAV) |
| `budapest_m2` | Budapest M2, the red east-west line: Déli pályaudvar – Örs vezér tere | 11 | 10.0 km | 20 min | Alstom Metropolis AM5-M2 |
| `paris_m1` | Paris line 1 as it was around 2000-2008: La Défense – Château de Vincennes | 25 | 16.4 km | 39 min | MP 89 CC, on rubber tyres |

```bash
uv run metrosim --list-lines
```

Every line can be driven both ways (`--reverse`) and in part
(`--from "Astoria" --to "Keleti pályaudvar"`).  The files are in
[`src/metrosim/data/lines`](../src/metrosim/data/lines) - they are the best
examples of everything described below.

## Your own line in five minutes

Make a folder called `lines` in the folder you start the game from, and save
this as `lines/toytown.toml`
(it is also in [`docs/examples/lines`](examples/lines/toytown.toml)):

```toml
# A made-up line with three stations.  Copy it and make it yours.

id = "toytown"
name = "T1"
city = "Toytown"
description = "A made-up line with three stations: copy it and make it yours."
color = "#2E9E5B"
train = "generic_metro"
speed_limit = 60
start_time = "09:00"

[style]
kind = "columns"
wall = "#E8E2D0"
band = "#2E9E5B"

[[stations]]
name = "Castle Street"
distance = 0

[[stations]]
name = "Marzipan Square"
distance = 700
popularity = 1.5
style = { kind = "vault", wall = "#F3D9E0" }

[[stations]]
name = "Zoo"
distance = 950
style = { kind = "surface" }

[[restrictions]]
at = "Zoo"
from = -200
to = 40
limit = 30
note = "points before the terminus"

[[scenery]]
at = "Zoo"
from = -300
to = 80
kind = "surface"
```

Then drive it:

```bash
uv run metrosim --line toytown
```

The line also appears in the menu.  The game looks for line files in

1. the lines that ship with the game,
2. `lines/` in the folder the game was started from,
3. `lines/` in the settings folder of the game (`~/.config/metrosim` on Linux,
   `%APPDATA%\MetroSim` on Windows),
4. every folder given with `--lines FOLDER`.

A later file with the same file name replaces an earlier one, so you can
change a built-in line by copying its file into your `lines` folder.

Two rules to remember:

- **The file name is the name of the line.**  `toytown.toml` is driven with
  `--line toytown`.  Give `id` the same value.
- **A mistake in the file never breaks the game - it is reported.**  The
  terminal says what is wrong ("One and Two are too close together", "uses the
  unknown train 'tgv'", the line and column of a missing quote), `--list-lines`
  shows "cannot be used" with the reason, and the menu refuses to start that
  line.  Read the message, fix the file, start again.

## The line file

The format is [TOML](https://toml.io): `key = value` lines, `[tables]` and
`[[lists of tables]]`.  Text goes in quotes, numbers do not.  Colours are
written like in web pages: `"#E41F18"`.

### The line itself

| Key | Meaning | Default |
|---|---|---|
| `id` | the name for `--line`; the same as the file name | the file name |
| `name` | the short name on the line badge: `"M2"`, `"1"` | required |
| `long_name` | the full name | - |
| `city`, `country` | where the line is | `""` |
| `description` | one sentence for the menu | - |
| `era` | which period the file shows ("since 2013: Alstom trains") | - |
| `color`, `text_color` | the colour of the line and of the text on it | grey, white |
| `train` | a train from [`trains.toml`](#trains), or a table describing one | required |
| `speed_limit` | the line speed in km/h | `70` |
| `start_time` | the clock at the start of the trip, `"07:42"` | `"08:00"` |
| `dwell` | scheduled seconds with open doors at each station | `20` |
| `min_dwell` | the doors must stay open at least this long, seconds | `10` |
| `platform_length` | metres; never shorter than the train plus 7 m | train + 7 m |
| `signal_spacing` | about one block signal every so many metres | `320` |
| `demand` | how busy the line is: `1.0` is normal, `1.5` is the rush hour | `1.0` |
| `theme` | a label such as `"paris"`; the game does not use it, extensions can read `game.line.theme` | `"generic"` |
| `sources` | list of the web pages the numbers come from | - |

`long_name`, `description`, `country`, `era`, `sources` and `demand` are kept
in `game.line.meta` for extensions.

### `[[stations]]`

One table per station, in the order of the line.

| Key | Meaning | Default |
|---|---|---|
| `name` | the real name, with all its accents | required |
| `distance` | metres from the previous station (middle of platform to middle of platform); `0` for the first one | `0` |
| `popularity` | how many passengers: `1.0` average, `2.0` a big interchange | `1.0` |
| `platform_length`, `dwell`, `min_dwell` | for this station only | from the line |
| `notes` | a sentence about the station (for people who read the file, and for extensions: `station.notes`) | `""` |
| `style` | how this station differs from the others, see below | `{}` |

### `[style]`: how the stations look

The game paints every station itself.  The `[style]` table describes all
stations of the line; the `style` of a single station changes only what is
different there.

| Key | Values | Meaning |
|---|---|---|
| `kind` | `"box"` | flat ceiling (the default) |
| | `"vault"` | one big arch over both tracks |
| | `"columns"` | flat ceiling carried by a row of columns |
| | `"historic"` | low ceiling on riveted steel columns, with wooden booths |
| | `"surface"` | in the open air under a canopy |
| `ceiling_height` | metres above the rails | 4.9 box, 6.3 vault, 5.4 columns, 2.9 historic, 5.1 surface |
| `wall` | colour | the wall behind the track |
| `wall_pattern` | `"panels"`, `"tiles"`, `"bevel_tiles"`, `"stone"`, `"wood"`, `"glass"` | what the wall is made of |
| `ceiling`, `floor`, `column`, `trim` | colours | ceiling, platform floor, columns, edges and frames |
| `floor_stripe` | colour | a stripe of another colour in the platform floor |
| `column_trim` | colour | capitals of the columns (`historic`) |
| `wood` | colour | the wooden booths (`historic`) |
| `accent` | colour | a coloured strip along the top and the foot of the wall |
| `sign` | `"band"` | the station name in a coloured band along the wall (the default) |
| | `"tablet"` | dark capitals on a framed white tablet (Budapest M1) |
| | `"paris"` | white capitals on a blue enamel plaque |
| | `"plate"` | white letters on a small dark plate |
| `band`, `band_text` | colours | the band and its lettering; `band = ""` for no band |
| `posters` | `true` / `false` | adverts on the wall (default `true`) |
| `poster_frame` | colour | the frames of the adverts |
| `mural` | `"geometric"`, `"photo"`, `"niches"` | instead of adverts: a long abstract picture, a montage of blue and yellow photographs, or niches with exhibits |
| `seat` | colour | seats along the wall; none if left out |
| `tunnel` | colour | the tunnel walls |
| `tunnel_height` | metres above the rails | height of the tunnel (default 4.9) |
| `power` | `"third_rail"`, `"guide_bar"`, `"overhead"` | how the train gets its current |
| `header` | `"soil"`, `"street"` | what is above the tunnel: earth, or a street just above the ceiling |

Long names are written on two lines on a plaque ("CHARLES DE GAULLE –" /
"ÉTOILE").  Keys the painter does not know are ignored, so a file can carry
notes for later.

### `[sounds]`

| Key | Values | Default |
|---|---|---|
| `door_signal` | `"beeps"`, `"buzzer"`, `"tone"` - what is heard while the doors close | `"beeps"` |
| `motor` | `"inverter"` (the singing of modern drives), `"dc"` (the growl of old motors) | `"inverter"` |
| `wheels` | `"steel"` (with the click of rail joints), `"rubber"` (a hum) | `"steel"` |

### `[announcements]`

The texts that are said on the train, in the language of the line.  All of
them are optional.

| Key | When it is said |
|---|---|
| `language` | not a text: `"hu"`, `"fr"` ... (Hungarian gets its articles from it, see below) |
| `welcome` | at the start of the trip |
| `next` | 250 m before a station |
| `next_terminus` | ... before the last station (falls back to `next`) |
| `arrived` | when the doors open |
| `terminus` | when the doors open at the last station |
| `doors_closing` | when the driver closes the doors |
| `stand_clear` | when somebody holds the doors open |

Inside a text these words in braces are replaced:

| Placeholder | Becomes |
|---|---|
| `{station}` | the name of the station |
| `{direction}` | the name of the last station of the trip |
| `{line}` | the short name of the line |
| `{the_station}`, `{the_direction}` | the name with its article where the language needs one: "a Deák Ferenc tér", "az Astoria" |
| `{The_station}`, `{The_direction}` | the same with a capital letter: "Az Astoria" |

The announcements are made by the small built-in extension
[`announcements.py`](../src/metrosim/extensions/announcements.py).  You can add
keys of your own and use them in an extension with
`game.announce(game.line.announcement("my_key", station))`.  How to add a
recorded voice is explained in [assets.md](assets.md#announcements).

### `[[restrictions]]`: slower stretches

A stretch can be given in two ways:

```toml
[[restrictions]]
between = ["Vörösmarty tér", "Deák Ferenc tér"]   # all the way between two stations
limit = 30
note = "sharp curves under the city centre"

[[restrictions]]
at = "Bastille"      # around the middle of the platform of one station
from = -150          # 150 m before it ...
to = 110             # ... to 110 m after it
limit = 20
```

`limit` is in km/h.  `from` and `to` are metres measured in the direction the
file is written in; negative means "before the station".  When the line is
driven the other way the game mirrors them.  Without `from` and `to` the
stretch is just the platform.  The `note` is only for people who read the file.

### `[[scenery]]`: daylight

Everything is a tunnel unless a `[[scenery]]` entry says otherwise.  It is
placed exactly like a restriction and has a `kind`:

| `kind` | Looks like |
|---|---|
| `"surface"` | open air: sky, houses and trees behind a fence |
| `"bridge"` | a bridge over a river |

A station inside a `surface` stretch should have `kind = "surface"` in its
style, otherwise it looks like a tunnel station with a sky on both sides.

## Trains

The trains are described in
[`src/metrosim/data/trains.toml`](../src/metrosim/data/trains.toml).  A line
names one of them (`train = "mp89"`), or brings its own:

```toml
[train]
id = "toy_train"
name = "Toy train"
cars = 3
car_length = 16.0
max_acceleration = 1.1

[train.style]
shape = "modern"
body = "#D8343A"
stripe = "#FFFFFF"
```

| Key | Meaning | Default |
|---|---|---|
| `name` | the name of the type | required |
| `cars`, `car_length` | number of cars and the length of one in metres | 5, 18.0 |
| `cab_length` | the driver's cab at each end, metres (no doors there) | 2.4 |
| `doors_per_car` | doors on one side of one car | 4 |
| `capacity` | passengers when full | 800 |
| `max_speed_kmh` | top speed | 80 |
| `max_acceleration` | at full power, m/s² | 1.2 |
| `max_brake` | at full service brake, m/s² | 1.3 |
| `emergency_brake` | m/s² | 2.0 |
| `base_speed_kmh` | above this speed the pull gets weaker | 36 |
| `jerk` | how fast the force follows the lever, m/s³ | 1.1 |
| `comfort_acceleration`, `comfort_brake` | passengers complain above these, m/s² | 1.05, 1.1 |
| `rolling_resistance`, `drag` | what slows a coasting train down | 0.025, 0.00006 |
| `traction_notches`, `brake_notches` | steps of the lever on the keyboard | 4, 5 |

And in the `style` table of a train:

| Key | Meaning |
|---|---|
| `shape` | `"modern"` (flat sides, rounded front) or `"low"` (small historic stock) |
| `height`, `floor_height` | metres above the rails: the roof, and the floor - which is also the height of the platforms |
| `body`, `roof`, `skirt`, `door`, `front` | colours |
| `window`, `interior` | the glass, and what is seen through it |
| `window_band` | a dark band along the windows |
| `stripe` | a coloured line along the side |
| `tyres` | `true` for rubber tyres: bigger wheels and guide wheels |

## What the game works out by itself

A line file is short because the game computes the rest.

- **Positions.**  The first platform begins 80 m after the start of the track;
  every following station is `distance` metres further on.  The train stops
  with its front 1.5 m before the far end of the platform.
- **Platforms** are never shorter than the train plus 7 m.  Two platforms must
  be at least 40 m apart - otherwise the file is refused.
- **Signals.**  An exit signal stands 5 m after every platform, and block
  signals are spread evenly over the stretch to the next station, about one
  every `signal_spacing` metres.  They are green unless a scenario changes them.
- **The timetable.**  Nobody writes it.  A simulated careful driver (the same
  one as the autopilot, F9) drives every stretch once; the timetable allows 12 %
  more than that, rounded up to five seconds, plus the `dwell` at every
  station.  The first departure is 35 seconds after the start.  This is why
  every line - yours too - has a timetable that can be kept.
- **The other direction.**  `--reverse` turns the list of stations round and
  mirrors every restriction and every piece of scenery.
- **Passengers.**  How many wait on a platform follows from the size of the
  train, the `popularity` of the station and the `demand` of the line.

## Where the numbers come from

The lines are real, the stations are real and in the right order, and the
distances between them are measured.  Not everything else is.  In the data
files every guessed number is marked with `(est.)`.

| | Measured or published | Estimated |
|---|---|---|
| **Station names and order** | all three lines | - |
| **Distances** | measured along the track geometry of OpenStreetMap (accuracy about ±30 m in Budapest, ±10 to 45 m in Paris) | - |
| **Line speed** | 70 km/h in service on the M2 and on Paris line 1 | 50 km/h on the M1 |
| **Speed restrictions** | that there are sharp curves at Bastille and under the centre of Pest | every position, length and limit - the operators do not publish them |
| **Signals** | - | all positions: the game places them evenly |
| **Timetable** | - | computed, see above |
| **Platform lengths, dwell times** | platform lengths roughly | dwell times |
| **Trains** | length, number of cars and doors, top speed, published acceleration | brake rates, jerk, where the pull starts to fall, comfort limits |
| **Looks** | which station has a vault, a flat ceiling, columns or daylight; the famous peculiarities (Louvre – Rivoli, Bastille, the 1896 stations) | every colour, simplified from descriptions and photographs |
| **Announcements** | - | modelled on the real ones (Paris says the name of the station twice), but written from memory, not transcribed |

Sources are listed at the top of each line file (`sources = [...]`).  The
main ones are OpenStreetMap (© OpenStreetMap contributors, ODbL) for the
geometry, Wikipedia in Hungarian and French, urbanrail.net, metros.hu,
villamosok.hu and the vehicle pages of BKV.

Two things were decided on purpose:

- **Paris line 1 is shown as it was around 2000-2008.**  Since 2011-2012 the
  line runs without drivers and has doors on the platforms.  A game about
  driving needs a driver, so the file shows the years of the MP 89 CC trains.
- **No station has platform screen doors**, and all stations are drawn with
  one platform beside the track, in front of the camera - also where the
  real station has an island platform.

If you know a number better than the file does, change it - and remove the
`(est.)`.

## Adding a real line: a checklist

1. **Collect** the station names in order, the distances between them, the
   train (length, cars, doors, top speed) and the line speed.  Write the
   sources into the file.
2. **Measure distances** along the track, not as the crow flies.  In
   OpenStreetMap the route relation of a line contains the track geometry.
3. **Write the file**, starting from a copy of a line that looks similar.
   Mark what you had to guess with `(est.)`.
4. **Check that it loads**:

   ```bash
   uv run metrosim --list-lines
   ```

5. **Let the computer drive it** and watch for stations that are too close,
   restrictions in strange places and a timetable that feels wrong:

   ```bash
   uv run metrosim --line my_line --autopilot --events off
   ```

6. **Look at every station.**  Without a window:

   ```bash
   uv run metrosim --line my_line --from "Some Station" --screenshot station.png --frames 200
   ```

7. If the line is to ship with the game: put the file into
   `src/metrosim/data/lines`, add it to the tests in
   `tests/unit/test_line_data.py` and `tests/ui/test_rendering.py`, and to the
   tables on this page.

Media for a new line - pictures, sounds, a recorded voice - are a separate
subject: see [assets.md](assets.md).
