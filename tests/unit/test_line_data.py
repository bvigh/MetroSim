"""Tests for the line and train files that ship with the game."""

import re

import pytest

from metrosim.core.line import (
    build_line,
    definite_article,
    line_files,
    load_line,
    load_trains,
    read_line_file,
)
from metrosim.core.schedule import build_timetable

LINE_IDS = sorted(line_files())
HEX_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def test_the_game_ships_with_real_lines():
    assert {"budapest_m1", "budapest_m2"} <= set(LINE_IDS)


@pytest.mark.parametrize("line_id", LINE_IDS)
@pytest.mark.parametrize("reverse", [False, True], ids=["forward", "reverse"])
class TestEveryLine:
    def test_it_loads_and_makes_sense(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        assert line.id == line_id
        assert len(line.stations) >= 2
        names = [station.name for station in line.stations]
        assert len(set(names)) == len(names), "station names must be unique"
        assert HEX_COLOUR.match(line.color) and HEX_COLOUR.match(line.text_color)
        assert line.city and line.theme
        assert 20 <= line.speed_limit_kmh <= 120
        assert line.train.max_speed_kmh >= line.speed_limit_kmh

    def test_platforms_are_long_enough_for_the_train(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        for station in line.stations:
            low, high = station.stop_window(line.train.length)
            assert high - low >= 5.0, station

    def test_speed_restrictions_and_scenery_are_on_the_line(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        for zone in [*line.zones, *line.scenery]:
            assert 0.0 <= zone.start < zone.end <= line.length + 200.0, zone
        for zone in line.zones:
            assert 10 <= zone.limit_kmh <= line.speed_limit_kmh, zone

    def test_the_timetable_is_plausible(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        timetable = build_timetable(line)
        for index in range(1, len(line.stations)):
            run = timetable.arrival(index) - timetable.departure(index - 1)
            distance = line.stations[index].position - line.stations[index - 1].position
            average_kmh = distance / run * 3.6
            assert 12 < average_kmh < line.speed_limit_kmh, (line.stations[index], average_kmh)

    def test_there_is_a_signal_after_every_platform(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        exits = [signal for signal in line.signals if signal.kind == "exit"]
        assert len(exits) == len(line.stations) - 1

    def test_announcements_can_be_made(self, line_id, reverse):
        line = load_line(line_id, reverse=reverse)
        for kind in ("next", "arrived", "terminus", "doors_closing"):
            text = line.announcement(kind, line.stations[1])
            assert text and "{" not in text, (kind, text)
        assert line.stations[1].name in line.announcement("next", line.stations[1])


@pytest.mark.parametrize("line_id", LINE_IDS)
def test_line_files_say_where_their_numbers_come_from(line_id):
    data = read_line_file(line_files()[line_id])
    assert data.get("sources"), "list the sources of the station data"
    assert data.get("description") and data.get("long_name")
    assert data["train"] in load_trains()


@pytest.mark.parametrize("train_id", sorted(load_trains()))
def test_trains(train_id):
    train = load_trains()[train_id]
    assert train.name and train.cars >= 1
    assert 20 <= train.length <= 160
    assert len(train.door_offsets()) == train.cars * train.doors_per_car
    assert train.comfort_acceleration <= train.max_acceleration <= 1.5
    assert train.comfort_brake <= train.max_brake < train.emergency_brake
    for key in ("body", "roof", "window"):
        assert HEX_COLOUR.match(train.style[key]), (train_id, key)


class TestBudapest:
    def test_m1(self):
        line = load_line("budapest_m1")
        names = [station.name for station in line.stations]
        assert len(names) == 11
        assert (names[0], names[1], names[-1]) == (
            "Vörösmarty tér",
            "Deák Ferenc tér",
            "Mexikói út",
        )
        assert line.terminus.position - line.origin.position == pytest.approx(4175, abs=1)
        assert line.train.id == "ganz_mfav" and line.train.length == pytest.approx(29.55, abs=0.1)
        assert line.speed_limit_kmh == 50

    def test_m2(self):
        line = load_line("budapest_m2")
        names = [station.name for station in line.stations]
        assert len(names) == 11
        assert (names[0], names[4], names[-1]) == (
            "Déli pályaudvar",
            "Deák Ferenc tér",
            "Örs vezér tere",
        )
        assert line.terminus.position - line.origin.position == pytest.approx(10044, abs=1)
        assert line.train.length == pytest.approx(100.15, abs=0.1)

    def test_m2_comes_into_daylight_at_the_eastern_end(self):
        line = load_line("budapest_m2")
        assert line.scenery_at(line.station_named("Astoria").center) == "tunnel"
        assert line.scenery_at(line.station_named("Pillangó utca").center) == "surface"
        assert line.scenery_at(line.terminus.center) == "surface"
        back = load_line("budapest_m2", reverse=True)
        assert back.scenery_at(back.origin.center) == "surface"
        assert back.scenery_at(back.terminus.center) == "tunnel"

    def test_the_other_direction(self):
        line = load_line("budapest_m2", reverse=True)
        assert line.origin.name == "Örs vezér tere" and line.direction_name == "Déli pályaudvar"
        slow = line.speed_limit_kmh_at(line.origin.position + 50)
        assert slow == 40, "the crossover at Örs vezér tere"

    def test_driving_only_a_part(self):
        line = load_line("budapest_m2", start="Deák Ferenc tér", end="Keleti pályaudvar")
        assert [station.name for station in line.stations] == [
            "Deák Ferenc tér",
            "Astoria",
            "Blaha Lujza tér",
            "Keleti pályaudvar",
        ]
        assert line.zones == [], "restrictions elsewhere on the line are left out"

    def test_stations_keep_their_own_look(self):
        m1 = load_line("budapest_m1")
        assert m1.style["kind"] == "historic"
        assert m1.station_named("Opera").style["column"] == "#4A2C1D"
        assert m1.station_named("Deák Ferenc tér").style["kind"] == "box"
        assert m1.station_named("Oktogon").style == {}, "the standard look of the line"


class TestHungarianArticles:
    @pytest.mark.parametrize(
        ("name", "article"),
        [
            ("Astoria", "az"),
            ("Opera", "az"),
            ("Örs vezér tere", "az"),
            ("Deák Ferenc tér", "a"),
            ("Széll Kálmán tér", "a"),
            ("Hősök tere", "a"),
        ],
    )
    def test_a_or_az(self, name, article):
        assert definite_article(name, "hu") == article

    def test_other_languages_have_none(self):
        assert definite_article("Bastille", "fr") == ""
        assert definite_article("", "hu") == ""

    def test_announcements(self):
        line = load_line("budapest_m2")
        assert line.announcement("next", line.station_named("Astoria")) == "Az Astoria következik."
        assert (
            line.announcement("next", line.station_named("Deák Ferenc tér"))
            == "A Deák Ferenc tér következik."
        )
        assert line.announcement("welcome").endswith("az Örs vezér tere felé.")
        assert line.announcement("no_such_announcement") == ""

    def test_unknown_placeholders_are_left_alone(self):
        data = {
            "id": "x",
            "name": "X",
            "train": {"name": "T"},
            "stations": [{"name": "A"}, {"name": "B", "distance": 500}],
            "announcements": {"next": "Next: {station} ({mood})"},
        }
        line = build_line(data)
        assert line.announcement("next", line.terminus) == "Next: B ({mood})"
