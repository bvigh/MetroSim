"""Reads the keyboard and the joystick with pygame.

The :class:`InputManager` turns pygame events into *actions* (see
``bindings.py``) and keeps track of the three things that are held rather
than pressed: the lever, walking and the action button.
"""

from __future__ import annotations

import pygame

from ..core.sim import BUTTONS
from .bindings import Bindings, Lever, ps3_mode_warning

#: Holding a lever key moves the lever again after this many seconds ...
REPEAT_DELAY = 0.32
#: ... and then every this many seconds.
REPEAT_INTERVAL = 0.11
#: The hat switch gives the four answers: up, right, down, left.
HAT_CHOICES = {(0, 1): "choice_1", (1, 0): "choice_2", (0, -1): "choice_3", (-1, 0): "choice_4"}


class InputManager:
    """Keyboard and joystick for one drive."""

    def __init__(
        self, bindings: Bindings | None = None, traction_notches: int = 4, brake_notches: int = 5
    ) -> None:
        self.bindings = bindings or Bindings()
        self.lever = Lever(traction_notches, brake_notches)
        #: Walking direction: -1 towards the rear ... +1 towards the front.
        self.walk = 0.0
        #: Is the action button held down?
        self.action = False
        #: ``"keyboard"`` or ``"joystick"`` - whatever was used last.
        self.device = "keyboard"
        #: A message for the player about the joystick ("" if there is nothing to say).
        self.note = ""
        #: Set by a dialog with answers: the hat switch then picks the answer.
        self.choosing = False
        self.joystick: pygame.joystick.JoystickType | None = None
        self._held_keys: set[str] = set()
        self._held_buttons: set[int] = set()
        self._key_walk = 0.0
        self._axis_walk = 0.0
        self._hat_walk = 0.0
        self._repeat: tuple[int, float] | None = None
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        for index in range(pygame.joystick.get_count()):
            self._connect(pygame.joystick.Joystick(index))

    # ----------------------------------------------------------- joysticks
    def _connect(self, joystick: pygame.joystick.JoystickType) -> None:
        if self.joystick is not None:
            return
        self.joystick = joystick
        name = joystick.get_name()
        self.bindings.use_joystick(name)
        self.note = ps3_mode_warning(name, joystick.get_numaxes()) or f"Joystick: {name}"
        # The throttle has not been read yet: it must pass through neutral first.
        self.lever.armed = False
        self.lever.axis_value = None

    def _disconnect(self, instance_id: int) -> None:
        if self.joystick is not None and self.joystick.get_instance_id() == instance_id:
            self.joystick = None
            self._held_buttons.clear()
            self._axis_walk = self._hat_walk = 0.0
            self._refresh_held()
            self.note = "The joystick was unplugged - the keyboard still works."
            self.device = "keyboard"

    @property
    def joystick_name(self) -> str:
        return self.joystick.get_name() if self.joystick is not None else ""

    # ---------------------------------------------------------------- hints
    def hint(self, action: str) -> str:
        """The label of the key or joystick button for an action."""
        if self.device == "joystick" and self.joystick is not None:
            label = self.bindings.button_label(action)
            if label:
                return label
        return self.bindings.key_label(action)

    # --------------------------------------------------------------- events
    def handle(self, event: pygame.event.Event) -> list[str]:
        """Digest one pygame event.  Returns the actions that were triggered."""
        kind = event.type
        if kind == pygame.KEYDOWN:
            name = pygame.key.name(event.key)
            if name in self._held_keys:
                return []  # the operating system repeating a held key
            self._held_keys.add(name)
            self.device = "keyboard"
            action = self.bindings.action_for_key(name)
            return self._pressed(action) if action else []
        if kind == pygame.KEYUP:
            name = pygame.key.name(event.key)
            self._held_keys.discard(name)
            self._refresh_held()
            return []
        if kind == pygame.JOYDEVICEADDED:
            self._connect(pygame.joystick.Joystick(event.device_index))
            return []
        if kind == pygame.JOYDEVICEREMOVED:
            self._disconnect(event.instance_id)
            return []
        if kind in (pygame.WINDOWFOCUSLOST,):
            self._held_keys.clear()
            self._refresh_held()
            return []
        if self.joystick is None:
            return []
        if kind == pygame.JOYBUTTONDOWN:
            self.device = "joystick"
            self._held_buttons.add(event.button)
            action = self.bindings.action_for_button(event.button)
            return self._pressed(action) if action else []
        if kind == pygame.JOYBUTTONUP:
            self._held_buttons.discard(event.button)
            self._refresh_held()
            return []
        if kind == pygame.JOYAXISMOTION:
            self._axis(event.axis, event.value)
            return []
        if kind == pygame.JOYHATMOTION:
            return self._hat(event.value)
        return []

    def _pressed(self, action: str) -> list[str]:
        if action == "lever_up":
            self.lever.step(+1)
            self._repeat = (+1, REPEAT_DELAY)
        elif action == "lever_down":
            self.lever.step(-1)
            self._repeat = (-1, REPEAT_DELAY)
        elif action == "lever_neutral":
            self.lever.neutral()
        self._refresh_held()
        return [action]

    def _refresh_held(self) -> None:
        """Work out what is held down right now."""
        keys = self.bindings.keys
        buttons = self.bindings.profile.buttons

        def held(action: str) -> bool:
            if any(key in self._held_keys for key in keys.get(action, ())):
                return True
            return any(button in self._held_buttons for button in buttons.get(action, ()))

        self.action = held("action")
        self._key_walk = float(held("walk_right")) - float(held("walk_left"))
        if not (held("lever_up") or held("lever_down")):
            self._repeat = None

    def _axis(self, axis: int, raw: float) -> None:
        profile = self.bindings.profile
        if profile.lever_axis is not None and axis == profile.lever_axis.axis:
            before = self.lever.axis_value
            value = profile.lever_axis.read(raw)
            if before is None or abs(value - before) > 0.004:
                self.device = "joystick"
            self.lever.from_axis(value)
        elif profile.walk_axis is not None and axis == profile.walk_axis.axis:
            self._axis_walk = profile.walk_axis.read(raw)

    def _hat(self, value: tuple[int, int]) -> list[str]:
        if not self.bindings.profile.hat:
            return []
        self.device = "joystick"
        if self.choosing:
            self._hat_walk = 0.0
            action = HAT_CHOICES.get(tuple(value))
            return [action] if action else []
        self._hat_walk = float(value[0])
        return []

    # --------------------------------------------------------------- update
    def update(self, dt: float) -> None:
        """Call once per frame: key repeat for the lever, walking."""
        if self._repeat is not None:
            direction, left = self._repeat
            left -= dt
            if left <= 0.0:
                self.lever.step(direction)
                left = REPEAT_INTERVAL
            self._repeat = (direction, left)
        walk = self._key_walk
        for other in (self._axis_walk, self._hat_walk):
            if abs(other) > abs(walk):
                walk = other
        self.walk = max(-1.0, min(1.0, walk))

    def release_all(self) -> None:
        """Forget everything that is held (when a menu opens)."""
        self._held_keys.clear()
        self._held_buttons.clear()
        self._repeat = None
        self._refresh_held()

    def is_game_button(self, action: str) -> bool:
        """Is this action a button of the driver's desk?"""
        return action in BUTTONS
