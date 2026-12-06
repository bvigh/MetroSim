"""Things "on stage" besides the train and the regular passengers.

* :class:`Actor` - a cat, a fire, a police officer, another train ...
* :class:`Bubble` - a speech bubble above somebody's head
* :class:`Dialog` - a question for the player (with a countdown if you like)
* :class:`RadioMessage` - a message from the control centre
* :class:`Effect` - an explosion, a screen shake, confetti ...

The simulation only stores *what* is on stage.  How it looks is decided by
the renderer in ``metrosim.ui``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

#: Where an actor can be.
LANES = ("platform", "track", "train")

#: When a scenario ends, its actors stay this long (seconds) so that the player
#: can still read their last words; then they fade away.
LINGER = 2.5
#: The fading itself takes this long (seconds).
FADE_TIME = 0.6


class Bubble:
    """A speech bubble.  ``style`` is ``"speech"``, ``"shout"`` or ``"thought"``."""

    def __init__(self, text: str, duration: float | None = None, style: str = "speech") -> None:
        self.text = text
        # Longer texts stay a little longer so they can be read.
        self.duration = duration if duration is not None else max(2.5, 1.2 + len(text) * 0.07)
        self.style = style
        self.age = 0.0

    @property
    def expired(self) -> bool:
        return self.age >= self.duration

    def __repr__(self) -> str:
        return f"<Bubble {self.text!r}>"


def _position_of(thing: Any) -> float:
    """Accept an actor, the driver, a station or a plain number."""
    if isinstance(thing, (int, float)):
        return float(thing)
    if hasattr(thing, "x"):
        return float(thing.x)
    if hasattr(thing, "position"):
        return float(thing.position)
    raise TypeError(f"Cannot tell where {thing!r} is.")


class Actor:
    """Anything an extension puts into the world: a cat, a fire, a thief ...

    The most useful attributes:

    ``kind``
        What it is: ``"cat"``, ``"fire"``, ``"police"`` ... (decides the picture).
    ``x``
        Position along the line in metres.
    ``lane``
        ``"platform"`` (walks on the platform), ``"track"`` (on the rails) or
        ``"train"`` (rides on the train).
    ``state``
        A word describing what it is doing, e.g. ``"idle"``, ``"walk"``,
        ``"eat"``.  The renderer picks an animation that fits.
    ``size``
        1.0 is normal.  A fire uses this as its intensity.
    ``data``
        A dictionary for anything else your extension wants to remember.
    """

    def __init__(
        self,
        kind: str,
        x: float,
        lane: str = "platform",
        *,
        depth: float = 0.5,
        facing: int = 1,
        label: str = "",
        size: float = 1.0,
        solid: bool = False,
        length: float = 0.0,
        state: str = "idle",
        owner: object = None,
        **data: Any,
    ) -> None:
        if lane not in LANES:
            raise ValueError(f"Unknown lane {lane!r}. Use one of {LANES}.")
        self.kind = kind
        self.x = float(x)
        self.lane = lane
        #: Where it stands across the platform: 0 = near the camera, 1 = at the train.
        self.depth = depth
        self.facing = facing
        self.label = label
        self.size = size
        #: Solid actors on the track stop the train (a crash!).
        self.solid = solid
        #: Length in metres (used for solid actors such as another train).
        self.length = length
        self.state = state
        self.visible = True
        self.alive = True
        self.owner = owner
        self.data = dict(data)
        self.bubble: Bubble | None = None
        self.age = 0.0
        #: Current speed along the line in m/s (positive = towards higher x).
        self.velocity = 0.0
        #: Set by :meth:`ride_train`: metres behind the front of the train.
        self.train_offset: float | None = None
        #: Seconds until the actor disappears (``None``: it stays), see :meth:`leave`.
        self.leaving: float | None = None
        self._target: float | None = None
        self._walk_speed = 0.0
        self._on_arrive: Callable[..., None] | None = None
        #: How "then" callbacks are called.  ``game.spawn`` replaces this so that
        #: the callback receives the game and errors in it cannot crash the game.
        self._run_callback: Callable[[Callable[..., None]], None] = lambda callback: callback()

    # ------------------------------------------------------------- behaviour
    def say(self, text: str, duration: float | None = None, style: str = "speech") -> Bubble:
        """Show a speech bubble above this actor."""
        self.bubble = Bubble(text, duration, style)
        return self.bubble

    def walk_to(
        self, x: float | Any, speed: float = 1.4, then: Callable[..., None] | None = None
    ) -> None:
        """Walk to position ``x`` (or to another actor) at ``speed`` m/s.

        ``then`` is a function that is called on arrival.  For actors made
        with ``game.spawn`` it is called as ``then(game)``.
        """
        self._target = _position_of(x)
        self._walk_speed = abs(speed)
        self._on_arrive = then

    def stop(self) -> None:
        """Stop walking."""
        self._target = None
        self._on_arrive = None
        self.velocity = 0.0

    def ride_train(self, offset: float) -> None:
        """Get on the train, ``offset`` metres behind its front."""
        self.lane = "train"
        self.train_offset = offset
        self.stop()

    def remove(self) -> None:
        """Take this actor out of the game right now."""
        self.alive = False

    def leave(self, after: float = LINGER) -> None:
        """Fade away and disappear ``after`` seconds from now.

        This is what happens to the actors of a scenario when it ends.
        """
        if self.leaving is None or after < self.leaving:
            self.leaving = max(0.0, after)

    @property
    def opacity(self) -> float:
        """1.0 normally; falls to 0.0 while the actor fades away."""
        if self.leaving is None:
            return 1.0
        return max(0.0, min(1.0, self.leaving / FADE_TIME))

    @property
    def is_walking(self) -> bool:
        return self._target is not None

    def distance_to(self, other: Any) -> float:
        """Distance in metres to another actor, the driver, a station or a position."""
        return abs(self.x - _position_of(other))

    def is_near(self, other: Any, distance: float = 2.0) -> bool:
        """Is ``other`` at most ``distance`` metres away?"""
        return self.distance_to(other) <= distance

    # ---------------------------------------------------------------- update
    def update(self, dt: float, train_position: float) -> None:
        self.age += dt
        if self.leaving is not None:
            self.leaving -= dt
            if self.leaving <= 0.0:
                self.alive = False
                return
        if self.bubble is not None:
            self.bubble.age += dt
            if self.bubble.expired:
                self.bubble = None
        if self.train_offset is not None and self.lane == "train":
            self.x = train_position - self.train_offset
            return
        if self._target is None:
            if self.velocity:
                self.x += self.velocity * dt
            return
        distance = self._target - self.x
        step = self._walk_speed * dt
        if abs(distance) <= step:
            self.x = self._target
            self.velocity = 0.0
            callback, self._on_arrive, self._target = self._on_arrive, None, None
            if callback is not None:
                self._run_callback(callback)
        else:
            self.facing = 1 if distance > 0 else -1
            self.velocity = self._walk_speed * self.facing
            self.x += self.velocity * dt

    def __repr__(self) -> str:
        return f"<Actor {self.kind} at {self.x:.1f} m on the {self.lane} ({self.state})>"


class Dialog:
    """A question for the player.

    There are three kinds:

    * ``choice`` - pick one of up to four answers (keys 1-4);
    * ``button`` - press one particular button of the driver's desk;
    * ``info`` - just read it; any answer key closes it.
    """

    def __init__(
        self,
        text: str,
        choices: list[str] | tuple[str, ...] = (),
        *,
        title: str = "",
        timeout: float | None = None,
        on_choice: Callable[[int], None] | None = None,
        on_timeout: Callable[[], None] | None = None,
        button: str | None = None,
        pause: bool = False,
        owner: object = None,
    ) -> None:
        if len(choices) > 4:
            raise ValueError("A dialog can have at most four choices.")
        self.text = text
        self.title = title
        self.choices = list(choices)
        self.timeout = timeout
        self.time_left = timeout
        self.on_choice = on_choice
        self.on_timeout = on_timeout
        self.button = button
        self.pause = pause
        self.owner = owner
        #: Index of the chosen answer (``None`` while unanswered).
        self.answer: int | None = None
        self.timed_out = False
        self.done = False

    @property
    def kind(self) -> str:
        if self.button:
            return "button"
        return "choice" if self.choices else "info"

    @property
    def answer_text(self) -> str | None:
        """The text of the chosen answer."""
        if self.answer is None or not self.choices:
            return None
        return self.choices[self.answer]

    def choose(self, index: int) -> bool:
        """The player picked answer number ``index`` (0-based)."""
        if self.done or self.kind == "button":
            return False
        if self.kind == "choice" and not 0 <= index < len(self.choices):
            return False
        self.answer = index
        self.done = True
        if self.on_choice is not None:
            self.on_choice(index)
        return True

    def press(self, button: str) -> bool:
        """The player pressed a desk button.  Resolves ``button`` dialogs."""
        if self.done or self.kind != "button" or button != self.button:
            return False
        self.answer = 0
        self.done = True
        if self.on_choice is not None:
            self.on_choice(0)
        return True

    def close(self) -> None:
        """Remove the dialog without calling any callback."""
        self.done = True

    def update(self, dt: float) -> None:
        if self.done or self.time_left is None:
            return
        self.time_left -= dt
        if self.time_left <= 0.0:
            self.time_left = 0.0
            self.timed_out = True
            self.done = True
            if self.on_timeout is not None:
                self.on_timeout()

    def __repr__(self) -> str:
        return f"<Dialog {self.kind}: {self.text!r}>"


class RadioMessage:
    """A message on the cab radio."""

    def __init__(self, text: str, speaker: str = "Control", duration: float | None = None) -> None:
        self.text = text
        self.speaker = speaker
        self.duration = duration if duration is not None else max(3.5, 1.5 + len(text) * 0.065)
        self.age = 0.0

    @property
    def expired(self) -> bool:
        return self.age >= self.duration

    def __repr__(self) -> str:
        return f"<RadioMessage {self.speaker}: {self.text!r}>"


class Effect:
    """A short visual effect.

    ``kind`` is ``"explosion"``, ``"shake"``, ``"flash"``, ``"confetti"``,
    ``"smoke"`` or ``"sparks"``.
    """

    def __init__(
        self,
        kind: str,
        x: float = 0.0,
        lane: str = "platform",
        duration: float = 1.5,
        owner: object = None,
        **data: Any,
    ) -> None:
        self.kind = kind
        self.x = x
        self.lane = lane
        self.duration = duration
        self.owner = owner
        self.data = data
        self.age = 0.0
        self.train_offset: float | None = None

    @property
    def progress(self) -> float:
        """0.0 at the start of the effect ... 1.0 at its end."""
        return min(1.0, self.age / self.duration) if self.duration > 0 else 1.0

    @property
    def expired(self) -> bool:
        return self.age >= self.duration

    def __repr__(self) -> str:
        return f"<Effect {self.kind} at {self.x:.1f} m>"


class Voice:
    """A speech bubble coming out of the train (from a passenger on board)."""

    def __init__(self, bubble: Bubble, offset: float) -> None:
        self.bubble = bubble
        #: Metres behind the front of the train.
        self.offset = offset


class Objective:
    """What the player should do right now, shown on screen."""

    def __init__(self, text: str, target: Any = None, owner: object = None) -> None:
        self.text = text
        #: An actor or a position the on-screen arrow points to (optional).
        self.target = target
        self.owner = owner

    @property
    def target_x(self) -> float | None:
        if self.target is None:
            return None
        return _position_of(self.target)


class Stage:
    """Keeps track of everything that extensions put into the world."""

    def __init__(self) -> None:
        self.actors: list[Actor] = []
        self.effects: list[Effect] = []
        #: The dialog that is on screen right now (or ``None``).
        self.dialog: Dialog | None = None
        self._dialog_queue: list[Dialog] = []
        #: Radio messages; the first one is being shown.
        self.messages: list[RadioMessage] = []
        #: Every radio message of this run, oldest first.
        self.message_log: list[RadioMessage] = []
        #: The public announcement that is being made right now (or ``None``).
        self.announcement: RadioMessage | None = None
        self.objective: Objective | None = None
        #: A speed the speedometer should highlight: ``(kmh, label)``.
        self.speed_marker: tuple[float, str] | None = None
        #: Speech bubbles of passengers on board the train.
        self.voices: list[Voice] = []

    # ---------------------------------------------------------------- actors
    def add_actor(self, actor: Actor) -> Actor:
        self.actors.append(actor)
        return actor

    def actors_of(self, kind: str) -> list[Actor]:
        """All actors of one kind, e.g. ``stage.actors_of("cat")``."""
        return [actor for actor in self.actors if actor.kind == kind and actor.alive]

    def nearest_actor(self, x: float, max_distance: float = 2.5) -> Actor | None:
        """The closest visible actor within ``max_distance`` metres of ``x``."""
        best: Actor | None = None
        best_distance = max_distance
        for actor in self.actors:
            if not actor.alive or not actor.visible or actor.lane == "train":
                continue
            distance = abs(actor.x - x)
            if distance <= best_distance:
                best, best_distance = actor, distance
        return best

    # --------------------------------------------------------------- dialogs
    def show_dialog(self, dialog: Dialog) -> Dialog:
        """Show ``dialog``; if another one is open it waits for its turn."""
        if self.dialog is None:
            self.dialog = dialog
        else:
            self._dialog_queue.append(dialog)
        return dialog

    # ----------------------------------------------------------------- radio
    def add_message(self, message: RadioMessage) -> RadioMessage:
        self.messages.append(message)
        self.message_log.append(message)
        return message

    @property
    def current_message(self) -> RadioMessage | None:
        return self.messages[0] if self.messages else None

    def add_voice(
        self, text: str, offset: float, duration: float | None = None, style: str = "speech"
    ) -> Bubble:
        """Show a speech bubble at a window, ``offset`` metres behind the train's front."""
        bubble = Bubble(text, duration, style)
        self.voices.append(Voice(bubble, offset))
        del self.voices[:-3]  # never more than three at once
        return bubble

    # --------------------------------------------------------------- effects
    def add_effect(self, effect: Effect) -> Effect:
        self.effects.append(effect)
        return effect

    @property
    def shake(self) -> float:
        """How strongly the screen should shake right now (0 = not at all)."""
        strength = 0.0
        for effect in self.effects:
            if effect.kind in ("shake", "explosion"):
                strength = max(strength, effect.data.get("strength", 1.0) * (1.0 - effect.progress))
        return strength

    # ----------------------------------------------------------------- owner
    def remove_owned(self, owner: object) -> None:
        """Remove everything that was created by ``owner`` (a finished scenario).

        Actors do not vanish on the spot: they stay for a moment (so that the
        player can read their last words) and then fade away.
        """
        for actor in self.actors:
            if actor.owner is owner and not actor.data.get("keep", False):
                actor.leave()
        # Effects are short and end by themselves; let them play out.
        if self.dialog is not None and self.dialog.owner is owner:
            self.dialog.close()
        self._dialog_queue = [dialog for dialog in self._dialog_queue if dialog.owner is not owner]
        if self.objective is not None and self.objective.owner is owner:
            self.objective = None

    # ---------------------------------------------------------------- update
    def update_dialog(self, dt: float) -> None:
        if self.dialog is not None:
            self.dialog.update(dt)
            if self.dialog.done:
                self.dialog = self._dialog_queue.pop(0) if self._dialog_queue else None

    def update(self, dt: float, train_position: float) -> None:
        for actor in self.actors:
            if actor.alive:
                actor.update(dt, train_position)
        self.actors = [actor for actor in self.actors if actor.alive]

        for effect in self.effects:
            effect.age += dt
            if effect.train_offset is not None:
                effect.x = train_position - effect.train_offset
        self.effects = [effect for effect in self.effects if not effect.expired]

        self.update_dialog(dt)

        for voice in self.voices:
            voice.bubble.age += dt
        self.voices = [voice for voice in self.voices if not voice.bubble.expired]

        if self.messages:
            self.messages[0].age += dt
            if self.messages[0].expired:
                self.messages.pop(0)

        if self.announcement is not None:
            self.announcement.age += dt
            if self.announcement.expired:
                self.announcement = None
