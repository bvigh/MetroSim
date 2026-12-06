"""Tests for lines: building them from data, speed limits, signals."""

import pytest

from metrosim.core.line import (
    LEAD_IN,
    PLATFORM_SLACK,
    STOP_MARGIN,
    Line,
    Station,
    build_line,
    slugify,
)
from metrosim.core.train import TrainSpec
from metrosim.testing import make_line

TRAIN = {"id": "t", "name": "Test", "cars": 3, "car_length": 16.0}


def data(**overrides):
    base = {
        "id": "demo",
        "name": "D1",
        "city": "Demo City",
        "speed_limit": 60,
        "train": dict(TRAIN),
        "stations": [
            {"name": "Déli pályaudvar", "distance": 0},
            {"name": "Széll Kálmán tér", "distance": 500},
            {"name": "Batthyány tér", "distance": 900},
            {"name": "Kossuth Lajos tér", "distance": 700},
        ],
    }
    base.update(overrides)
    return base


class TestSlugify:
    @pytest.mark.parametrize(
        ("name", "slug"),
        [
            ("Déli pályaudvar", "deli_palyaudvar"),
            ("Örs vezér tere", "ors_vezer_tere"),
            ("Champs-Élysées – Clemenceau", "champs_elysees_clemenceau"),
            ("II. János Pál pápa tér", "ii_janos_pal_papa_ter"),
        ],
    )
    def test_names_become_safe_identifiers(self, name, slug):
        assert slugify(name) == slug


class TestStation:
    def test_stop_marker_is_near_the_front_end_of_the_platform(self):
        station = Station("X", center=500.0, platform_length=100.0)
        assert station.platform_start == 450.0
        assert station.platform_end == 550.0
        assert station.position == 550.0 - STOP_MARGIN

    def test_stop_window_keeps_the_whole_train_at_the_platform(self):
        station = Station("X", center=500.0, platform_length=100.0)
        low, high = station.stop_window(train_length=90.0)
        assert low == 540.0 and high == 550.0
        assert low <= station.position <= high

    def test_contains(self):
        station = Station("X", center=500.0, platform_length=100.0)
        assert station.contains(451) and station.contains(549)
        assert not station.contains(449) and not station.contains(551)


class TestBuildLine:
    def test_stations_keep_their_distances(self):
        line = build_line(data())
        centres = [station.center for station in line.stations]
        gaps = [after - before for before, after in zip(centres, centres[1:], strict=False)]
        assert gaps == [500, 900, 700]
        assert [station.index for station in line.stations] == [0, 1, 2, 3]

    def test_first_platform_starts_after_the_lead_in(self):
        line = build_line(data())
        assert line.origin.platform_start == pytest.approx(LEAD_IN)
        assert line.length > line.terminus.platform_end

    def test_platforms_are_long_enough_for_the_train(self):
        line = build_line(data(platform_length=10))
        for station in line.stations:
            assert station.platform_length >= line.train.length + PLATFORM_SLACK

    def test_longer_real_platforms_are_kept(self):
        line = build_line(data(platform_length=120))
        assert all(station.platform_length == 120 for station in line.stations)

    def test_termini_are_marked(self):
        line = build_line(data())
        assert [station.is_terminus for station in line.stations] == [True, False, False, True]
        assert line.direction_name == "Kossuth Lajos tér"

    def test_reverse_mirrors_names_and_distances(self):
        line = build_line(data(), reverse=True)
        assert [station.name for station in line.stations] == [
            "Kossuth Lajos tér",
            "Batthyány tér",
            "Széll Kálmán tér",
            "Déli pályaudvar",
        ]
        centres = [station.center for station in line.stations]
        gaps = [after - before for before, after in zip(centres, centres[1:], strict=False)]
        assert gaps == [700, 900, 500]

    def test_a_part_of_the_line_by_name_or_index(self):
        by_name = build_line(data(), start="Széll Kálmán tér", end="Kossuth Lajos tér")
        assert [station.name for station in by_name.stations] == [
            "Széll Kálmán tér",
            "Batthyány tér",
            "Kossuth Lajos tér",
        ]
        assert by_name.stations[1].center - by_name.stations[0].center == 900
        by_index = build_line(data(), start=1, end=2)
        assert len(by_index.stations) == 2
        accent_free = build_line(data(), start="szell kalman ter")
        assert accent_free.origin.name == "Széll Kálmán tér"

    def test_part_of_a_reversed_line(self):
        line = build_line(data(), reverse=True, start="Batthyány tér")
        assert [station.name for station in line.stations] == [
            "Batthyány tér",
            "Széll Kálmán tér",
            "Déli pályaudvar",
        ]
        assert line.stations[1].center - line.stations[0].center == 900

    def test_end_before_start_is_an_error(self):
        with pytest.raises(ValueError, match="after the start"):
            build_line(data(), start=2, end=1)

    def test_unknown_station_is_an_error(self):
        with pytest.raises(KeyError, match="Nowhere"):
            build_line(data(), start="Nowhere")

    def test_a_line_needs_two_stations(self):
        with pytest.raises(ValueError, match="two stations"):
            build_line(data(stations=[{"name": "Lonely"}]))

    def test_stations_too_close_together_are_rejected(self):
        stations = [{"name": "A", "distance": 0}, {"name": "B", "distance": 60}]
        with pytest.raises(ValueError, match="too close"):
            build_line(data(stations=stations))

    def test_train_can_be_looked_up_by_name(self):
        trains = {"big": TrainSpec(id="big", name="Big", cars=6)}
        line = build_line(data(train="big"), trains)
        assert line.train.cars == 6
        with pytest.raises(KeyError, match="unknown train"):
            build_line(data(train="missing"), trains)

    def test_unknown_train_setting_is_reported(self):
        with pytest.raises(ValueError, match="wheels"):
            build_line(data(train={"id": "x", "name": "X", "wheels": 8}))

    def test_station_options(self):
        stations = [
            {"name": "A", "distance": 0, "popularity": 2.0, "dwell": 30},
            {"name": "B", "distance": 500, "style": {"accent": "#ff0000"}},
        ]
        line = build_line(data(stations=stations, dwell=15))
        assert line.stations[0].popularity == 2.0
        assert line.stations[0].dwell == 30
        assert line.stations[1].dwell == 15
        assert line.stations[1].style == {"accent": "#ff0000"}


class TestLookups:
    def test_station_named_ignores_case_and_accents(self):
        line = build_line(data())
        assert line.station_named("batthyany TER").index == 2
        with pytest.raises(KeyError):
            line.station_named("Nope")

    def test_station_at_and_next_station(self):
        line = build_line(data())
        second = line.stations[1]
        assert line.station_at(second.center) is second
        assert line.station_at(second.platform_end + 50) is None
        assert line.next_station(second.position - 1) is second
        assert line.next_station(second.position + 1) is line.stations[2]
        assert line.next_station(line.length) is None


class TestSpeedLimits:
    def test_default_limit(self):
        line = build_line(data())
        assert line.speed_limit_kmh_at(300) == 60
        assert line.speed_limit_at(300) == pytest.approx(60 / 3.6)

    def test_restriction_between_two_stations(self):
        restrictions = [{"between": ["Széll Kálmán tér", "Batthyány tér"], "limit": 40}]
        line = build_line(data(restrictions=restrictions))
        first, second = line.stations[1], line.stations[2]
        middle = (first.platform_end + second.platform_start) / 2
        assert line.speed_limit_kmh_at(middle) == 40
        assert line.speed_limit_kmh_at(first.center) == 60
        assert line.speed_limit_kmh_at(second.center) == 60

    def test_restriction_around_a_station_is_mirrored_when_reversed(self):
        restrictions = [{"at": "Batthyány tér", "from": -200, "to": 50, "limit": 30}]
        forward = build_line(data(restrictions=restrictions))
        station = forward.station_named("Batthyány tér")
        assert forward.speed_limit_kmh_at(station.center - 150) == 30
        assert forward.speed_limit_kmh_at(station.center + 100) == 60

        backward = build_line(data(restrictions=restrictions), reverse=True)
        station = backward.station_named("Batthyány tér")
        assert backward.speed_limit_kmh_at(station.center + 150) == 30
        assert backward.speed_limit_kmh_at(station.center - 100) == 60

    def test_restrictions_outside_the_driven_part_are_dropped(self):
        restrictions = [{"at": "Déli pályaudvar", "limit": 20}]
        line = build_line(data(restrictions=restrictions), start=1)
        assert line.zones == []

    def test_limit_changes_ahead(self):
        restrictions = [{"between": ["Széll Kálmán tér", "Batthyány tér"], "limit": 40}]
        line = build_line(data(restrictions=restrictions))
        first, second = line.stations[1], line.stations[2]
        changes = line.limit_changes_ahead(first.center, 2000)
        assert changes == [(first.platform_end, 40), (second.platform_start, 60)]
        assert line.limit_changes_ahead(first.center, 10) == []

    def test_lowest_limit_ahead(self):
        restrictions = [{"between": ["Széll Kálmán tér", "Batthyány tér"], "limit": 40}]
        line = build_line(data(restrictions=restrictions))
        assert line.lowest_limit_ahead(line.origin.position, stations=1) == 60
        assert line.lowest_limit_ahead(line.origin.position, stations=2) == 40
        assert line.lowest_limit_ahead(line.stations[2].position + 10, stations=5) == 60


class TestSignals:
    def test_every_station_but_the_last_has_an_exit_signal(self):
        line = build_line(data())
        exits = [signal for signal in line.signals if signal.kind == "exit"]
        assert len(exits) == len(line.stations) - 1
        for signal, station in zip(exits, line.stations, strict=False):
            assert station.platform_end < signal.position < station.platform_end + 10

    def test_block_signals_fill_long_gaps(self):
        line = build_line(data(signal_spacing=300))
        blocks = [signal for signal in line.signals if signal.kind == "block"]
        assert blocks, "900 m between stations needs block signals"
        positions = [signal.position for signal in line.signals]
        assert positions == sorted(positions)
        for signal in blocks:
            assert line.station_at(signal.position) is None

    def test_all_signals_start_green(self):
        line = build_line(data())
        assert {signal.aspect for signal in line.signals} == {"green"}

    def test_next_signal_and_signals_between(self):
        line = build_line(data())
        first = line.signals[0]
        assert line.next_signal(0) is first
        assert line.next_signal(first.position) is line.signals[1]
        assert line.next_signal(line.length) is None
        assert line.signals_between(first.position - 1, first.position) == [first]
        assert line.signals_between(first.position, first.position + 0.1) == []


def test_make_line_helper_builds_a_usable_line():
    line = make_line(stations=3, distance=450, cars=2)
    assert isinstance(line, Line)
    assert len(line.stations) == 3
    assert line.train.cars == 2
    with pytest.raises(ValueError):
        make_line(stations=1)
