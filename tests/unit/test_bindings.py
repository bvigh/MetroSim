"""Tests for the key and joystick bindings (no pygame needed)."""

import pytest

from metrosim.core.sim import BUTTONS
from metrosim.input.bindings import (
    ACTION_NAMES,
    ACTIONS,
    DEFAULT_KEYS,
    AxisBinding,
    AxisFinder,
    Bindings,
    Lever,
    generic_profile,
    hotas_x_profile,
    profile_for,
    ps3_mode_warning,
)

HOTAS = "Thrustmaster T.Flight Hotas X"


class TestActions:
    def test_every_desk_button_is_an_action(self):
        assert set(BUTTONS) <= set(ACTIONS)

    def test_every_action_has_a_name_and_a_key(self):
        for action in ACTIONS:
            assert ACTION_NAMES[action]
            assert DEFAULT_KEYS[action], f"{action} has no key"

    def test_no_key_does_two_things(self):
        keys = [key for keys in DEFAULT_KEYS.values() for key in keys]
        assert len(keys) == len(set(keys))


class TestAxisBinding:
    def test_the_middle_is_dead(self):
        axis = AxisBinding(axis=2, deadzone=0.12)
        assert axis.read(0.0) == 0.0
        assert axis.read(0.1) == 0.0
        assert axis.read(-0.12) == 0.0

    def test_the_ends_are_reached(self):
        axis = AxisBinding(axis=2, deadzone=0.12)
        assert axis.read(1.0) == pytest.approx(1.0)
        assert axis.read(-1.0) == pytest.approx(-1.0)
        assert axis.read(3.0) == pytest.approx(1.0), "readings are clamped"

    def test_no_jump_at_the_edge_of_the_deadzone(self):
        axis = AxisBinding(axis=2, deadzone=0.2)
        assert axis.read(0.21) == pytest.approx(0.0125)
        assert 0.49 < axis.read(0.6) < 0.51

    def test_invert(self):
        axis = AxisBinding(axis=2, invert=True, deadzone=0.1)
        assert axis.read(-1.0) == pytest.approx(1.0), "pushed forward = full power"
        assert axis.read(1.0) == pytest.approx(-1.0)


class TestProfiles:
    @pytest.mark.parametrize(
        "name",
        [HOTAS, "Thrustmaster T.Flight Hotas X Flight Stick", "THRUSTMASTER T.Flight Hotas 4"],
    )
    def test_the_hotas_is_recognised(self, name):
        assert profile_for(name).lever_axis == AxisBinding(axis=2, invert=True, deadzone=0.12)

    def test_anything_else_gets_the_generic_profile(self):
        assert profile_for("Logitech Gamepad F310").name == generic_profile().name
        assert profile_for("").name == generic_profile().name

    def test_the_hotas_uses_each_of_its_twelve_buttons_once(self):
        buttons = [button for numbers in hotas_x_profile().buttons.values() for button in numbers]
        assert sorted(buttons) == list(range(12))

    def test_every_profile_only_knows_real_actions(self):
        for profile in (hotas_x_profile(), generic_profile()):
            assert set(profile.buttons) <= set(ACTIONS)
            assert "action" in profile.buttons and "doors_open" in profile.buttons

    def test_ps3_mode_is_noticed(self):
        assert "PC" in ps3_mode_warning(HOTAS, 4)
        assert ps3_mode_warning(HOTAS, 5) == ""
        assert ps3_mode_warning("Some gamepad", 4) == ""


class TestBindings:
    def test_default_keys(self):
        bindings = Bindings()
        assert bindings.action_for_key("o") == "doors_open"
        assert bindings.action_for_key("up") == "lever_up"
        assert bindings.action_for_key("w") == "lever_up"
        assert bindings.action_for_key("q") is None

    def test_key_labels(self):
        bindings = Bindings()
        assert bindings.key_label("doors_open") == "O"
        assert bindings.key_label("emergency_brake") == "BKSP"
        assert bindings.key_label("action") == "SPACE"
        assert bindings.key_label("no_such_action") == ""

    def test_a_new_key_replaces_the_old_ones(self):
        bindings = Bindings()
        bindings.bind_key("horn", "q")
        assert bindings.action_for_key("q") == "horn"
        assert bindings.action_for_key("h") is None

    def test_a_key_is_taken_away_from_its_old_job(self):
        bindings = Bindings()
        bindings.bind_key("horn", "o")
        assert bindings.action_for_key("o") == "horn"
        assert bindings.keys["doors_open"] == []
        assert bindings.key_label("doors_open") == ""

    def test_unknown_actions_are_refused(self):
        with pytest.raises(ValueError):
            Bindings().bind_key("fly", "q")
        with pytest.raises(ValueError):
            Bindings().bind_button("fly", 3)

    def test_joystick_buttons(self):
        bindings = Bindings()
        bindings.use_joystick(HOTAS)
        assert bindings.action_for_button(2) == "doors_open"
        assert bindings.button_label("doors_open") == "B3", "counted like on the device"
        assert bindings.action_for_button(40) is None
        assert bindings.button_label("zoom") == ""

    def test_a_button_can_be_given_a_new_job(self):
        bindings = Bindings()
        bindings.use_joystick(HOTAS)
        bindings.bind_button("zoom", 2)
        assert bindings.action_for_button(2) == "zoom"
        assert bindings.button_label("doors_open") == ""
        # ... and that is remembered for this joystick only.
        assert bindings.custom_buttons == {HOTAS: {"zoom": [2]}}
        bindings.use_joystick("Another stick")
        assert bindings.action_for_button(2) == "doors_open"
        bindings.use_joystick(HOTAS)
        assert bindings.action_for_button(2) == "zoom"

    def test_axes_can_be_chosen(self):
        bindings = Bindings()
        bindings.use_joystick("Another stick")
        bindings.bind_axis("lever", AxisBinding(axis=3, invert=False, deadzone=0.2))
        assert bindings.profile.lever_axis.axis == 3
        bindings.use_joystick(HOTAS)
        assert bindings.profile.lever_axis.axis == 2
        bindings.use_joystick("Another stick")
        assert bindings.profile.lever_axis == AxisBinding(axis=3, invert=False, deadzone=0.2)

    def test_only_changes_are_stored(self):
        bindings = Bindings()
        assert bindings.to_dict() == {"keys": {}, "joystick_buttons": {}, "joystick_axes": {}}
        bindings.bind_key("horn", "o")
        assert bindings.to_dict()["keys"] == {"horn": ["o"], "doors_open": []}

    def test_everything_survives_the_settings_file(self):
        bindings = Bindings()
        bindings.use_joystick(HOTAS)
        bindings.bind_key("horn", "q")
        bindings.bind_button("zoom", 2)
        bindings.bind_axis("walk", AxisBinding(axis=4, invert=True, deadzone=0.3))
        copy = Bindings.from_dict(bindings.to_dict())
        copy.use_joystick(HOTAS)
        assert copy.keys == bindings.keys
        assert copy.action_for_button(2) == "zoom"
        assert copy.profile.walk_axis == AxisBinding(axis=4, invert=True, deadzone=0.3)

    def test_a_damaged_settings_file_does_no_harm(self):
        junk = {
            "keys": {"horn": "not a list", "fly": ["q"], "zoom": ["y"]},
            "joystick_buttons": {HOTAS: {"fly": [1], "horn": [9]}},
            "joystick_axes": {HOTAS: {"rudder": {"axis": 1}}},
        }
        bindings = Bindings.from_dict(junk)
        assert bindings.action_for_key("h") == "horn", "the broken entry was ignored"
        assert bindings.action_for_key("y") == "zoom"
        assert "fly" not in bindings.keys
        assert bindings.custom_buttons == {HOTAS: {"horn": [9]}}
        assert bindings.custom_axes == {HOTAS: {}}
        assert Bindings.from_dict(None).keys == Bindings().keys

    def test_reset(self):
        bindings = Bindings()
        bindings.use_joystick(HOTAS)
        bindings.bind_key("horn", "q")
        bindings.bind_button("zoom", 2)
        bindings.reset()
        assert bindings.action_for_key("h") == "horn"
        assert bindings.action_for_button(2) == "doors_open"
        assert bindings.custom_buttons == {}
        assert bindings.profile.name == HOTAS


class TestLever:
    def test_stepping_up_through_the_power_notches(self):
        lever = Lever(traction_notches=4, brake_notches=5)
        values = []
        for _ in range(5):
            lever.step(+1)
            values.append(lever.value)
        assert values == pytest.approx([0.25, 0.5, 0.75, 1.0, 1.0])
        assert lever.notch == 4

    def test_stepping_down_through_the_brake_notches(self):
        lever = Lever(traction_notches=4, brake_notches=5)
        values = []
        for _ in range(6):
            lever.step(-1)
            values.append(lever.value)
        assert values == pytest.approx([-0.2, -0.4, -0.6, -0.8, -1.0, -1.0])
        assert lever.notch == -5

    def test_from_power_through_neutral_to_brake(self):
        lever = Lever(traction_notches=2, brake_notches=2)
        lever.set_notch(1)
        lever.step(-1)
        assert lever.value == 0.0 and lever.notch == 0
        lever.step(-1)
        assert lever.value == pytest.approx(-0.5)
        lever.step(+1)
        assert lever.value == 0.0

    def test_stepping_from_between_two_notches(self):
        lever = Lever(traction_notches=4, brake_notches=5)
        lever.set(0.6)  # the mouse left it between T2 and T3
        lever.step(+1)
        assert lever.value == pytest.approx(0.75)
        lever.set(0.6)
        lever.step(-1)
        assert lever.value == pytest.approx(0.5)
        lever.set(-0.5)  # between B2 and B3
        lever.step(-1)
        assert lever.value == pytest.approx(-0.6)
        lever.set(-0.5)
        lever.step(+1)
        assert lever.value == pytest.approx(-0.4)

    def test_set_and_neutral(self):
        lever = Lever()
        lever.set(7.0)
        assert lever.value == 1.0
        lever.set(-7.0)
        assert lever.value == -1.0
        lever.neutral()
        assert lever.value == 0.0

    def test_a_throttle_parked_at_full_power_is_ignored(self):
        lever = Lever()
        assert lever.from_axis(1.0) is False
        assert lever.value == 0.0, "the train must not shoot off when the game starts"
        assert lever.from_axis(0.4) is False
        assert lever.from_axis(0.0) is True, "back in the middle: now it counts"
        assert lever.from_axis(0.4) is True
        assert lever.value == pytest.approx(0.4)

    def test_a_throttle_at_brake_works_at_once(self):
        lever = Lever()
        assert lever.from_axis(-0.7) is True
        assert lever.value == pytest.approx(-0.7)
        assert lever.from_axis(0.9) is True
        assert lever.value == pytest.approx(0.9)


class TestAxisFinder:
    def hold(self, finder, values, seconds):
        result = None
        for _ in range(round(seconds * 60)):
            result = finder.update(values, 1 / 60) or result
        return result

    def test_an_axis_that_only_rests_at_its_end_is_not_taken(self):
        finder = AxisFinder(hold=0.5)
        assert self.hold(finder, [0.0, -1.0, 0.0], 2.0) is None

    def test_the_axis_that_was_pushed_and_held_is_found(self):
        finder = AxisFinder(hold=0.5)
        self.hold(finder, [0.0, -1.0, 0.1], 0.2)
        assert self.hold(finder, [0.0, -1.0, -1.0], 0.3) is None, "not held long enough yet"
        assert self.hold(finder, [0.0, -1.0, -1.0], 0.4) == (2, True)

    def test_the_direction_is_noticed(self):
        finder = AxisFinder(hold=0.2)
        self.hold(finder, [0.0, 0.0], 0.1)
        assert self.hold(finder, [0.95, 0.0], 0.5) == (0, False)

    def test_passing_through_does_not_count(self):
        finder = AxisFinder(hold=0.5)
        self.hold(finder, [1.0], 0.1)
        assert self.hold(finder, [-1.0], 0.2) is None
        assert self.hold(finder, [0.0], 0.2) is None
        assert self.hold(finder, [1.0], 0.7) == (0, False), "moved away and came back"

    def test_a_different_number_of_axes_starts_again(self):
        finder = AxisFinder(hold=0.2)
        self.hold(finder, [0.0, 0.0], 0.1)
        assert self.hold(finder, [1.0, 0.0, 0.0], 0.5) is None, "a new joystick: first reading"
