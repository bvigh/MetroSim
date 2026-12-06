---
name: add-metro-line
description: Add a new metro line to MetroSim from real-world data (stations, distances, train, station looks, announcements), or correct the data of an existing line. Use when asked for a new city or line, a new train type, or to make a station look more like the real one.
---

# Add a metro line

A line is one TOML file.  The format is described in `docs/lines.md` - read
its sections "The line file" and "What the game works out by itself" before
starting.  The three shipped files in `src/metrosim/data/lines/` are the
models; start from a copy of the most similar one.

**Honesty is the rule of this job.**  Every number that is not from a source
is marked `(est.)` in a comment, and the sources are listed in the file.

## 1. Research

Collect, with the page each fact comes from:

| Needed | Good sources | Notes |
|---|---|---|
| stations in order, exact spelling | Wikipedia in the local language, the operator | keep all accents: "Hősök tere", "Champs-Élysées – Clemenceau" |
| distance between neighbours | OpenStreetMap route relation of the line | measure **along the track**, not as the crow flies; platform centre to platform centre |
| train: length, cars, doors per car, top speed, acceleration | the operator's data sheet, Wikipedia | brake rates are rarely published - estimate |
| line speed, known slow stretches | enthusiast sites, Wikipedia | positions of restrictions are almost never published - estimate and say so |
| platform length | Wikipedia | must be at least train length + 7 m (the game enforces it) |
| what each station looks like | photographs (as reference only), descriptions | vault / flat ceiling / columns / open air; wall material and colour; how the name is written |
| announcements | - | write them in the language of the line; do not copy recordings |
| which era | - | if the line is driverless today, pick the years when it had drivers (Paris line 1 is shown as in 2000-2008) |

Reading web pages is fine.  **Downloading files (photographs, sounds, data
dumps) needs the owner's go-ahead** - say what, from where and how big.
Never put anything about the owner or this project into a request to an
outside service.

Measuring distances from OpenStreetMap: the route relation (one per
direction) lists the track ways in order; add up the lengths of the way
segments between the points nearest to two neighbouring stops.  Average both
directions.  Write the accuracy you believe into the header comment.

## 2. The train

If the train is not in `src/metrosim/data/trains.toml`, add a table there
(shipped lines) or a `[train]` table in the line file (private lines).  Copy
the comment style: what is published, what is `(est.)`.  Physics values that
give a pleasant drive: `max_acceleration` 1.0-1.3, `max_brake` 1.2-1.4,
`emergency_brake` 1.6-2.0, `jerk` about 1.

## 3. The file

`src/metrosim/data/lines/<city>_<line>.toml` (shipped) or `lines/<id>.toml`
(private).  The file name is the id.

- Header comment: what the line is, where the distances come from and how
  accurate they are, what is estimated.
- `[style]` for what most stations share; `style = { ... }` per station only
  for what differs.  Use the vocabulary in `docs/lines.md` - unknown keys are
  ignored silently, so check the spelling against the table.
- `notes = "..."` on a station for the one thing worth knowing about it.
- `[[restrictions]]` with a `note` that ends in `(est.)` when guessed.
- `[[scenery]]` for stretches in daylight; a station inside one gets
  `kind = "surface"`.
- `[announcements]` with `language`; Hungarian gets its articles through
  `{the_station}` / `{The_station}`.

## 4. Check the data

```bash
uv run metrosim --list-lines
```

shows the line, or "cannot be used" with the reason (stations too close,
unknown train, a TOML mistake).  Then compare the totals with reality:

```bash
uv run python -c "
from metrosim.core.line import load_line
from metrosim.core.schedule import build_timetable
line = load_line('<id>')
print(line, build_timetable(line))"
```

The length should match the published length of the line within a few
percent; the timetable is usually a little longer than the real one.

## 5. Look at every station

Pictures without a window (see the `check-visuals` skill):

```bash
uv run metrosim --line <id> --from "<station>" --events off --screenshot shot.png --frames 200
```

Go through the stations one by one, in both directions for the termini.
Look for: name plaques that collide with posters, a ceiling that cuts through
the train, colours that make the name unreadable, daylight stretches that
begin or end inside a platform.

Then let the computer drive the whole line and make sure it arrives with
(nearly) all the points - if it cannot keep the timetable, a restriction or a
distance is wrong.  Do the same with `reverse=True`:

```bash
uv run python -c "
from metrosim.testing import Playtest
play = Playtest('<id>')
play.drive_until(lambda: play.sim.finished, timeout=6000)
print(play.game.score.total, 'of', play.game.score.possible, 'points')"
```

## 6. Tests (shipped lines)

- `tests/unit/test_line_data.py`: add a class like `TestParis` - number of
  stations, first and last name, total length within a tolerance, the train,
  the restrictions in both directions, the scenery, a few station styles.
- `tests/ui/test_rendering.py`: add the id to `LINES` so every station is
  painted in the tests.
- `tests/unit/test_audio.py`: the door signal of the line, if it is new.
- `tests/integration`: the whole-trip test picks the line up by itself.

## 7. Documentation

- `docs/lines.md`: the table "The lines that come with the game" and, if
  something new was decided (an era, a simplification), "Where the numbers
  come from".
- `README.md`: the table under "The lines".
- `tools/voice_announcements.py`: add the language to `VOICES` if it is new,
  and the voice with its licence to `docs/assets.md`.

`tests/docs` checks that the tables mention every shipped line.

## 8. Finish

`uv run ruff check . && uv run pytest`, then commit:
`feat(data): add <city> line <name> with the <train> train`.

In the summary for the owner, list plainly what is measured, what is
estimated, and anything about the real line that the game cannot show.
