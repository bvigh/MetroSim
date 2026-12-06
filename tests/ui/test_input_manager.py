"""Tests for reading the keyboard and the joystick."""

import pygame
import pytest

from metrosim.input.bindings import Bindings
from metrosim.input.manager import REPEAT_DELAY, REPEAT_INTERVAL, InputManager

from .conftest import HOTAS, FakeJoystick, key_down, key_up

pytestmark = pytest.mark.ui


def button(number: int, down: bool = True) -> pygame.event.Event:
    kind = pygame.JOYBUTTONDOWN if down else pygame.JOYBUTTONUP
    return pygame.event.Event(kind, button=number, instance_id=7)


def axis(number: int, value: float) -> pygame.event.Event:
    return pygame.event.Event(pygame.JOYAXISMOTION, axis=number, value=value, instance_id=7)


def hat(x: int, y: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.JOYHATMOTION, hat=0, value=(x, y), instance_id=7)


@pytest.fixture
def keys():
    pygame.init()
    yield InputManager(Bindings())
    pygame.quit()


@pytest.fixture
def stick(keys):
    """An input manager with a (pretend) T.Flight Hotas X plugged in."""
    keys._connect(FakeJoystick())
    return keys


class TestKeyboard:
    def test_a_key_triggers_its_action_once(self, keys):
        assert keys.handle(key_down(pygame.K_o)) == ["doors_open"]
        assert keys.handle(key_down(pygame.K_o)) == [], "the key is only repeating"
        keys.handle(key_up(pygame.K_o))
        assert keys.handle(key_down(pygame.K_o)) == ["doors_open"]

    def test_keys_without_a_job(self, keys):
        assert keys.handle(key_down(pygame.K_q)) == []
        assert keys.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(1, 1))) == []

    def test_the_lever_moves_in_notches(self, keys):
        keys.handle(key_down(pygame.K_UP))
        keys.handle(key_up(pygame.K_UP))
        assert keys.lever.notch == 1
        keys.handle(key_down(pygame.K_s))
        keys.handle(key_up(pygame.K_s))
        keys.handle(key_down(pygame.K_DOWN))
        assert keys.lever.notch == -1
        assert keys.handle(key_down(pygame.K_x)) == ["lever_neutral"]
        assert keys.lever.value == 0.0

    def test_holding_a_lever_key_repeats(self, keys):
        keys.handle(key_down(pygame.K_DOWN))
        assert keys.lever.notch == -1
        keys.update(REPEAT_DELAY - 0.02)
        assert keys.lever.notch == -1, "not yet"
        keys.update(0.04)
        assert keys.lever.notch == -2
        keys.update(REPEAT_INTERVAL + 0.01)
        assert keys.lever.notch == -3
        keys.handle(key_up(pygame.K_DOWN))
        keys.update(1.0)
        assert keys.lever.notch == -3, "released: it stays where it is"

    def test_walking(self, keys):
        keys.handle(key_down(pygame.K_RIGHT))
        keys.update(0.02)
        assert keys.walk == 1.0
        keys.handle(key_down(pygame.K_LEFT))
        keys.update(0.02)
        assert keys.walk == 0.0, "both directions cancel out"
        keys.handle(key_up(pygame.K_RIGHT))
        keys.update(0.02)
        assert keys.walk == -1.0
        keys.handle(key_up(pygame.K_LEFT))
        keys.update(0.02)
        assert keys.walk == 0.0

    def test_the_action_key_is_held(self, keys):
        assert keys.handle(key_down(pygame.K_SPACE)) == ["action"]
        assert keys.action is True
        keys.handle(key_up(pygame.K_SPACE))
        assert keys.action is False

    def test_nothing_stays_pressed_when_the_window_loses_the_focus(self, keys):
        keys.handle(key_down(pygame.K_SPACE))
        keys.handle(key_down(pygame.K_RIGHT))
        keys.handle(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        keys.update(0.02)
        assert keys.action is False and keys.walk == 0.0

    def test_release_all(self, keys):
        keys.handle(key_down(pygame.K_SPACE))
        keys.handle(key_down(pygame.K_UP))
        keys.release_all()
        keys.update(1.0)
        assert keys.action is False and keys.lever.notch == 1

    def test_hints_show_the_keys(self, keys):
        assert keys.device == "keyboard"
        assert keys.hint("doors_open") == "O"
        assert keys.is_game_button("doors_open") and not keys.is_game_button("zoom")

    def test_joystick_events_without_a_joystick_are_ignored(self, keys):
        assert keys.handle(button(2)) == []
        assert keys.joystick_name == ""


class TestJoystick:
    def test_plugging_in(self, stick):
        assert stick.joystick_name == HOTAS
        assert stick.bindings.profile.lever_axis.axis == 2
        assert stick.note == f"Joystick: {HOTAS}"

    def test_a_hotas_in_ps3_mode_gets_a_warning(self, keys):
        keys._connect(FakeJoystick(axes=4))
        assert '"PC"' in keys.note

    def test_only_the_first_joystick_is_used(self, stick):
        stick._connect(FakeJoystick(name="Second stick"))
        assert stick.joystick_name == HOTAS

    def test_buttons(self, stick):
        assert stick.handle(button(2)) == ["doors_open"]
        assert stick.device == "joystick"
        assert stick.hint("doors_open") == "B3"
        assert stick.hint("zoom") == "Z", "no button for it: the key is shown"
        assert stick.handle(button(31)) == []

    def test_the_trigger_is_the_action_button(self, stick):
        assert stick.handle(button(0)) == ["action"]
        assert stick.action is True
        stick.handle(button(0, down=False))
        assert stick.action is False

    def test_the_throttle_moves_the_lever(self, stick):
        stick.handle(axis(2, 0.0))
        stick.handle(axis(2, -1.0))
        assert stick.lever.value == pytest.approx(1.0), "pushed forward: full power"
        stick.handle(axis(2, 1.0))
        assert stick.lever.value == pytest.approx(-1.0), "pulled back: full brake"
        stick.handle(axis(2, 0.05))
        assert stick.lever.value == 0.0, "the notch in the middle"

    def test_a_throttle_parked_at_power_waits_for_neutral(self, stick):
        stick.handle(axis(2, -0.9))
        assert stick.lever.value == 0.0 and stick.lever.armed is False
        stick.handle(axis(2, 0.0))
        stick.handle(axis(2, -0.9))
        assert stick.lever.value > 0.8

    def test_the_stick_walks(self, stick):
        stick.handle(axis(0, 0.9))
        stick.update(0.02)
        assert stick.walk > 0.8
        stick.handle(axis(0, 0.1))
        stick.update(0.02)
        assert stick.walk == 0.0, "inside the dead zone"
        stick.handle(axis(1, 1.0))
        stick.update(0.02)
        assert stick.walk == 0.0, "forward and back do nothing"

    def test_the_hat_walks_or_answers(self, stick):
        assert stick.handle(hat(1, 0)) == []
        stick.update(0.02)
        assert stick.walk == 1.0
        stick.handle(hat(0, 0))
        stick.choosing = True
        assert stick.handle(hat(0, 1)) == ["choice_1"]
        assert stick.handle(hat(1, 0)) == ["choice_2"]
        assert stick.handle(hat(0, -1)) == ["choice_3"]
        assert stick.handle(hat(-1, 0)) == ["choice_4"]
        assert stick.handle(hat(0, 0)) == []
        stick.update(0.02)
        assert stick.walk == 0.0

    def test_the_keyboard_still_works(self, stick):
        stick.handle(button(2))
        assert stick.handle(key_down(pygame.K_c)) == ["doors_close"]
        assert stick.device == "keyboard"
        assert stick.hint("doors_open") == "O"

    def test_unplugging(self, stick):
        stick.handle(button(0))
        stick.handle(axis(0, 1.0))
        stick.handle(pygame.event.Event(pygame.JOYDEVICEREMOVED, instance_id=7))
        stick.update(0.02)
        assert stick.joystick is None and stick.device == "keyboard"
        assert stick.walk == 0.0 and stick.action is False, "nothing stays pressed"
        assert "unplugged" in stick.note
        assert stick.handle(button(2)) == []
