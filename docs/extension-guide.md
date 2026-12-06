# Writing extensions for MetroSim

*A guide in nine short lessons - written so that it can also be used to
practise (or teach) Python.*

An **extension** is a Python file that adds something to the game: a passenger
who comments on your driving, a cat that blocks the departure, a quiz from the
control centre.  The scenarios that come with the game (the fire, the bomb, the
police chase ...) are extensions too, written with exactly the tools described
here.

You need to know a little Python: variables, `if`, lists and how to write a
function.  Everything else - decorators, classes, callbacks, tests - is
explained when it first appears.

| Lesson | You build | You learn (game) | You practise (Python) |
|---|---|---|---|
| [1](#lesson-1---hello-passengers) | passengers who greet every station | events, `@on`, `game.say` | functions, f-strings, decorators |
| [2](#lesson-2---events-carry-information) | critics who rate your stops | event data, randomness | `if`/`elif`, lists, `global` |
| [3](#lesson-3---things-that-happen-later) | a daydreaming driver | `setup`, timers | passing functions around |
| [4](#lesson-4---your-first-scenario) | a lost teddy bear | scenarios, actors, objectives | classes, `self`, methods |
| [5](#lesson-5---asking-the-player) | a pop quiz | dialogs, `can_start` | list comprehensions, callbacks |
| [6](#lesson-6---changing-the-rules) | a wedding cake on board | class settings, ending a story | class attributes, small helpers |
| [7](#lesson-7---testing-your-extension) | a robot that plays your scenario | `Playtest` | `assert`, pytest |
| [8](#lesson-8---your-own-pictures-and-sounds) | a picture for the teddy | asset folders | files and folders |
| [9](#lesson-9---where-to-go-from-here) | your own idea | the examples of the game | reading other people's code |

All the example files of this guide are in [`docs/examples`](examples) - and
they are tested, so they really work.  The complete list of everything an
extension can use is in the [API reference](api-reference.md).

---

## Before you start

**1. Start the game from the project folder**

```bash
uv run metrosim
```

**2. Know where extensions live.**  Every `.py` file in the folder
`extensions` (next to where you start the game) is loaded when a drive
starts.  The folder already contains a [`_template.py`](../extensions/_template.py)
to copy from; files whose name starts with an underscore are *not* loaded.

**3. Learn four keys.**  They are made for people who write extensions:

| Key | What it does |
|---|---|
| **F5** | reads all extension files again - no need to restart the game after a change |
| **F2** | a list of all scenarios: pick one and it starts as soon as the moment fits |
| **F3** | an overlay that shows what is going on inside the game, your `game.log()` lines and your mistakes |
| **F9** | the computer drives, so you can watch what your extension does |

**4. Do not be afraid of mistakes.**  A mistake in an extension never crashes
the game.  A red box names the file and the line, the full error message is
printed in the terminal (and shown with F3), and all other extensions keep
working.  Fix the line, press F5, try again.

Two commands that save time:

```bash
uv run metrosim --list-scenarios
```

```bash
uv run metrosim --line budapest_m1 --scenario lost_teddy --events off
```

The first one lists every extension the game found (and says so if one could
not be loaded).  The second one starts a drive in which the scenario
`lost_teddy` begins at its first opportunity and no other random scenario
gets in the way.

---

## Lesson 1 - Hello, passengers

Create the file `extensions/hello_passengers.py`:

```python
"""My first extension: the passengers greet every station."""

from metrosim.api import on


@on("doors_opened")
def greet(game, event):
    game.say(f"Hello, {event.station.name}!")
```

Start a drive, open the doors (**O**) - and a passenger greets the station.

What is going on here?

* `from metrosim.api import on` fetches the tool we need.  Everything for
  extensions is imported from `metrosim.api`.
* `def greet(game, event):` is an ordinary function.  The name is up to you.
* The line above it, `@on("doors_opened")`, is a **decorator**: a note stuck
  onto the function that says *"call this whenever the doors have opened"*.
  Things that happen in the game are called **events**, and a function that
  reacts to one is an **event handler**.
* The game calls your function with two arguments: `game` - your remote
  control for the whole game - and `event`, which describes what happened.
* `game.say(...)` shows a speech bubble.  You did not say *who* speaks, so
  the game picks a passenger.
* `f"Hello, {event.station.name}!"` is an **f-string**: the part in curly
  brackets is replaced by its value.

> **Your turn**
> 1. Change the text and press **F5** in the game.  The next station is
>    greeted with your words.
> 2. Let the *driver* say it: `game.say("...", who=game.driver)`.
> 3. Make it a thought or a shout: add `style="thought"` or `style="shout"`.
> 4. Write a second function that reacts to `"horn"` (key **H**).
> 5. Make a mistake on purpose - for example `game.sy("Hello")` - and see
>    what the game tells you.

---

## Lesson 2 - Events carry information

Every event brings its own data.  `doors_opened`, for example, knows how far
from the stop marker the train came to rest.  File `extensions/stop_critics.py`:

```python
"""Passengers who rate every stop - and keep count of the bad ones."""

from metrosim.api import on

PRAISE = ["Like a feather!", "Ten out of ten.", "Are you a robot?"]
GRUMBLES = ["I've seen better.", "My grandma stops closer.", "Where is my door?"]

sloppy_stops = 0


@on("game_started")
def start_counting(game, event):
    global sloppy_stops
    sloppy_stops = 0


@on("doors_opened")
def rate_the_stop(game, event):
    global sloppy_stops
    if not event.first_time or event.station.index == 0:
        return  # the doors opened again, or the trip has only just begun
    metres = abs(event.stop_error)
    if metres < 1.0:
        game.say(game.random.choice(PRAISE))
    elif metres > 3.0:
        sloppy_stops += 1
        game.say(f"{game.random.choice(GRUMBLES)} That's number {sloppy_stops}!")


@on("run_finished")
def final_verdict(game, event):
    if sloppy_stops == 0:
        game.radio("Not one sloppy stop. We are impressed!", speaker="Passengers")
    else:
        game.radio(f"{sloppy_stops} sloppy stop(s). Practise!", speaker="Passengers")
```

New things:

* **Event data** is read with a dot: `event.stop_error` is the distance from
  the stop marker in metres (negative: too early, positive: too far),
  `event.first_time` is `False` if the doors are opened a second time at the
  same station.  The [API reference](api-reference.md#events) lists the data
  of every event.
* `abs(...)` turns `-4.2` into `4.2` - we only care how far off we were.
* `game.random.choice(PRAISE)` picks one entry of a list.  Use `game.random`
  rather than Python's own `random` module: the game can then repeat a run
  exactly, which matters for tests (lesson 7).
* `sloppy_stops` is a variable *outside* the functions, so it survives from
  one call to the next.  A function that wants to *change* such a variable
  has to say so with `global`.  (Scenarios have a tidier place to remember
  things - lesson 4.)
* The handler for `game_started` sets the counter back to zero, so that a
  second drive starts counting afresh.
* `game.radio(...)` shows a message on the radio display in the cab.

> **Your turn**
> 1. Add a third list for "okay" stops between 1 and 3 metres.
> 2. `harsh_braking` is the event for braking too hard.  Let somebody
>    complain - but only sometimes: `if game.chance(0.5):`.
> 3. The event `station_arrived` has `event.delay` in seconds (negative means
>    early).  Let a passenger praise you for arriving less than 5 seconds late.
> 4. Press **F3** while you drive and watch the list "latest events".
>    Which events happen when you sound the horn in a station?

---

## Lesson 3 - Things that happen later

Sometimes you do not want to react to an event but to do something *every
now and then*, or *a little later*.  File `extensions/coffee_break.py`:

```python
"""A driver who dreams of coffee: timers and the setup() function."""

DREAMS = ["I could do with a coffee...", "Only a few more stations.", "Is it lunchtime yet?"]


def setup(game):
    # Called once when the extension is loaded.
    game.every(90, daydream)


def daydream(game):
    if game.train.is_moving and game.chance(0.5):
        game.say(game.random.choice(DREAMS), who=game.driver, style="thought")
```

New things:

* A function called **`setup`** is special: the game calls it once, right
  after loading the file.  It is the place to start timers.
* `game.every(90, daydream)` means: *call the function `daydream` every 90
  seconds*.  Look closely: it says `daydream`, not `daydream()`.  Without
  the brackets you hand over the function itself, to be called later.  A
  function that is handed over like this is called a **callback**.
* `game.after(5, something)` is its little brother: once, 5 seconds from now.
* Both give you back a timer; `timer.cancel()` stops it.
* `game.train.is_moving` is one of many things you can look at:
  `game.train.speed_kmh`, `game.doors.is_open`, `game.station`,
  `game.next_station`, `game.passengers.onboard` ...
* Seconds here are *game* seconds: timers stand still while the game is paused.

> **Your turn**
> 1. Shorten the 90 seconds to 10 while you experiment.
> 2. Let the driver dream of something different when the train is fuller
>    than 100 passengers (`game.train.passengers`).
> 3. Use `game.log("speed", game.train.speed_kmh)` inside `daydream` and
>    find the lines in the terminal and in the F3 overlay.  `game.log` works
>    like `print` and is the best way to find out why something does not do
>    what you expect.

---

## Lesson 4 - Your first scenario

Event handlers are good for one-liners.  A **scenario** is a little story
with a beginning, a middle and an end - and with points.  The game's
*director* decides when a story starts; you decide what happens.

File `extensions/lost_teddy.py`:

```python
"""Scenario: somebody left a teddy bear on the platform."""

from metrosim.api import Scenario


class LostTeddy(Scenario):
    title = "Lost teddy"
    description = "A teddy bear sits alone on the platform. Bring it to the cab."
    trigger = "station"  # start when the doors have opened at a station

    def start(self, game):
        self.teddy = game.spawn("teddy", label="Teddy")
        self.picked_up = False
        game.hold_train("teddy")  # the train waits until this is sorted out
        game.radio("A child has lost a teddy bear at your station. Please bring it along!")
        game.objective("Leave the cab and pick up the teddy", target=self.teddy)

    def on_driver_action(self, game, event):
        """The player pressed the action button."""
        if self.picked_up:
            return
        if event.target is not self.teddy:
            game.say("I have to get closer.", who=game.driver, style="thought")
            return
        self.picked_up = True
        self.teddy.remove()
        game.driver.give("teddy")
        game.sound("click")
        game.objective("Take the teddy back to the cab")

    def on_driver_entered_cab(self, game, event):
        if self.picked_up:
            game.sound("cheer")
            self.succeed(80, "The teddy rides in the cab. Its owner will be so happy!")
```

![The lost teddy scenario](images/guide-lost-teddy.png)

Try it: start a drive, stop at a station and choose "Lost teddy" with **F2**
(or use the command from "Before you start").  Leave the cab with **E**,
walk with the arrow keys, pick the teddy up with **Space**, walk back and
press **E** again.

New things:

* `class LostTeddy(Scenario):` makes a new **class** that *inherits* from
  `Scenario`.  Think of the class as a form with blanks: `Scenario` already
  knows how a story is started, scored and tidied up; you only fill in what
  is special about yours.
* `title`, `description` and `trigger` are **class attributes** - settings
  of the scenario.  `trigger = "station"` means: this story may begin when
  the doors have opened at a station.
* `start(self, game)` is a **method** - a function that belongs to the
  class.  The game calls it once when the story begins.
* `self` is *this particular story*.  `self.teddy = ...` stores the teddy
  in it, so that the other methods can find it again.  This is the tidy
  place to remember things that lesson 2 promised.
* `game.spawn("teddy", label="Teddy")` puts an **actor** into the world and
  returns it.  The game knows how to draw a `"cat"`, a `"fire"`, a
  `"police"` officer and [a few more](api-reference.md#actor-kinds); for
  anything else it puts up a little sign with the label - until you give it
  a picture (lesson 8).
* `game.hold_train("teddy")` keeps the train in the station until the story
  is over.
* `game.objective(...)` tells the player what to do; the `target` gets an
  arrow.
* A method called `on_<event name>` is an event handler that only works
  while the story is running: `on_driver_action` is called when the player
  presses the action button outside the cab.  `event.target` is the actor
  the driver stands next to (or `None`).
* `self.succeed(80, "...")` ends the story, gives 80 points and shows the
  text on the radio.  Its siblings are `self.fail(points, text)` and
  `self.finish(text)` (no points).

**You do not have to tidy up.**  When a scenario ends, the game removes its
actors, its timers, its objective and its hold on the train by itself.

> **Your turn**
> 1. Give more points to quick players: `self.elapsed` is the number of
>    seconds since the story started.  Try `max(20, 100 - int(self.elapsed))`.
> 2. Let the teddy "say" something every 5 seconds until it is picked up
>    (`game.every` and `self.teddy.say(...)`).
> 3. Add a child who is waiting for the teddy: spawn a `"person"` with
>    `size=0.7` twelve metres behind the cab (`x=game.train.position - 12`)
>    and end the story when the driver presses the action button next to
>    the child instead of in the cab.
> 4. What happens if the player never picks the teddy up?  Use
>    `game.after(60, ...)` to end the story with `self.fail(...)` after a minute.

---

## Lesson 5 - Asking the player

File `extensions/pop_quiz.py`:

```python
"""Scenario: the control centre tests how well you know your line."""

from metrosim.api import Scenario


class PopQuiz(Scenario):
    title = "Pop quiz"
    description = "The control centre asks which station comes after the next one."
    trigger = "tunnel"  # start while the train is rolling between two stations

    def can_start(self, game):
        # The question needs a station after the next one.
        return game.stations_left >= 2

    def start(self, game):
        stations = game.line.stations
        self.right = stations[game.next_station.index + 1].name
        wrong = [station.name for station in stations if station.name != self.right]
        answers = game.random.sample(wrong, min(3, len(wrong))) + [self.right]
        game.random.shuffle(answers)
        game.sound("radio")
        game.dialog(
            f"Quick check, driver: which station comes after {game.next_station.name}?",
            answers,
            title="Control centre",
            timeout=12,
            on_choice=self.answered,
            on_timeout=self.too_slow,
        )

    def answered(self, game, answer):
        if answer == self.right:
            self.succeed(60, "Correct! You know your line.")
        else:
            self.fail(10, f"No - it is {self.right}. Study the map!")

    def too_slow(self, game):
        self.finish("Never mind. Keep your eyes on the track.")
```

New things:

* `trigger = "tunnel"`: this story begins while the train rolls between two
  stations.
* **`can_start(self, game)`** is asked before the story begins.  Return
  `False` when the moment is not right - here: when there is no station
  after the next one to ask about.
* `[station.name for station in stations if station.name != self.right]` is
  a **list comprehension**: it builds a new list from an old one, in one
  line.  Read it from the middle: *for every station - if its name is not
  the right answer - take its name*.
* `game.random.sample(wrong, 3)` picks three different entries;
  `game.random.shuffle(answers)` mixes a list.
* `game.dialog(text, answers, ...)` asks a question with up to four answers.
  The player answers with the keys **1** to **4** (or by clicking).
  `on_choice=self.answered` and `on_timeout=self.too_slow` are callbacks
  again - methods this time.  `answered` receives the text of the chosen
  answer.
* Its relative `game.ask_button("call_police", "Call the police!", ...)`
  waits for one particular button of the driver's desk.

> **Your turn**
> 1. Ask a different question: "How many stations are left?"
>    (`game.stations_left`).  Offer three wrong numbers.
> 2. Add `pause=True` to the dialog and feel the difference.
> 3. Shorten the countdown for players who are going faster than 50 km/h.

---

## Lesson 6 - Changing the rules

A scenario can also watch *how* the player drives.  File
`extensions/wedding_cake.py`:

```python
"""Scenario: a passenger with a wedding cake - drive like on eggs."""

from metrosim.api import Scenario


class WeddingCake(Scenario):
    title = "Wedding cake"
    description = "A five-storey cake is on board. No jolts until the next station!"
    trigger = "departure"  # start when the doors are about to close
    pauses_timetable = False  # this story costs no time, so the timetable stays as it is

    #: How many jolts the cake survives.
    WOBBLES = 2

    def start(self, game):
        self.wobbles_left = self.WOBBLES
        self.baker = game.spawn("person", x=game.train.position - 8, lane="train", label="Baker")
        self.baker.say("Careful! This cake took me three days!")
        game.objective("Drive gently to the next station")

    def on_harsh_braking(self, game, event):
        self.wobble(game)

    def on_harsh_acceleration(self, game, event):
        self.wobble(game)

    def wobble(self, game):
        self.wobbles_left -= 1
        if self.wobbles_left > 0:
            self.baker.say("It wobbles! IT WOBBLES!", style="shout")
            return
        game.effect("confetti", self.baker, lane="train", on_train=True, duration=4)
        game.sound("crash")
        self.baker.say("My cake...")
        self.fail(50, "Splat. The wedding will have to do with biscuits.")

    def on_station_arrived(self, game, event):
        self.baker.say("Thank you, driver!")
        self.succeed(90 + 30 * self.wobbles_left, "The cake arrived in one piece.")
```

New things:

* `trigger = "departure"`: this story begins when the door buzzer sounds.
* `pauses_timetable = False`.  Normally the time a story takes is added to
  the timetable, so that nobody is punished for feeding a cat.  This story
  costs no time, so the timetable stays as it is.
* `WOBBLES = 2` is a setting of your own.  Written in capitals at the top
  of the class it is easy to find and to change.  Inside the methods it is
  `self.WOBBLES`.
* `game.spawn(..., lane="train")` puts the actor on the train, so it rides
  along.  The other lanes are `"platform"` (the default) and `"track"`.
* Two event methods call the same helper method, `wobble`.  Writing a thing
  once and calling it twice is better than writing it twice.
* `game.effect("confetti", ...)` shows a visual effect, `game.sound("crash")`
  plays a sound.  ([All effects and sounds](api-reference.md#effects).)

There is more a scenario can do to the world - each of these is shown in one
of the examples that come with the game:

| You want to ... | Use | Shown in |
|---|---|---|
| keep the train in the station | `game.hold_train()` / `game.release_train()` | `hungry_cat.py` |
| switch a signal to red | `game.set_signal()`, `game.next_signal` | `hungry_cat.py`, `stopped_train.py` |
| put up a signal in the tunnel | `game.add_signal()` | `tunnel_emergency.py` |
| run code many times per second | the method `update(self, game, dt)` | `fire_at_station.py` |
| hold a button down | `game.driver.using` | `fire_at_station.py` |
| let an actor walk somewhere | `actor.walk_to(x, speed, then=...)` | `police_chase.py` |
| put a train on the track | `game.spawn("train", solid=True, ...)` | `stopped_train.py` |
| pass stations without stopping | `game.run_express()` | `bomb_on_train.py` |
| mark a speed on the speedometer | `game.speed_marker()` | `bomb_on_train.py` |
| forgive hard braking for a while | `game.score.mute("comfort", seconds)` | `tunnel_emergency.py` |

They are in [`src/metrosim/extensions`](../src/metrosim/extensions), ordered
from the simplest to the most involved, and written to be read.

> **Your turn**
> 1. Make the cake more robust on lines with a low speed limit:
>    `WOBBLES = 3` if `game.line.speed_limit_kmh` is above 60.
> 2. Passing a red signal should ruin the cake at once.  The event is
>    called `signal_passed_at_danger`.
> 3. Write a scenario "Sleeping passenger": somebody is asleep on the train
>    (`lane="train"`); sound the horn (event `horn`) while standing in a
>    station to wake them - but not in the tunnel, or they miss their stop.

---

## Lesson 7 - Testing your extension

How do you know that your scenario still works after the next change?  You
could play it through by hand every time - or let a robot do it.
`metrosim.testing` has such a robot: `Playtest`.

File `extensions/tests/test_lost_teddy.py`:

```python
"""A test for the lost teddy scenario.  Run it with:  uv run pytest docs/examples"""

from pathlib import Path

from metrosim.testing import Playtest

#: The extension file sits one folder above this test.
EXTENSION = Path(__file__).parent.parent / "lost_teddy.py"


def test_bringing_the_teddy_to_the_cab_gives_points():
    play = Playtest(extensions=[EXTENSION])
    play.drive_to_next_station()
    scenario = play.start_scenario("lost_teddy")
    points_before = play.game.score.total

    play.leave_cab()
    play.walk_to(scenario.teddy)
    play.press("action")
    assert play.game.driver.has("teddy")

    play.enter_cab()
    assert scenario.outcome == "success"
    assert play.game.score.total == points_before + 80


def test_the_train_waits_for_the_teddy():
    play = Playtest(extensions=[EXTENSION])
    play.drive_to_next_station()
    play.start_scenario("lost_teddy")
    assert "teddy" in play.sim.holds
    play.game.director.cancel()
    assert "teddy" not in play.sim.holds, "everything is tidied up when a scenario ends"
```

Run it:

```bash
uv run pytest extensions/tests
```

(The copy in this repository runs with `uv run pytest docs/examples`.)

New things:

* A **test** is a function whose name starts with `test_`.  The tool
  `pytest` finds and runs them.
* `assert something` means *"I claim that this is true"*.  If it is not,
  the test fails and pytest shows what the values really were.
* `Playtest(extensions=[...])` starts a game without a window, on a small
  made-up line with five stations.  `Playtest("budapest_m2", ...)` uses a
  real one.
* The robot can do everything a player can: `drive_to_next_station()`,
  `press("doors_close")`, `leave_cab()`, `walk_to(actor)`, `enter_cab()`,
  `answer("an answer")`, `run(seconds)` ...
* `play.said` (all speech bubbles), `play.messages` (all radio messages)
  and `play.happened("event_name")` tell you what went on.
* In a test a mistake in your extension is *not* swallowed by the game - the
  test fails and shows the error.

The tests of the game's own scenarios are in
[`tests/extensions`](../tests/extensions).  They are good examples of how to
test dialogs, countdowns and failures.

> **Your turn**
> 1. Write a test for the pop quiz: start it with
>    `play.start_scenario("pop_quiz")`, answer with
>    `play.answer(scenario.right)` and check `scenario.outcome`.
> 2. Test the wrong answer as well.  `play.game.score.total` is the score.
> 3. Break `lost_teddy.py` on purpose (give 70 points instead of 80) and
>    read what pytest tells you.

---

## Lesson 8 - Your own pictures and sounds

The game draws everything itself, but any picture and any sound can be
replaced by a file.  Create a folder `assets` next to `extensions`:

```
assets/
    sprites/teddy.png         the picture for actors of kind "teddy"
    sprites/teddy_happy.png   ... while actor.state is "happy"
    sounds/meow.ogg           replaces the built-in sound "meow"
    sounds/quack.ogg          a new sound: game.sound("quack")
```

* Pictures are PNG files with a transparent background.  Draw the figure
  looking to the **right**; the game flips it when the actor faces left.
* A picture is drawn one metre tall, standing on its bottom edge.  Say so
  if it should be taller or smaller: `game.spawn("teddy", height=0.6)`.
* Sounds are `.ogg` or `.wav` files.
* **F5** reads pictures and sounds again, just like your extensions.

This guide comes with a teddy: copy
[`docs/examples/assets`](examples/assets) to `assets` (or start the game with
`--assets docs/examples/assets`) and the sign turns into a bear.

![The teddy with its own picture](images/guide-teddy-picture.png)

More about pictures, sounds and recorded announcements - and about where to
get them - is in [assets.md](assets.md).

> **Your turn**
> 1. Draw your own teddy (any paint program that can save PNG will do).
> 2. Set `self.teddy.state = "happy"` when it is picked up and provide a
>    second picture `teddy_happy.png`.  (For this the teddy must stay
>    visible: let it ride in the cab with
>    `self.teddy.ride_train(1.0)` instead of removing it.)

---

## Lesson 9 - Where to go from here

**Read the examples.**  The eight extensions that come with the game were
written as reading material.  Start with `passenger_chatter.py`, end with
`bomb_on_train.py`.

**Look things up.**  The [API reference](api-reference.md) lists every
event, everything `game` can do, all actors, effects, sounds and buttons.
In an editor such as VS Code, type hints give you the same information
while you type:

```python
from metrosim.api import Event, Game, on


@on("horn")
def answer(game: Game, event: Event):
    game.say("Toot!")
```

**Make your own events.**  `game.emit("cake_arrived", storeys=5)` announces
an event of your own; any other extension can react to it with
`@on("cake_arrived")`.

**Share your extension.**  One file is all somebody else needs: they drop
it into their `extensions` folder.  If you want to publish a whole
collection as a Python package, declare it in your `pyproject.toml` and the
game finds it by itself once it is installed:

```toml
[project.entry-points."metrosim.extensions"]
party_train = "my_package.party_train"
```

**Ideas to try**

* A busker on the platform: the longer the doors stay open, the more
  passengers applaud.
* A ticket inspector who gets on, and passengers who suddenly remember they
  have to get off.
* A football match: three stations in a row are twice as full.
* A ghost station: the lights flicker (`game.effect("flash")`) and nobody
  gets on.
* A birthday: confetti when the hundredth passenger boards
  (`game.passengers.total_carried`).
* A learner driver's exam: an examiner on board takes notes on every jolt
  and reads out the result at the terminus.

---

## Cheat sheet

```python
from metrosim.api import Scenario, on


@on("event_name")  # react to an event
def handler(game, event): ...


def setup(game): ...  # called once when the file is loaded


class MyStory(Scenario):
    title = "My story"
    description = "One sentence."
    trigger = "station"  # "station", "departure", "tunnel", "manual"
    chance = 1.0  # 2.0 = twice as likely as the others
    once = True  # at most once per drive
    pauses_timetable = True  # give the lost time back afterwards

    def can_start(self, game):
        return True

    def start(self, game): ...
    def update(self, game, dt): ...  # many times per second
    def on_doors_closed(self, game, event): ...  # on_<any event name>
    def cleanup(self, game): ...  # always called at the end

    # to end the story: self.succeed(points, text), self.fail(points, text),
    # self.finish(text)
```

| Look | Speak | Act |
|---|---|---|
| `game.train` `.speed_kmh` `.position` `.is_stopped` | `game.say(text, who=None)` | `game.spawn(kind, x=None, lane="platform")` |
| `game.doors` `.is_open` `.is_closed` | `game.radio(text, speaker="Control")` | `game.effect(kind, where)` / `game.shake()` |
| `game.driver` `.in_cab` `.x` `.using` | `game.announce(text)` | `game.sound(name)` |
| `game.station` / `game.next_station` | `game.dialog(text, answers, ...)` | `game.after(seconds, function)` |
| `game.line` `.stations` `.name` `.city` | `game.ask_button(button, text, ...)` | `game.every(seconds, function)` |
| `game.passengers` `.onboard` `.waiting` | `game.objective(text, target=None)` | `game.hold_train(word)` / `release_train(word)` |
| `game.score` `.total` | `game.log(anything)` | `game.set_signal(signal, "red")` |
| `game.time`, `game.random`, `game.chance(0.3)` | | `game.score.add(points, reason)` |
