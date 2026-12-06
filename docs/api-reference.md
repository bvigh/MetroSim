# MetroSim extension API - reference

Everything an extension can use, in one place.  If you are new, start with
the [extension guide](extension-guide.md); come back here to look things up.

```python
from metrosim.api import Scenario, on
```

Contents: [the shape of an extension](#the-shape-of-an-extension) ·
[events](#events) · [the game object](#the-game-object) ·
[scenarios](#scenarios) · [the director](#the-director) ·
[objects](#objects) · [actor kinds](#actor-kinds) · [effects](#effects) ·
[sounds](#sounds) · [buttons](#buttons) · [the score](#the-score) ·
[testing](#testing) · [how extensions are loaded](#how-extensions-are-loaded)

Units: positions and distances are **metres** along the line (the front of
the train is at `game.train.position`), times are **seconds**, speeds have a
`_kmh` in their name when they are km/h and are m/s otherwise.

---

## The shape of an extension

An extension is one Python file.  The game looks for three things in it:

| In the file | What the game does with it |
|---|---|
| a function marked with `@on("event_name")` | calls it as `function(game, event)` whenever that event happens |
| a function called `setup` | calls it once as `setup(game)` right after loading the file |
| a class that inherits from `Scenario` | hands it to the director, who starts it at a suitable moment |

**One rule for all callbacks:** every function you hand to the game - a
handler, a timer function, an `on_choice`, a `then` - is called with the
`game` as its first argument.

| You write | The game calls |
|---|---|
| `@on("horn")` | `handler(game, event)` |
| `game.on("horn", handler)` | `handler(game, event)` |
| `game.after(3, function)` / `game.every(3, function)` | `function(game)` |
| `game.dialog(..., on_choice=f, on_timeout=g)` | `f(game, answer_text)` / `g(game)` |
| `game.ask_button(..., on_press=f, on_timeout=g)` | `f(game)` / `g(game)` |
| `actor.walk_to(x, then=f)` | `f(game)` |
| scenario methods | `start(game)`, `update(game, dt)`, `on_<event>(game, event)` ... |

`@on` accepts several names: `@on("station_missed", "station_passed")`.

---

## Events

Read the data of an event with a dot (`event.station`), or with
`event.get("station")` if it may be missing.  Every event also has
`event.name` and `event.time` (seconds since the start of the drive).

### Driving

| Event | When | Data |
|---|---|---|
| `game_started` | once, when the drive begins | `line` |
| `train_stopped` | the train has come to a stand - anywhere | `position`, `station` (or `None`) |
| `station_approaching` | 250 m before the stop marker of the next station | `station`, `distance` |
| `station_arrived` | the train stands at a platform for the first time | `station`, `stop_error` (metres from the stop marker; negative = short of it), `delay` (seconds; negative = early) |
| `train_departed` | the train starts to move after the doors were open at a station | `station`, `delay`, `open_duration` (seconds the doors were open), `left_behind` (people who were on time but not let in), `passengers` (now on board) |
| `station_missed` | the train went past a platform it should have stopped at | `station`, `speed_kmh` |
| `station_passed` | the train ran through a station it was *told* to skip (`game.run_express`) | `station`, `speed_kmh` |
| `run_finished` | the drive is over | `reason` (`"terminus"`, `"overrun"`, `"crash"` or whatever `game.end_run` was given), `score` |

### Doors and passengers

| Event | When | Data |
|---|---|---|
| `doors_opening` | the door button was accepted | `station` |
| `doors_opened` | the doors are fully open | `station`, `stop_error`, `first_time` (`False` if they are opened again at the same station) |
| `boarding_finished` | everybody who wanted to is off and on | `station`, `boarded`, `alighted` |
| `doors_closing` | the close button was pressed: the door signal sounds | `station`, `open_duration`, `waiting` (people still wanting to board) |
| `doors_blocked` | somebody got caught in the closing doors; they open again | `station` |
| `doors_closed` | the doors are closed and locked | `station` |
| `doors_refused` | the doors cannot be operated | `reason`: `"moving"`, `"no_platform"`, `"driver_outside"` |
| `traction_refused` | the player wants to drive but may not | `reason`: `"doors"`, `"driver"` or the word given to `game.hold_train` |

### Rules of good driving

| Event | When | Data |
|---|---|---|
| `overspeed` | more than 3 km/h over the limit | `speed_kmh`, `limit_kmh` |
| `overspeed_ended` | back below the limit | `peak_kmh` |
| `harsh_braking` | braking harder than the comfort limit of the train | `deceleration` (m/s²) |
| `harsh_acceleration` | accelerating harder than the comfort limit | `acceleration` (m/s²) |
| `emergency_brake` | the emergency brake was applied | `by` (`"driver"` or `"overspeed"`), `speed_kmh`, and `limit_kmh` when `by` is `"overspeed"` |
| `signal_passed` | the front of the train passed a signal | `signal`, `aspect` |
| `signal_passed_at_danger` | ... and it was red (the train brakes by itself) | `signal`, `speed_kmh` |
| `collision` | the train hit a solid actor on the track or the end of the line | `what` (a text), `actor` (or `None`), `speed_kmh` |
| `score_changed` | points were given or taken away | `points`, `reason`, `category`, `total` |

### The driver and the desk

| Event | When | Data |
|---|---|---|
| `button_pressed` | any button of the desk (see [buttons](#buttons)) | `button`, `in_cab` |
| `horn` | the horn was sounded | `speed_kmh` |
| `driver_left_cab` | the driver stepped out | `x`, `station` |
| `driver_entered_cab` | the driver is back at the controls | - |
| `cab_refused` | leaving or entering the cab was not possible | `reason`: `"moving"`, `"too_far"` |
| `driver_action` | the action button was pressed | `target` (the nearest actor within 2.5 m, or `None`), `item` (what the driver carries), `in_cab` |

### Stories and messages

| Event | When | Data |
|---|---|---|
| `scenario_started` | a scenario began | `scenario`, `title` |
| `scenario_finished` | a scenario is over | `scenario`, `title`, `outcome` (`"success"`, `"failure"`, `"finished"`), `success` |
| `dialog_opened` | `game.dialog` or `game.ask_button` | `dialog` |
| `dialog_answered` | the player answered | `dialog`, `choice` (number, from 0), `text` |
| `dialog_timed_out` | the countdown ran out | `dialog` |
| `radio_message` | `game.radio` | `text`, `speaker` |
| `announcement` | `game.announce` | `text` |
| `actor_spawned` | `game.spawn` | `actor` |
| `effect` | `game.effect` | `effect`, `kind` |
| `sound` | `game.sound` | `sound` |
| `signal_changed` | `game.set_signal` or `game.add_signal` | `signal`, `aspect` |
| `extension_error` | a mistake in an extension was caught | `error` |
| `extensions_reloaded` | F5 | `extensions` |

Your own events: `game.emit("cake_arrived", storeys=5)` - and anybody can
listen with `@on("cake_arrived")`.

---

## The game object

### Look

| | |
|---|---|
| `game.train` | the player's [train](#train) |
| `game.doors` | the passenger [doors](#doors) |
| `game.driver` | the player's character, the [driver](#driver) |
| `game.line` | the [line](#line) being driven |
| `game.station` | the [station](#station) the train stands at, or `None` |
| `game.next_station` | the next station to stop at (`None` after the last one) |
| `game.stations_left` | how many stations are still to come, the next one included |
| `game.distance_to_next_station` | metres to the next stop marker |
| `game.speed_limit` | the limit at the front of the train, km/h |
| `game.next_signal` | the first [signal](#signal) ahead |
| `game.signals_ahead(count=2)` | the next signals, nearest first |
| `game.nearest_door(x)` | position of the train door closest to a position or an actor |
| `game.passengers` | the [passengers](#passengers) |
| `game.score` | the [score sheet](#the-score) |
| `game.timetable` | `arrival(index)` and `departure(index)` of every station, in seconds |
| `game.time` | seconds since the drive started |
| `game.clock_text` | the time of day in the game, `"08:03:27"` |
| `game.random` | a `random.Random` - use it instead of the `random` module |
| `game.chance(0.3)` | `True` with that probability |
| `game.stage` | everything "on stage": `actors`, `effects`, `dialog`, `objective`, `actors_of(kind)` |
| `game.events` | the event system: `history`, `last(name)`, `count(name)` |
| `game.director` | starts and stops scenarios: [the director](#the-director) |
| `game.errors` | mistakes of extensions that were caught |
| `game.sim` | the simulation behind it all - for advanced use |

### Speak

**`game.say(text, who=None, *, duration=None, style="speech", where="auto")`**
A speech bubble.  Without `who`, a random passenger says it: somebody on
the platform near the camera, otherwise somebody on the train.  `who` can
be an actor, a passenger or `game.driver`.  `style` is `"speech"`,
`"shout"` or `"thought"`.  `where` can force `"platform"` or `"train"`.

**`game.radio(text, speaker="Control", duration=None)`**
A message on the radio display of the cab.

**`game.announce(text, duration=None)`**
An announcement on the loudspeakers of the train.  An empty text does
nothing.  If a recording of exactly this text exists, it is played
(see [assets.md](assets.md#announcements)).

**`game.dialog(text, choices=(), *, title="", timeout=None, on_choice=None, on_timeout=None, pause=False)`**
A question with up to four answers (keys 1-4).  `on_choice(game, answer)`
gets the text of the chosen answer.  With a `timeout` a countdown runs and
`on_timeout(game)` is called when it is over.  `pause=True` freezes the
game while the dialog is open.  Without choices it is a notice that any
answer key closes.  A second dialog waits until the first one is answered.

**`game.ask_button(button, text, *, title="", timeout=None, on_press=None, on_timeout=None)`**
Asks the player to press one [button](#buttons) of the desk; the game
shows which key that is.

**`game.objective(text, target=None)`** / **`game.clear_objective()`**
What the player should do now.  `target` (an actor, a signal, a position)
gets an arrow.

**`game.log(*things)`**
Like `print`: writes to the terminal and to the debug overlay (F3).  The last
200 lines are kept in `game.log_lines` - handy in a test.

### Act

**`game.spawn(kind, x=None, lane="platform", **options)`** returns an [actor](#actor).
`kind` decides the picture ([actor kinds](#actor-kinds)).  Without `x` the
actor appears on a visible spot of the platform, 7 to 15 m behind the cab.
`lane` is `"platform"`, `"track"` or `"train"`.  Options: `label`, `size`,
`facing` (1 or -1), `depth` (0 = near the camera ... 1 = at the train),
`state`, `solid` and `length` (for things on the track that the train can
run into).  Any other option is kept in `actor.data`; three of them mean
something to the game: `keep=True` (the actor stays when its scenario
ends), `height` (metres, for [your own pictures](assets.md#pictures)) and
`item` (something a person carries).

**`game.effect(kind, x=None, *, lane="platform", duration=1.5, on_train=False, **data)`**
A visual [effect](#effects) at a position or an actor.  `on_train=True`
lets it travel with the train.

**`game.shake(strength=1.0, duration=0.6)`** shakes the screen.

**`game.sound(name)`** plays a [sound](#sounds).  Unknown names are silent.

**`game.speed_marker(kmh, label="")`** marks a speed on the speedometer;
`game.speed_marker(None)` removes the mark.

**`game.press(button)`** presses a [button](#buttons) of the desk as if the
player had done it.

### The line and the rules

**`game.set_signal(signal, aspect)`** switches a signal to `"green"`,
`"yellow"` or `"red"`.  Passing a red signal stops the train and costs 100
points.

**`game.add_signal(distance, aspect="red")`** puts up a temporary signal
that many metres ahead of the train and returns it.
**`game.remove_signal(signal)`** takes it down.

**`game.hold_train(reason)`** keeps the train where it is until
**`game.release_train(reason)`**.  `reason` is a word of your choice.

**`game.run_express(stations)`** lets the train run through that many
stations without it counting as "missed".

**`game.give_extra_time(seconds)`** moves the timetable later.

**`game.end_run(reason="ended")`** ends the drive and shows the summary.

### Timing and events

**`game.after(seconds, function)`** calls `function(game)` once.
**`game.every(seconds, function)`** calls it again and again.
Both return a `Timer`; `timer.cancel()` stops it.  Timers count game time:
they stand still while the game is paused.

**`game.on(event_name, handler)`** calls `handler(game, event)` for an
event, like `@on` but decided while the game runs.

**`game.emit(event_name, **data)`** announces an event of your own.

### What is tidied up for you

Everything a **scenario** creates through `game` belongs to that scenario
and is removed when it ends: actors (they fade away after a moment), the
objective, dialogs, timers, handlers added with `game.on`, holds on the
train, temporary signals and the speed marker.  Signals that were switched
go back to what they showed before, `game.run_express` is cancelled and the
driver gets back what they carried before.  Effects are short and simply
play to their end.  An actor spawned with `keep=True` stays when the story
is over.

Things created in `setup` or in a plain `@on` handler belong to the
extension file and are removed when the file is loaded again with F5.

---

## Scenarios

```python
class MyStory(Scenario):
    title = "My story"
    trigger = "station"

    def start(self, game): ...
```

### Settings (class attributes)

| Attribute | Default | Meaning |
|---|---|---|
| `title` | the class name | shown to the player |
| `description` | `""` | one sentence, shown in the scenario list (F2) |
| `trigger` | `"station"` | when the story may begin, see below |
| `chance` | `1.0` | how likely compared with other scenarios; `0` = never by itself |
| `once` | `True` | at most once per drive |
| `pauses_timetable` | `True` | the time the story takes is given back on the timetable |

| `trigger` | The story may begin ... |
|---|---|
| `"station"` | when the doors have opened at a station (not the first, not the last) |
| `"departure"` | when the door signal sounds before leaving a station (not the last) |
| `"tunnel"` | between two stations more than 300 m apart, after 20 to 40 % of the way |
| `"manual"` | never by itself: only from the list (F2), `--scenario` or a test |

### Methods you can write

| Method | Called |
|---|---|
| `can_start(self, game)` | before starting; return `False` if the moment is not right |
| `start(self, game)` | once, at the beginning |
| `update(self, game, dt)` | many times per second; `dt` is the time since the last call |
| `on_<event name>(self, game, event)` | for that event, while the story runs |
| `on_event(self, game, event)` | for *every* event, while the story runs |
| `cleanup(self, game)` | once at the end, however the story ended |

### Methods you can call

| Method | Effect |
|---|---|
| `self.succeed(points=0, message="")` | ends the story, gives the points |
| `self.fail(points=0, message="")` | ends the story, takes the points away |
| `self.finish(message="")` | ends the story without points |

The `message` appears on the radio.

### Attributes you can read

`self.game`, `self.active`, `self.elapsed` (seconds since the start),
`self.outcome` (`"success"`, `"failure"`, `"finished"` or `None`),
`self.message`.

The name of a scenario on the command line and in tests is its class name
in small letters with underscores: `HungryCat` is `hungry_cat`.
`HungryCat.scenario_name()` gives that name, `HungryCat.display_title()` the
title the player sees.

---

## The director

The director (`game.director`) decides when stories happen.

* Only **one** scenario runs at a time.
* At every opportunity (see `trigger`) it rolls the dice.  The chance that
  *something* starts depends on the setting "Surprises" (`--events`):

  | Level | Chance per opportunity |
  |---|---|
  | `off` | 0 |
  | `calm` | 6 % |
  | `normal` | 14 % |
  | `chaos` | 45 % |

* Among the scenarios that fit the moment (right `trigger`, `can_start`
  says yes, not played yet if `once`) it picks one at random, weighted by
  `chance`.
* After a scenario has started, no other one begins before the doors
  have opened at the next station.

| | |
|---|---|
| `director.scenarios` | all scenario classes |
| `director.active` | the running scenario or `None` |
| `director.history` | `(name, outcome)` of the finished ones |
| `director.start(name_or_class, check=False)` | start one right now |
| `director.request(name_or_class)` | start it at its next opportunity |
| `director.cancel()` | stop the running one, without points |
| `director.find(name)` | the class for a name |
| `director.register(cls)`, `director.unregister(cls)` | add a scenario class by hand, or take one out (the loader does this for the classes in your files) |

---

## Objects

### Train

`game.train`

| | |
|---|---|
| `position` | where the front of the train is, metres |
| `rear_position`, `length` | the other end, and the length |
| `speed`, `speed_kmh` | m/s and km/h |
| `acceleration` | m/s² (negative while braking) |
| `is_stopped`, `is_moving` | |
| `lever` | -1 (full brake) ... 0 ... +1 (full power); `notch` is its label, e.g. `"T3"` |
| `emergency` | `True` while the emergency brake is on |
| `passengers`, `capacity`, `is_full` | people on board |
| `door_positions()` | positions of all door centres |
| `braking_distance(deceleration=None)` | metres needed to stop from the current speed |
| `spec` | the type of train: `name`, `cars`, `max_speed_kmh`, `max_brake`, `comfort_brake` ... |
| `odometer` | metres driven |

### Doors

`game.doors`: `is_open`, `is_closed`, `is_closing`, `can_board`,
`open_duration` (seconds open at this stop), `state`.

### Driver

`game.driver`

| | |
|---|---|
| `in_cab`, `is_outside` | where the driver is |
| `x` | position, metres |
| `using` | `True` while the action button is held down outside the cab |
| `item` | what the driver carries, or `None` |
| `give(item)`, `take_item()`, `has(item)` | hand over, take away, ask |
| `say(text, duration=None, style="speech")` | a bubble above the driver |
| `distance_to(other)`, `is_near(other, distance=2.0)` | `is_near` is only `True` outside the cab |

Carried items are drawn: anything with `"extinguisher"` in its name as a
fire extinguisher, `"food"` or `"can"` as a tin, everything else as a parcel.

### Line

`game.line`

| | |
|---|---|
| `id`, `name`, `city` | `"budapest_m2"`, `"M2"`, `"Budapest"` |
| `stations` | list of [stations](#station), in the direction of travel |
| `origin`, `terminus`, `direction_name` | first and last station, and the name of the last |
| `train` | the type of train |
| `speed_limit_kmh`, `speed_limit_kmh_at(x)` | the general limit, and the limit at a position |
| `lowest_limit_ahead(x, stations=1)` | the lowest limit up to the n-th station ahead |
| `signals`, `next_signal(x)`, `signals_between(a, b)` | the [signals](#signal) |
| `station_named(name)`, `station_at(x)`, `next_station(x)` | finding stations |
| `scenery_at(x)` | `"tunnel"`, `"surface"` or `"bridge"` |
| `announcement(kind, station=None)` | the text of an announcement in the language of the line, `""` if the line has none of that kind |
| `length` | metres of track |
| `meta` | `long_name`, `description`, `era`, `sources` ... from the line file |

### Station

| | |
|---|---|
| `name`, `index`, `id` | `id` is safe for file names: `"blaha_lujza_ter"` |
| `position` | the stop marker: where the front of the train should stop |
| `center`, `platform_start`, `platform_end`, `platform_length` | the platform |
| `dwell`, `min_dwell` | planned and minimum seconds with open doors |
| `popularity` | 1.0 = an average station |
| `is_terminus` | first or last station of the trip |
| `contains(x)`, `random_x(game.random)` | is a position at the platform; a random spot on it |

### Signal

`position`, `kind` (`"exit"`, `"block"` or `"temporary"`), `aspect`
(`"green"`, `"yellow"`, `"red"`), `is_red`, `id`.

### Passengers

`game.passengers`

| | |
|---|---|
| `onboard` | people on the train |
| `waiting` | people at the current station who still want to board |
| `boarding_done` | nobody is getting on or off any more |
| `total_carried` | everybody who has boarded during this drive |
| `people` | the [passengers](#passenger) on the platforms |
| `at_station(station)` | the people on one platform |
| `random_person(near=None, radius=25.0)` | one of them, or `None` |
| `add_person(station, x)` | put one more on a platform |

#### Passenger

`x`, `station`, `state`, `mood`, `say(text, duration=None, style="speech")`.

### Actor

What `game.spawn` returns.

| | |
|---|---|
| `kind`, `label`, `size` | what it is; a fire uses `size` as its strength |
| `x`, `lane`, `depth`, `facing` | where it is and which way it looks |
| `state` | a word for what it is doing: `"idle"`, `"walk"`, `"run"`, `"eat"` ... |
| `data` | a dictionary for anything you want to remember |
| `velocity` | m/s along the line; set it to let the actor glide by itself |
| `say(text, duration=None, style="speech")` | a speech bubble |
| `walk_to(x, speed=1.4, then=None)` | walk to a position or another actor, then call `then(game)` |
| `stop()` | stop walking |
| `ride_train(offset)` | get on the train, `offset` metres behind its front |
| `remove()` | take it out of the game now |
| `leave(after=2.5)` | fade away after that many seconds |
| `distance_to(other)`, `is_near(other, distance=2.0)` | |
| `is_walking`, `alive`, `visible`, `age` | |

### Dialog

What `game.dialog` and `game.ask_button` return: `text`, `title`,
`choices`, `time_left`, `answer` (number of the chosen answer, from 0),
`answer_text`, `timed_out`, `done`, `close()`.

---

## Actor kinds

| `kind` | Picture | States with their own look |
|---|---|---|
| `"person"` | an ordinary passenger (`look=<number>` in the options picks the clothes) | see below |
| `"police"` | a police officer | see below |
| `"firefighter"` | a firefighter | see below |
| `"worker"` | a track worker in orange | see below |
| `"thief"` | striped jumper, mask and sack | see below |
| `"cat"` | a ginger cat | `"walk"`, `"eat"` |
| `"fire"` | flames; `size` is the strength | `"sprayed"` |
| `"bomb"` | a round bomb with a blinking light | |
| `"train"` | another train (use `lane="track"`, `length=...`, `solid=True`) | |
| anything else | a sign with the label - or your own picture | |

All people understand the states `"walk"`, `"run"`, `"angry"`, `"wave"`
and `"spray"` (an arm stretched out) and `"arrested"`.  People can carry
something: `game.spawn("person", item="parcel")`.  A walking actor is
animated by itself; you only need `state="run"` to make it run.

Your own pictures: `assets/sprites/<kind>.png` and
`assets/sprites/<kind>_<state>.png`, see [assets.md](assets.md#pictures).
A picture for one of the kinds above replaces the drawing and is shown at
the same size; a picture for a new kind is one metre tall unless you spawn
the actor with `height=...`.

## Effects

`game.effect(kind, ...)`: `"explosion"`, `"smoke"`, `"confetti"`,
`"sparks"`, `"flash"` (the screen lights up) and `"shake"` (use
`game.shake()`).  An unknown kind is shown as a ring with its name.

Speech bubbles have three styles: `"speech"`, `"shout"`, `"thought"`.

## Sounds

`game.sound(name)`:

| | |
|---|---|
| alarms | `alarm`, `siren`, `phone`, `whistle`, `attention` |
| the train | `horn`, `door_open`, `door_close`, `door_signal_beeps`, `door_signal_buzzer`, `door_signal_tone`, `brake_hiss`, `brake_squeal`, `clack` |
| people and animals | `cheer`, `meow`, `purr` |
| events | `explosion`, `crash` |
| the desk | `click`, `deny`, `radio`, `chime`, `score_up`, `score_down` |

`uv run metrosim --list-sounds` prints the list.  A file
`assets/sounds/<name>.ogg` (or `.wav`) replaces a sound - or adds a new one.

## Buttons

For `game.ask_button`, `game.press` and the event `button_pressed`:

`doors_open`, `doors_close`, `emergency_brake`, `horn`, `cab` (leave or
enter the cab), `action`, `call_control`, `call_police`, `call_fire`,
`call_ambulance`, `announce`, and the four answers of a dialog: `choice_1`,
`choice_2`, `choice_3`, `choice_4`.

---

## The score

`game.score`

| | |
|---|---|
| `total` | the points right now |
| `possible` | the points a flawless driver would have by now |
| `add(points, reason, category="other")` | give points (or take them, with a negative number) |
| `penalty(points, reason, category="other")` | take points away - unless that category is muted |
| `mute(category, seconds)` | no penalties of that category for a while |
| `entries`, `recent(count=5)` | every single reward and penalty |
| `by_category()` | points per category |
| `grade`, `stars`, `ratio` | `"A"` ... `"F"`, 0 to 5, share of the possible points |

Categories: `stopping`, `punctuality`, `doors`, `speed`, `comfort`,
`signals`, `scenario`, `other`.

What the game itself gives and takes (the numbers are at the top of
[`core/rules.py`](../src/metrosim/core/rules.py)):

| | Points |
|---|---|
| stop within 0.5 m / 1.5 m / 3 m of the marker / further off | +100 / +70 / +40 / +15 |
| coming to rest gently | +10 |
| arriving at most 10 s late / 30 s late | +50 / +25 |
| arriving more than 60 s late | -20 |
| leaving more than 8 s early | -30 |
| doors open for less than the minimum time | -40 |
| leaving people behind who were on time | -5 each, at most -30 |
| a passenger caught in the doors | -15 |
| speeding (more than 3 km/h over) | -3 per second, double above 10 km/h over |
| 15 km/h over: the train stops itself | -50 |
| harsh braking or accelerating | -10 |
| emergency brake above 5 km/h | -20 |
| missing a station | -150 |
| passing a red signal | -100 |
| a collision | -200 |

---

## Testing

```python
from metrosim.testing import Playtest, make_game, make_line
```

**`Playtest(line=None, **options)`** - a robot player.  `line` is nothing
(a small test line with five stations 600 m apart), the id of a real line
(`"budapest_m2"`) or a line made with `make_line`.  Options:

| Option | Default | Meaning |
|---|---|---|
| `extensions` | `()` | extension files or folders to load |
| `scenarios` | `()` | scenario classes to register |
| `modules` | `()` | already imported modules to load as extensions |
| `builtin` | `False` | also load the extensions that come with the game |
| `level` | `"off"` | how often random scenarios start |
| `seed` | `1` | the same seed gives the same passengers |
| `strict` | `True` | a mistake in an extension fails the test |
| `reverse`, `start`, `end` | | for real lines: direction and part of the line |

| The robot can ... | |
|---|---|
| `play.step()` | let one frame pass (1/60 s) |
| `play.run(seconds, lever=None)` | let time pass (holding the lever at -1 ... +1) |
| `play.run_until(condition, timeout=120, autopilot=False)` | until `condition()` is true |
| `play.drive(seconds)` | let the computer drive |
| `play.drive_until(condition, timeout=900)` | ... until `condition()` is true |
| `play.drive_to_next_station(open_doors=True)` | drive there, stop, open the doors |
| `play.stop()` | brake to a stand |
| `play.press(button)` | press a [button](#buttons) |
| `play.answer(choice)` | answer the open dialog: a number 1-4 or the text |
| `play.leave_cab()`, `play.enter_cab()` | |
| `play.walk_to(target)` | walk to an actor or a position |
| `play.hold_action(seconds)` | hold the action button down |
| `play.start_scenario(name_or_class)` | start a scenario now and return it |

| ... and remembers | |
|---|---|
| `play.game`, `play.sim` | the game and the simulation |
| `play.said` | every text that appeared in a speech bubble |
| `play.messages` | every radio message |
| `play.events`, `play.events_named(name)`, `play.happened(name)` | every event |

**`make_game(line=None, **options)`** - just the game, without the robot.
You keep it running yourself: `game.start()` once, then `game.update(dt)`
for every step (`metrosim.testing.STEP` is one frame, 1/60 s).
`game.strict = True` (the default in tests) makes a mistake in an extension
raise instead of being reported, and `game.extensions` is the loader -
`game.extensions.reload()` is what F5 does.
**`make_line(stations=5, distance=600.0, *, cars=3, speed_limit=70.0, restrictions=None, **train)`**
- a made-up line for tests.

---

## How extensions are loaded

In this order:

1. the examples that come with the game (`metrosim/extensions`) - unless
   `--no-builtin` is given;
2. every `*.py` in the folder `extensions` where the game was started, and
   in the `extensions` folder of the settings folder
   (`~/.config/metrosim` on Linux, `%APPDATA%\MetroSim` on Windows);
3. files and folders given with `--extensions PATH`;
4. installed Python packages that declare an entry point in the group
   `metrosim.extensions`.

Files whose name starts with `_` are skipped - but your extensions can
`import` them, which makes them a good place for helpers you share between
several extension files.

A scenario class with the same name as an earlier one replaces it.  So a
file `extensions/hungry_cat.py` with your own `class HungryCat` changes the
cat that comes with the game.

**F5** reads everything again while the game runs.  A running scenario
whose file is read again is stopped.

A mistake - even a syntax error - never stops the game.  It is reported in
a red box, in the terminal and in `game.errors`; the other extensions keep
working.  A scenario that makes a mistake while it runs is ended.
