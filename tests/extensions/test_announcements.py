"""Tests for the station announcements."""

from metrosim.extensions import announcements
from metrosim.testing import Playtest


def heard(play):
    return [event.text for event in play.events_named("announcement")]


def test_a_trip_on_the_m1():
    play = Playtest("budapest_m1", modules=[announcements], end="Bajcsy-Zsilinszky út")
    assert heard(play) == ["Üdvözöljük utasainkat! Ez az M1-es metró a Bajcsy-Zsilinszky út felé."]

    play.drive_to_next_station()
    assert heard(play)[1:] == [
        "Kérem, vigyázzanak, az ajtók záródnak!",
        "A Deák Ferenc tér következik.",
        "Deák Ferenc tér.",
    ]
    assert play.game.stage.announcement.text == "Deák Ferenc tér."

    play.drive_until(lambda: play.sim.finished)
    assert heard(play)[-2:] == [
        "A Bajcsy-Zsilinszky út, végállomás következik.",
        "Bajcsy-Zsilinszky út, végállomás. Viszontlátásra!",
    ]


def test_the_driver_can_repeat_the_announcement():
    play = Playtest("budapest_m2", modules=[announcements])
    play.press("doors_open")
    play.run(3)
    play.press("announce")
    assert heard(play)[-1] == "A Széll Kálmán tér következik."


def test_blocked_doors_get_an_announcement_where_the_line_has_one():
    play = Playtest("budapest_m2", modules=[announcements])
    play.game.emit("doors_blocked", station=play.game.station)
    assert heard(play)[-1] == "Kérem, hagyja el a biztonsági sávot!"

    # The M1 has no such text - nothing is said there.
    play = Playtest("budapest_m1", modules=[announcements])
    before = heard(play)
    play.game.emit("doors_blocked", station=play.game.station)
    assert heard(play) == before


def test_announcements_fade_after_a_while():
    play = Playtest("budapest_m2", modules=[announcements])
    assert play.game.stage.announcement is not None
    play.run(12)
    assert play.game.stage.announcement is None


def test_lines_without_announcements_stay_quiet():
    play = Playtest(modules=[announcements])
    play.drive_to_next_station()
    assert heard(play) == []
    assert play.game.announce("") is None
