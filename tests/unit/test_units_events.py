"""Tests for the small helpers: units and the event system."""

import pytest

from metrosim.core.events import ALL_EVENTS, Event, EventBus
from metrosim.core.units import (
    approach,
    clamp,
    format_clock,
    format_delta,
    kmh_to_ms,
    ms_to_kmh,
)


class TestUnits:
    def test_speed_conversion_round_trip(self):
        assert kmh_to_ms(36) == pytest.approx(10.0)
        assert ms_to_kmh(kmh_to_ms(72.5)) == pytest.approx(72.5)

    def test_clamp(self):
        assert clamp(5, 0, 1) == 1
        assert clamp(-5, 0, 1) == 0
        assert clamp(0.4, 0, 1) == 0.4

    def test_approach_never_overshoots(self):
        assert approach(0.0, 1.0, 0.3) == pytest.approx(0.3)
        assert approach(0.9, 1.0, 0.3) == 1.0
        assert approach(1.0, 0.0, 0.3) == pytest.approx(0.7)
        assert approach(0.1, 0.0, 0.3) == 0.0

    def test_format_clock(self):
        assert format_clock(8 * 3600 + 3 * 60 + 27) == "08:03:27"
        assert format_clock(24 * 3600 + 5) == "00:00:05"

    def test_format_delta(self):
        assert format_delta(72) == "+1:12"
        assert format_delta(-5) == "-0:05"
        assert format_delta(0) == "+0:00"


class TestEvent:
    def test_data_is_read_like_attributes(self):
        event = Event("doors_opened", 12.5, station="Opera", first_time=True)
        assert event.name == "doors_opened"
        assert event.time == 12.5
        assert event.station == "Opera"
        assert event.first_time is True

    def test_missing_data_gives_a_helpful_error(self):
        event = Event("doors_opened", station="Opera")
        with pytest.raises(AttributeError, match="station"):
            _ = event.platform

    def test_get_with_default(self):
        event = Event("horn")
        assert event.get("loud", False) is False


class TestEventBus:
    def test_handlers_receive_their_events(self):
        bus = EventBus()
        seen = []
        bus.subscribe("ping", seen.append)
        bus.emit("ping", value=1)
        bus.emit("pong", value=2)
        assert [event.value for event in seen] == [1]

    def test_wildcard_receives_everything(self):
        bus = EventBus()
        seen = []
        bus.subscribe(ALL_EVENTS, lambda event: seen.append(event.name))
        bus.emit("a")
        bus.emit("b")
        assert seen == ["a", "b"]

    def test_unsubscribe_and_unsubscribe_owner(self):
        bus = EventBus()
        seen = []
        owner = object()
        bus.subscribe("a", seen.append, owner=owner)
        bus.subscribe("b", seen.append, owner=owner)
        bus.subscribe("a", seen.append)
        bus.unsubscribe_owner(owner)
        bus.emit("a")
        bus.emit("b")
        assert len(seen) == 1
        bus.unsubscribe("a", seen.append)
        bus.emit("a")
        assert len(seen) == 1

    def test_handler_may_unsubscribe_itself_while_running(self):
        bus = EventBus()
        calls = []

        def once(event):
            calls.append(event)
            bus.unsubscribe("a", once)

        bus.subscribe("a", once)
        bus.emit("a")
        bus.emit("a")
        assert len(calls) == 1

    def test_errors_propagate_without_an_error_handler(self):
        bus = EventBus()
        bus.subscribe("a", lambda event: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            bus.emit("a")

    def test_error_handler_catches_and_other_handlers_still_run(self):
        bus = EventBus()
        problems = []
        seen = []
        bus.error_handler = lambda handler, event, error: problems.append(error)
        bus.subscribe("a", lambda event: 1 / 0)
        bus.subscribe("a", seen.append)
        bus.emit("a")
        assert len(problems) == 1 and isinstance(problems[0], ZeroDivisionError)
        assert len(seen) == 1

    def test_history_last_and_count(self):
        bus = EventBus()
        bus.clock = lambda: 42.0
        bus.emit("a", n=1)
        bus.emit("a", n=2)
        assert bus.count("a") == 2
        assert bus.last("a").n == 2
        assert bus.last("a").time == 42.0
        assert bus.last("zzz") is None
