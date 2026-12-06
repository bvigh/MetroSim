---
name: create-extension
description: Write a new MetroSim extension - a scenario (a little story such as "hungry cat" or "fire at the station") or a reaction to events (speech bubbles, announcements) - together with its test. Use when asked to add a scenario, a random event, passenger comments, or anything "the game should do when X happens".
---

# Create a MetroSim extension

An extension is **one Python file** that uses only `metrosim.api`.  It is also
teaching material: somebody learning Python will read it.  Write it for them.

Reference while working (read what you need, do not guess the API):

- `docs/api-reference.md` - every event, every `game` method, actor kinds,
  effects, sounds, buttons.
- `docs/extension-guide.md` - the style to imitate.
- `src/metrosim/extensions/` - complete examples.  Closest match by type:

  | The new one is like ... | Read |
  |---|---|
  | comments, announcements (handlers only) | `passenger_chatter.py`, `announcements.py` |
  | walk somewhere and do something | `hungry_cat.py`, `fire_at_station.py` |
  | stop the train at a place | `tunnel_emergency.py`, `stopped_train.py` |
  | a question with a time limit | `police_chase.py` |
  | a condition while driving | `bomb_on_train.py` |

## 1. Decide where it lives

| It is ... | File | Test |
|---|---|---|
| the player's own | `extensions/<name>.py` | `extensions/tests/test_<name>.py` |
| to ship with the game | `src/metrosim/extensions/<name>.py` | `tests/extensions/test_<name>.py` |
| an example for the guide | `docs/examples/<name>.py` (and quote it in the guide) | `tests/docs/test_examples.py` |

Start from `extensions/_template.py`.

## 2. Design it in five sentences first

Write down, before any code:

1. **When does it begin?**  `trigger = "station"` (doors just opened),
   `"departure"` (door signal before leaving), `"tunnel"` (under way) or
   `"manual"`.  Add `can_start(self, game)` if it needs more (enough stations
   left, a long enough stretch).
2. **What does the player see and hear** at the start?  A radio message, an
   actor, an objective with an arrow.
3. **What must the player do**, with which controls?
4. **How does it end well, and how badly?**  Points for each
   (`self.succeed(points, text)`, `self.fail(points, text)`).
5. **What if the player does nothing?**  Every scenario needs a way out: a
   timer (`game.after`), a countdown, or failing at the next station.

Keep the points in the range the built-in ones use (30 to 150).

## 3. Write it

```python
"""Scenario: one line that says what happens.

A paragraph for the reader: what is new in this file compared with the
simpler examples.
"""

from metrosim.api import Scenario


class IceCreamVan(Scenario):
    title = "Ice cream van"
    description = "One sentence for the F2 list."
    trigger = "station"

    def start(self, game): ...
```

Rules that keep extensions friendly:

- **Every callback gets `game` first**: `handler(game, event)`, timers
  `f(game)`, `on_choice(game, answer)`, `then=f(game)`.
- Use the `game` object only.  Never `game.sim....`, never import from
  `metrosim.core` or `metrosim.ui`.
- State belongs in `self.something`, set in `start`.
- React with `on_<event name>(self, game, event)` methods; they are only
  called while the scenario runs.
- Do not clean up by hand: actors, dialogs, timers, holds, signals and the
  objective are removed when the scenario ends.  (`keep=True` on `spawn` if
  something should stay.)
- Tunable numbers are constants at the top of the file, with the unit.
- Comments explain *why*.  No cleverness: no walrus, no nested
  comprehensions, no decorators except `@on`.
- Texts are short, friendly and a little silly.  The radio speaks in the
  voice of the control centre; passengers speak in bubbles (`actor.say`,
  `game.say`).
- Positions: `game.station.random_x(game.random)`, `game.train.position`,
  `game.driver.x`.  `game.spawn(kind)` without `x` picks a visible spot on the
  platform.
- New actor kinds are drawn as a sign with their label unless there is a
  picture `assets/sprites/<kind>.png` - see the `add-media` skill.

## 4. Test it

Every scenario gets at least: the good ending, the bad ending, and "the
player does nothing".

```python
from pathlib import Path

from metrosim.testing import Playtest

EXTENSION = Path(__file__).parent.parent / "ice_cream_van.py"


def test_the_good_ending():
    play = Playtest(extensions=[EXTENSION])
    play.drive_to_next_station()
    scenario = play.start_scenario("ice_cream_van")
    before = play.game.score.total
    play.leave_cab()
    play.walk_to(scenario.van)
    play.press("action")
    play.enter_cab()
    assert scenario.outcome == "success"
    assert play.game.score.total == before + 80
```

For a built-in extension import the module instead:
`Playtest(modules=[ice_cream_van])`.

Things that trip tests up:

- `play.said` (the speech bubbles) is only updated when time passes -
  `play.step()`, `play.run()`, `play.press()`.  After a bare
  `play.game.emit(...)` call `play.step()` before looking at it.
  `play.events` and `play.messages` are always up to date.
- The last score entry is often the stop rating; look for
  `entry.category == "scenario"`.
- `play.answer(2)` answers the open dialog; `play.hold_action(seconds)` holds
  the action button.
- A tunnel scenario needs a train at speed between two stations:
  `play.drive_to_next_station()` and then
  `play.drive_until(lambda: play.game.train.speed_kmh > 40)`.

Run:

```bash
uv run pytest path/to/test_<name>.py -q
```

## 5. Look at it

```bash
uv run metrosim --line budapest_m1 --scenario <name> --autopilot --screenshot shot.png --frames 900
```

Open `shot.png` (see the `check-visuals` skill).  Check that the actor is
where the player can see it, the objective text fits, and nothing overlaps
the cab.  The autopilot does not solve scenarios - it only gets the train to
the right moment.

## 6. Finish

- `uv run ruff check . && uv run ruff format .`
- `uv run pytest` (a chaos-level soak test runs all built-in scenarios
  together; a new built-in one is included automatically).
- A built-in extension: add it to the scenario table in `README.md`, to the
  "closest match" table above if it shows something new, and mention it in
  `docs/api-reference.md` only if it needed a new API method - in which case
  that method needs its own unit test and a line in the reference.
- Commit: `feat(extensions): add the ice cream van scenario`.
