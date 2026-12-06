"""Tests for the door state machine."""

import pytest

from metrosim.core.doors import Doors, DoorState

DT = 0.05


def advance(doors: Doors, seconds: float) -> list[str]:
    happened = []
    for _ in range(round(seconds / DT)):
        happened.extend(doors.update(DT))
    return happened


@pytest.fixture
def doors():
    return Doors(open_time=2.0, close_time=2.0, warning_time=1.0)


def test_doors_start_closed(doors):
    assert doors.is_closed and not doors.is_open
    assert doors.progress == 0.0


def test_full_cycle(doors):
    assert doors.open()
    assert doors.state is DoorState.OPENING
    assert advance(doors, 1.0) == []
    assert not doors.is_open
    assert advance(doors, 1.1) == ["doors_opened"]
    assert doors.is_open and doors.progress == 1.0

    assert doors.close()
    assert doors.state is DoorState.WARNING
    assert doors.is_open, "during the buzzer the doors are still open"
    assert advance(doors, 1.1) == ["doors_closing"]
    assert doors.state is DoorState.CLOSING
    assert advance(doors, 2.1) == ["doors_closed"]
    assert doors.is_closed


def test_cannot_close_what_is_not_open(doors):
    assert not doors.close()
    doors.open()
    assert not doors.close(), "still opening"


def test_opening_twice_does_nothing(doors):
    assert doors.open()
    assert not doors.open()
    advance(doors, 2.1)
    assert not doors.open()


def test_open_duration_counts_only_while_open(doors):
    doors.open()
    advance(doors, 2.1)
    advance(doors, 5.0)
    assert doors.open_duration == pytest.approx(5.0, abs=0.2)
    doors.close()
    advance(doors, 1.0)  # the buzzer still counts
    assert doors.open_duration == pytest.approx(6.0, abs=0.2)
    advance(doors, 3.0)
    assert doors.open_duration == pytest.approx(6.0, abs=0.2)
    doors.reset_stop()
    assert doors.open_duration == 0.0


def test_block_reopens_closing_doors(doors):
    doors.open()
    advance(doors, 2.1)
    assert not doors.block(), "nothing to block while open"
    doors.close()
    advance(doors, 1.6)
    assert doors.state is DoorState.CLOSING
    assert doors.block()
    assert doors.state is DoorState.OPENING
    assert "doors_opened" in advance(doors, 2.1)


def test_can_board_until_the_doors_are_half_shut(doors):
    doors.open()
    advance(doors, 2.1)
    assert doors.can_board
    doors.close()
    assert doors.can_board
    advance(doors, 1.3)
    assert doors.can_board, "the leaves have only just started to move"
    advance(doors, 1.2)
    assert not doors.can_board


def test_doors_can_reopen_while_the_buzzer_sounds(doors):
    doors.open()
    advance(doors, 2.1)
    doors.close()
    assert doors.open()
    assert "doors_opened" in advance(doors, 0.2)
