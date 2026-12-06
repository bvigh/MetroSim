"""Which key or joystick button does what.

Nothing in this module needs pygame: it only deals with *names* ("o",
"space", button number 3).  That makes it easy to test and to save in a
settings file.

An *action* is something the player can do.  There are two groups:

* the buttons of the driver's desk (``metrosim.core.sim.BUTTONS``), and
* things that only concern the screen or the lever (:data:`UI_ACTIONS`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..core.sim import BUTTONS

#: Actions that are not buttons of the driver's desk.
UI_ACTIONS = (
    "lever_up",
    "lever_down",
    "lever_neutral",
    "walk_left",
    "walk_right",
    "pause",
    "help",
    "scenario_menu",
    "debug",
    "reload",
    "autopilot",
    "fullscreen",
    "screenshot",
    "zoom",
)

ACTIONS = BUTTONS + UI_ACTIONS

#: What the actions are called on the controls screen.
ACTION_NAMES = {
    "lever_up": "Lever: more power / less brake",
    "lever_down": "Lever: less power / more brake",
    "lever_neutral": "Lever: to neutral",
    "doors_open": "Open the doors",
    "doors_close": "Close the doors",
    "emergency_brake": "Emergency brake",
    "horn": "Horn",
    "cab": "Leave / enter the cab",
    "walk_left": "Walk towards the rear",
    "walk_right": "Walk towards the front",
    "action": "Use / action (hold)",
    "call_control": "Call the control centre",
    "call_police": "Call the police",
    "call_fire": "Call the fire brigade",
    "call_ambulance": "Call an ambulance",
    "announce": "Make an announcement",
    "choice_1": "Answer 1",
    "choice_2": "Answer 2",
    "choice_3": "Answer 3",
    "choice_4": "Answer 4",
    "pause": "Pause",
    "help": "Show the keys",
    "scenario_menu": "Start a scenario",
    "debug": "Debug overlay",
    "reload": "Reload the extensions",
    "autopilot": "Autopilot on / off",
    "fullscreen": "Full screen",
    "screenshot": "Save a screenshot",
    "zoom": "Zoom",
}

#: The keys the game starts with (pygame key names).
DEFAULT_KEYS: dict[str, list[str]] = {
    "lever_up": ["up", "w"],
    "lever_down": ["down", "s"],
    "lever_neutral": ["x"],
    "doors_open": ["o"],
    "doors_close": ["c"],
    "emergency_brake": ["backspace"],
    "horn": ["h"],
    "cab": ["e"],
    "walk_left": ["left", "a"],
    "walk_right": ["right", "d"],
    "action": ["space"],
    "call_control": ["r"],
    "call_police": ["p"],
    "call_fire": ["f"],
    "call_ambulance": ["m"],
    "announce": ["n"],
    "choice_1": ["1", "[1]"],
    "choice_2": ["2", "[2]"],
    "choice_3": ["3", "[3]"],
    "choice_4": ["4", "[4]"],
    "pause": ["escape"],
    "help": ["f1"],
    "scenario_menu": ["f2"],
    "debug": ["f3"],
    "reload": ["f5"],
    "autopilot": ["f9"],
    "fullscreen": ["f11"],
    "screenshot": ["f12"],
    "zoom": ["z"],
}

#: Short names of keys for the little labels on the desk.
KEY_LABELS = {
    "backspace": "BKSP",
    "escape": "ESC",
    "return": "ENTER",
    "space": "SPACE",
    "left": "LEFT",
    "right": "RIGHT",
    "up": "UP",
    "down": "DOWN",
    "left shift": "SHIFT",
    "right shift": "SHIFT",
    "left ctrl": "CTRL",
    "right ctrl": "CTRL",
    "delete": "DEL",
    "page up": "PGUP",
    "page down": "PGDN",
}


@dataclass
class AxisBinding:
    """How one axis of a joystick is read.

    ``axis``
        Number of the axis.
    ``invert``
        ``True`` if pushing it *forward* gives negative numbers (most
        throttles and sticks do).
    ``deadzone``
        Readings closer to the middle than this count as "the middle".
        A throttle with a centre notch never rests at exactly zero.
    """

    axis: int
    invert: bool = False
    deadzone: float = 0.12

    def read(self, raw: float) -> float:
        """Turn a raw reading (-1 ... +1) into a clean value (-1 ... +1)."""
        value = -raw if self.invert else raw
        value = max(-1.0, min(1.0, value))
        size = abs(value)
        if size <= self.deadzone:
            return 0.0
        scaled = (size - self.deadzone) / (1.0 - self.deadzone)
        return scaled if value > 0 else -scaled


@dataclass
class JoystickProfile:
    """The layout of one kind of joystick."""

    name: str
    #: The profile is used for joysticks whose name contains one of these (lower case).
    matches: tuple[str, ...] = ()
    #: action -> numbers of the buttons, counted from 0 (button "1" on the device is 0).
    buttons: dict[str, list[int]] = field(default_factory=dict)
    lever_axis: AxisBinding | None = None
    walk_axis: AxisBinding | None = None
    #: Use the little hat switch for the four answers (and for walking).
    hat: bool = True


def hotas_x_profile() -> JoystickProfile:
    """Thrustmaster T.Flight Hotas X with the switch at the back set to "PC".

    The throttle is the lever: pushed forward is full power, pulled back is
    full brake, the notch in the middle is neutral.  Stick left/right walks.
    """
    return JoystickProfile(
        name="Thrustmaster T.Flight Hotas X",
        matches=("t.flight hotas", "hotas x", "thrustmaster"),
        buttons={
            "action": [0],  # the trigger
            "horn": [1],
            "doors_open": [2],
            "doors_close": [3],
            "call_police": [4],  # 5 to 8 are on the throttle handle
            "call_fire": [5],
            "call_ambulance": [6],
            "call_control": [7],
            "cab": [8],
            "announce": [9],
            "pause": [10],  # "SE"
            "emergency_brake": [11],  # "ST"
        },
        lever_axis=AxisBinding(axis=2, invert=True, deadzone=0.12),
        walk_axis=AxisBinding(axis=0, deadzone=0.35),
    )


def generic_profile() -> JoystickProfile:
    """A guess that works for most other joysticks and gamepads."""
    return JoystickProfile(
        name="Joystick",
        buttons={
            "action": [0],
            "doors_open": [2],
            "doors_close": [1],
            "horn": [3],
            "cab": [4],
            "emergency_brake": [5],
            "call_control": [6],
            "pause": [7],
        },
        lever_axis=AxisBinding(axis=1, invert=True, deadzone=0.2),
        walk_axis=AxisBinding(axis=0, deadzone=0.35),
    )


PROFILES = (hotas_x_profile, generic_profile)


def profile_for(device_name: str) -> JoystickProfile:
    """The profile that fits a joystick with this name."""
    name = device_name.lower()
    for make in PROFILES:
        profile = make()
        if any(text in name for text in profile.matches):
            return profile
    return generic_profile()


def ps3_mode_warning(device_name: str, axes: int) -> str:
    """A hint if a T.Flight Hotas X seems to be switched to "PS3".

    In that position it reports only four axes and the buttons are numbered
    differently.  The switch is only read when the joystick is plugged in.
    """
    if "hotas" in device_name.lower() and axes <= 4:
        return (
            'Your joystick seems to be in "PS3" mode. Set the switch at its back '
            'to "PC" and plug it in again.'
        )
    return ""


class Bindings:
    """All key and joystick bindings, changeable and storable."""

    def __init__(self) -> None:
        self.keys: dict[str, list[str]] = {a: list(k) for a, k in DEFAULT_KEYS.items()}
        self.profile: JoystickProfile = generic_profile()
        #: Button numbers the player has chosen, per joystick name.
        self.custom_buttons: dict[str, dict[str, list[int]]] = {}
        self.custom_axes: dict[str, dict[str, dict]] = {}

    # ------------------------------------------------------------- keyboard
    def action_for_key(self, key: str) -> str | None:
        """The action a key triggers (``None`` if it has no job)."""
        for action, keys in self.keys.items():
            if key in keys:
                return action
        return None

    def bind_key(self, action: str, key: str) -> None:
        """Make ``key`` the (only) key of ``action``; it loses any other job."""
        if action not in ACTIONS:
            raise ValueError(f"Unknown action {action!r}.")
        for keys in self.keys.values():
            if key in keys:
                keys.remove(key)
        self.keys[action] = [key]

    def key_label(self, action: str) -> str:
        """A short label for the first key of an action: ``"O"``, ``"SPACE"``."""
        keys = self.keys.get(action) or []
        if not keys:
            return ""
        return KEY_LABELS.get(keys[0], keys[0].upper())

    # ------------------------------------------------------------- joystick
    def use_joystick(self, device_name: str) -> JoystickProfile:
        """Switch to the profile for this joystick (with the player's changes)."""
        profile = profile_for(device_name)
        for action, buttons in self.custom_buttons.get(device_name, {}).items():
            for other in profile.buttons.values():
                for button in buttons:
                    if button in other:
                        other.remove(button)
            profile.buttons[action] = list(buttons)
        for which, data in self.custom_axes.get(device_name, {}).items():
            setattr(profile, f"{which}_axis", AxisBinding(**data))
        profile.name = device_name or profile.name
        self.profile = profile
        return profile

    def action_for_button(self, button: int) -> str | None:
        for action, buttons in self.profile.buttons.items():
            if button in buttons:
                return action
        return None

    def bind_button(self, action: str, button: int) -> None:
        """Make joystick button number ``button`` (from 0) trigger ``action``."""
        if action not in ACTIONS:
            raise ValueError(f"Unknown action {action!r}.")
        for buttons in self.profile.buttons.values():
            if button in buttons:
                buttons.remove(button)
        self.profile.buttons[action] = [button]
        self.custom_buttons.setdefault(self.profile.name, {})[action] = [button]

    def bind_axis(self, which: str, binding: AxisBinding) -> None:
        """Choose the axis for the ``"lever"`` or for ``"walk"``."""
        setattr(self.profile, f"{which}_axis", binding)
        self.custom_axes.setdefault(self.profile.name, {})[which] = {
            "axis": binding.axis,
            "invert": binding.invert,
            "deadzone": binding.deadzone,
        }

    def button_label(self, action: str) -> str:
        """``"B3"`` for the third button of the joystick (as printed on it)."""
        buttons = self.profile.buttons.get(action) or []
        return f"B{buttons[0] + 1}" if buttons else ""

    # -------------------------------------------------------------- storage
    def reset(self) -> None:
        """Back to the bindings the game starts with."""
        name = self.profile.name
        self.__init__()
        self.use_joystick(name)

    def to_dict(self) -> dict:
        """What the player has changed - in a form that fits into the settings file."""
        return {
            "keys": {
                action: list(keys)
                for action, keys in self.keys.items()
                if keys != DEFAULT_KEYS.get(action)
            },
            "joystick_buttons": self.custom_buttons,
            "joystick_axes": self.custom_axes,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> Bindings:
        """Bindings from a settings file; anything missing keeps its default."""
        bindings = cls()
        data = data or {}
        for action, keys in (data.get("keys") or {}).items():
            if action in ACTIONS and isinstance(keys, list):
                bindings.keys[action] = [str(key) for key in keys]
        for name, table in (data.get("joystick_buttons") or {}).items():
            bindings.custom_buttons[name] = {
                action: [int(button) for button in buttons]
                for action, buttons in table.items()
                if action in ACTIONS
            }
        for name, table in (data.get("joystick_axes") or {}).items():
            bindings.custom_axes[name] = {
                which: dict(axis) for which, axis in table.items() if which in ("lever", "walk")
            }
        return bindings


class Lever:
    """Turns key presses, the mouse and a throttle axis into one lever value.

    The value runs from ``+1`` (full power) through ``0`` (neutral) to ``-1``
    (full service brake).  The keyboard moves it in *notches*; a throttle
    moves it smoothly.

    A throttle is only obeyed for *power* once it has been in the neutral or
    brake range.  Without that rule a train would shoot off as soon as the
    game starts with the throttle parked fully forward.
    """

    def __init__(self, traction_notches: int = 4, brake_notches: int = 5) -> None:
        self.traction_notches = max(1, traction_notches)
        self.brake_notches = max(1, brake_notches)
        self.value = 0.0
        #: Has the throttle been at neutral (or brake) since the game started?
        self.armed = False
        #: The latest reading of the throttle, or ``None`` if it has not moved yet.
        self.axis_value: float | None = None

    @property
    def notch(self) -> int:
        """The current notch: positive = power, negative = brake, 0 = neutral."""
        if self.value > 0:
            return round(self.value * self.traction_notches)
        return round(self.value * self.brake_notches)

    def set_notch(self, notch: int) -> None:
        notch = max(-self.brake_notches, min(self.traction_notches, notch))
        if notch >= 0:
            self.value = notch / self.traction_notches
        else:
            self.value = notch / self.brake_notches

    def step(self, direction: int) -> None:
        """One notch up (``+1``: towards power) or down (``-1``: towards brake)."""
        notches = self.traction_notches if self.value > 0 else self.brake_notches
        # Where the lever is, measured in notches.  It can be between two
        # notches after the mouse or a throttle has moved it.
        current = round(self.value * notches, 6)
        if direction > 0:
            self.set_notch(math.floor(current) + 1)
        elif direction < 0:
            self.set_notch(math.ceil(current) - 1)

    def neutral(self) -> None:
        self.value = 0.0

    def set(self, value: float) -> None:
        """Move the lever to an exact position (used by the mouse)."""
        self.value = max(-1.0, min(1.0, value))

    def from_axis(self, value: float) -> bool:
        """A new (cleaned) reading from the throttle.  Returns ``True`` if it was obeyed."""
        self.axis_value = value
        if value <= 0.0:
            self.armed = True
        if value > 0.0 and not self.armed:
            return False
        self.value = max(-1.0, min(1.0, value))
        return True


class AxisFinder:
    """Finds out which axis of a joystick the player pushes to its end.

    The controls screen uses it when the player chooses the throttle: it is
    fed the readings of all axes once per frame.  An axis only counts if it
    has *moved* since the question was asked (many joysticks have axes that
    rest at one end) and is then held at an end for a moment.
    """

    def __init__(self, hold: float = 0.8) -> None:
        #: How long the axis must stay at its end, in seconds.
        self.hold = hold
        self._seen: list[tuple[float, float]] = []
        self._candidate: tuple[int, bool] | None = None
        self._held = 0.0

    def update(self, values: list[float], dt: float) -> tuple[int, bool] | None:
        """Feed the current readings.

        Returns ``(axis, invert)`` once an axis has been found, else ``None``.
        ``invert`` is ``True`` if the end where the player holds the axis
        reads as a negative number.
        """
        if len(self._seen) != len(values):
            self._seen = [(value, value) for value in values]
        found: tuple[int, bool] | None = None
        for index, value in enumerate(values):
            low, high = self._seen[index]
            low, high = min(low, value), max(high, value)
            self._seen[index] = (low, high)
            if found is None and high - low >= 0.5 and abs(value) >= 0.8:
                found = (index, value < 0)
        if found is None or found != self._candidate:
            self._candidate = found
            self._held = 0.0
            return None
        self._held += dt
        return found if self._held >= self.hold else None
