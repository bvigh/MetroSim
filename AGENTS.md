# Working on MetroSim

For people and for coding assistants.  Read this before changing anything;
it is short on purpose.

MetroSim is a 2D metro driving simulator in Python (pygame-ce).  Two things
matter more than anything else:

1. **The extension API is teaching material.**  People learn Python by
   writing extensions.  Whatever they see - the API, the built-in extensions,
   the error messages, the documentation - must be simple, friendly and true.
2. **Everything is tested without a window.**  If it cannot be tested
   headless, it is designed wrongly.

## Commands

```bash
uv sync --extra dev          # once
uv run metrosim              # play (opens a window)
uv run pytest                # all tests, about a minute; no window, no sound
uv run pytest -m "not slow"  # without the tests that drive whole lines
uv run ruff check .          # lint
uv run ruff format .         # format
```

Look at the game without a window (this is how to check anything visual):

```bash
uv run metrosim --line budapest_m1 --autopilot --events off --screenshot shot.png --frames 600
```

Never start the game with a real window from an automated session - set
`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy` or use `--screenshot`.

## Map

| Path | What | Rule |
|---|---|---|
| `src/metrosim/core` | simulation: train physics, doors, passengers, signals, timetable, scoring rules, autopilot | pure Python - **never imports pygame** |
| `src/metrosim/api` | `Game`, `Scenario`, `on`, `Director`, the loader | the public face - no pygame either; every change needs the docs |
| `src/metrosim/extensions` | the built-in scenarios and reactions | use **only** the public API, exactly like a learner's file would |
| `src/metrosim/testing.py` | `Playtest`, `make_line` | part of the public API |
| `src/metrosim/ui` | scenes, the painted world, HUD, driver's desk, menus | reads the simulation, changes it only through `sim.press()` and the lever |
| `src/metrosim/input` | key and joystick bindings (`bindings.py` has no pygame) | |
| `src/metrosim/audio` | synthesised sounds and the engine that plays them | listens to events only |
| `src/metrosim/data` | line files, trains, shipped media | every guess is marked `(est.)`; media need credits |
| `src/metrosim/session.py` | `create_game()`: the one place that builds a game | the window, the CLI and the tests all use it |
| `tests/unit`, `tests/extensions`, `tests/ui`, `tests/integration`, `tests/docs` | see [Tests](#tests) | |
| `docs` | guide, reference, lines, assets; `docs/examples` are quoted by the guide | kept true by `tests/docs` |
| `extensions` | the player's own extensions (`_template.py` is the starting point) | |
| `tools` | helper scripts | |

How the parts talk: the simulation (`core/sim.py`) emits **events**
("doors_opened", "train_stopped" ...).  The rules, the sound, the HUD and all
extensions only listen.  An extension changes the world through the `game`
object, never by reaching into `game.sim`.

## Conventions

**The callback rule.**  Every function the game calls gets `game` first:
`handler(game, event)`, a timer `f(game)`, `on_choice(game, answer)`.  No
exceptions - it is what makes the API predictable for learners.

**Extensions must never crash the game.**  Anything an extension raises is
caught, shown as a red note with file and line, and listed under F3.  Keep it
that way when adding entry points into extension code.

**Clean up for the author.**  What a scenario creates (actors, dialogs,
timers, holds, changed signals) is removed when it ends.  A new API method
that creates something must register it for that.

**Write for readers who are learning.**
- Plain names, short functions, a docstring that says *why*.
- In `api`, `extensions`, `testing.py` and `docs/examples`: no decorators
  beyond `@on`, no metaclass tricks, no `*args` puzzles, no walrus, no
  comprehension inside a comprehension.
- Error messages say what is wrong *and* what to do.
- Type hints in the package; none are required in extensions.
- British spelling in code and docs (`colour`), plain hyphens instead of
  long dashes in docs.

**Numbers live at the top.**  Tunable values are constants at the top of
their module (`core/rules.py` is the model), with the unit in a comment.

**Units.**  Metres, seconds, m/s inside; km/h only at the edges (`_kmh` in
the name).  Positions grow in the direction of travel; a reversed line is a
mirrored line, never a negative speed.

**Dependencies.**  pygame-ce and numpy, nothing else at run time.  Do not
add one without asking the owner.

## Tests

Every change comes with a test; a bug fix starts with a test that fails.

| Where | What | How |
|---|---|---|
| `tests/unit` | core, api, bindings, CLI, tools | plain pytest, `make_line()` for a small line |
| `tests/extensions` | one file per built-in extension | `Playtest`: a robot player that drives, presses and walks |
| `tests/ui` | rendering, scenes, input | marked `ui`; pygame with dummy drivers; assert on colours and state, never on exact pixels of text |
| `tests/integration` | whole trips through the real game | marked `slow` |
| `tests/docs` | the documentation | see below |
| `docs/examples/tests` | the tests the guide teaches | run with the rest |

`tests/docs` fails when the documentation stops being true: an event or a
`Game` method that is missing from `docs/api-reference.md`, an example in the
guide that differs from the file in `docs/examples`, a broken link, a command
line option that the README does not mention, a media file without credits.
**When you change the API, change `docs/api-reference.md` in the same commit.**

In a test a mistake inside an extension is *not* swallowed (`Playtest` loads
strictly), so tests of extensions fail loudly.

## Data and media

- Line files: real names with their accents, distances measured along the
  track, sources listed, every estimate marked `(est.)`.  Format and
  checklist: [docs/lines.md](docs/lines.md).
- The game ships **no third-party media**.  Pictures are drawn and sounds
  synthesised in code.  Anything added to `src/metrosim/data/assets` must be
  listed in its `CREDITS.md` with author, source and licence
  ([docs/assets.md](docs/assets.md#licences-what-may-go-into-the-repository)).
- `./assets` and `./voices` are the player's and are ignored by git.
- No logos or trademarks of BKK, BKV, RATP or anyone else; no real recorded
  announcements.
- **Ask the owner before downloading anything** (media, fonts, voices, new
  packages) and before anything that costs money.  Say what, from where and
  how big.

## Git

- Branches: `feat/...`, `fix/...`, `docs/...`.  `main` is the default branch.
- Commit messages: `type(scope): what changed` (`feat`, `fix`, `docs`,
  `test`, `refactor`, `chore`), then a body that says why.
- Run `uv run ruff check .`, `uv run ruff format --check .` and
  `uv run pytest` before committing.
- Commit locally as you go; **push and open pull requests only when asked.**

## Recipes

Step-by-step instructions for the common jobs are in
[`.claude/skills`](.claude/skills):

| Skill | For |
|---|---|
| [`create-extension`](.claude/skills/create-extension/SKILL.md) | a new scenario or reaction, with its test |
| [`add-metro-line`](.claude/skills/add-metro-line/SKILL.md) | a new line file from real data |
| [`check-visuals`](.claude/skills/check-visuals/SKILL.md) | looking at the game without a window |
| [`add-media`](.claude/skills/add-media/SKILL.md) | pictures, sounds and voices, with their licences |

## Things that are easy to get wrong

- `stop_error` is negative when the train stopped *short* of the mark.
- `game.ask_button(button, text, ...)`: the button comes first.
- A drive begins with the doors **closed** at the first station.
- Scenario triggers: `station` (doors just opened), `departure` (doors
  closing), `tunnel` (under way, 20-40 % of the stretch), `manual` (only F2 or
  `--scenario`).  After one scenario no other starts before the doors have
  opened at the next station.
- Effects are not removed when a scenario ends - they play out.
- `Playtest.said` (speech bubbles) is only updated when time passes -
  `step()`, `run()`, `press()`; after a bare `game.emit(...)` call
  `play.step()` first.
- pygame: never force `pygame.SCALED` on the dummy video driver; open the
  mixer through `audio.engine.open_mixer()` so the sample rate fits the
  synthesiser.
- The extension loader skips files that begin with `_` and does not look
  into sub-folders.
