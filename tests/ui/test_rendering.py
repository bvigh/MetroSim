"""Tests for the drawing code: the side view, the top bar and the driver's desk."""

import pygame
import pytest

from metrosim.core.line import load_line, load_trains
from metrosim.core.sim import Simulation
from metrosim.testing import Playtest, make_line
from metrosim.ui import gfx
from metrosim.ui.assets import Assets, announcement_file_name
from metrosim.ui.desk import Desk
from metrosim.ui.hud import DIAGRAM_LEFT, DIAGRAM_RIGHT, MIN_GAP, Hud, distance_text, short_name
from metrosim.ui.layout import DESK, SIZE, STRIP, TOP, WORLD
from metrosim.ui.scenery import (
    BAY,
    CHUNK,
    SIGN_AT,
    Geometry,
    Scenery,
    sign_lines,
    sign_plaque,
    station_style,
)
from metrosim.ui.sprites import PERSON_HEIGHT
from metrosim.ui.train_art import TrainArt
from metrosim.ui.world import ZOOMS, WorldView

pytestmark = pytest.mark.ui

LINES = ["budapest_m1", "budapest_m2", "paris_m1"]


@pytest.fixture(autouse=True)
def screen():
    pygame.init()
    gfx.set_font_file(None)
    yield pygame.display.set_mode(SIZE)
    pygame.quit()


def colours(surface: pygame.Surface, rect: pygame.Rect, step: int = 16) -> set:
    return {
        tuple(surface.get_at((x, y)))[:3]
        for x in range(rect.left + 2, rect.right, step)
        for y in range(rect.top + 2, rect.bottom, step)
    }


class TestLayout:
    def test_the_four_areas_fill_the_screen(self):
        areas = [TOP, STRIP, WORLD, DESK]
        assert sum(area.height for area in areas) == SIZE[1]
        assert all(area.width == SIZE[0] for area in areas)
        for upper, lower in zip(areas, areas[1:], strict=False):
            assert upper.bottom == lower.top


class TestHelpers:
    def test_colours(self):
        assert gfx.rgb("#E41F18") == (228, 31, 24)
        assert gfx.rgb("fd0") == (255, 221, 0)
        assert gfx.rgb((1, 2, 3)) == (1, 2, 3)
        assert gfx.rgb("nonsense", (9, 9, 9)) == (9, 9, 9)
        assert gfx.rgb(None, (9, 9, 9)) == (9, 9, 9)
        assert gfx.mix((0, 0, 0), (100, 200, 50), 0.5) == (50, 100, 25)
        assert gfx.lighten((0, 0, 0), 1.0) == (255, 255, 255)
        assert gfx.darken((200, 200, 200), 1.0) == (0, 0, 0)
        assert gfx.readable_on((255, 221, 0)) == (20, 20, 20), "dark letters on yellow"
        assert gfx.readable_on((228, 31, 24)) == (255, 255, 255), "white letters on red"

    def test_text_is_wrapped_and_shortened(self):
        text = "one two three four five six seven eight nine ten"
        lines = gfx.wrap(text, 18, 150)
        assert len(lines) >= 2 and " ".join(lines) == text
        assert all(gfx.text_width(line, 18) <= 150 for line in lines)
        assert gfx.wrap("first\nsecond", 18, 500) == ["first", "second"]
        short = gfx.fit_text("Széll Kálmán tér is a long name", 18, 120)
        assert short.endswith("...") and gfx.text_width(short, 18) <= 120
        assert gfx.fit_text("Opera", 18, 120) == "Opera"

    def test_station_names_and_distances(self):
        assert short_name("Porte Maillot (Palais des Congrès)") == "Porte Maillot"
        assert short_name("Opera") == "Opera"
        assert distance_text(1234.5) == "1234 m"
        assert distance_text(12.34) == "12.3 m"
        assert distance_text(0.0) == "0.0 m"

    def test_announcement_file_names(self):
        assert announcement_file_name("A Deák Ferenc tér következik.") == (
            "a_deak_ferenc_ter_kovetkezik"
        )
        assert len(announcement_file_name("la " * 100)) <= 96
        # Paris says the name twice: a question on the way in, a statement at the platform.
        assert announcement_file_name("Bastille ?") == "bastille_q"
        assert announcement_file_name("Bastille.") == "bastille"


class TestAssets:
    def folder(self, tmp_path, name):
        folder = tmp_path / name
        for kind in ("sprites", "sounds", "announcements", "fonts"):
            (folder / kind).mkdir(parents=True)
        return folder

    def picture(self, path, colour):
        image = pygame.Surface((8, 8))
        image.fill(colour)
        pygame.image.save(image, str(path))

    def test_nothing_is_replaced_out_of_the_box(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assets = Assets()
        assert assets.sprite("cat") is None
        assert assets.sound_file("horn") is None
        assert assets.font_file() is None

    def test_files_are_found_by_name(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        self.picture(folder / "sprites" / "cat.png", (255, 0, 0))
        (folder / "sounds" / "horn.ogg").write_bytes(b"")
        (folder / "announcements" / "az_opera_kovetkezik.wav").write_bytes(b"")
        (folder / "fonts" / "game.ttf").write_bytes(b"")
        assets = Assets([folder])
        assert assets.sprite("cat").get_at((0, 0))[:3] == (255, 0, 0)
        assert assets.sound_file("Horn").name == "horn.ogg"
        assert assets.announcement_file("Az Opera következik.").name == "az_opera_kovetkezik.wav"
        assert assets.font_file().name == "game.ttf"
        assert assets.sprite("dog") is None

    def test_a_picture_for_one_state(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        self.picture(folder / "sprites" / "cat.png", (255, 0, 0))
        self.picture(folder / "sprites" / "cat_happy.png", (0, 255, 0))
        assets = Assets([folder])
        assert assets.sprite("cat", "happy").get_at((0, 0))[:3] == (0, 255, 0)
        assert assets.sprite("cat", "hungry").get_at((0, 0))[:3] == (255, 0, 0), "falls back"

    def test_a_question_falls_back_to_the_plain_recording(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        (folder / "announcements" / "bastille.ogg").write_bytes(b"")
        assets = Assets([folder])
        assert assets.announcement_file("Bastille ?").name == "bastille.ogg"
        (folder / "announcements" / "bastille_q.ogg").write_bytes(b"")
        assert assets.announcement_file("Bastille ?").name == "bastille_q.ogg"
        assert assets.announcement_file("Bastille.").name == "bastille.ogg"

    def test_later_folders_win(self, tmp_path):
        first, second = self.folder(tmp_path, "first"), self.folder(tmp_path, "second")
        self.picture(first / "sprites" / "cat.png", (255, 0, 0))
        self.picture(second / "sprites" / "cat.png", (0, 0, 255))
        assert Assets([first, second]).sprite("cat").get_at((0, 0))[:3] == (0, 0, 255)
        assert Assets([second, first]).sprite("cat").get_at((0, 0))[:3] == (255, 0, 0)

    def test_pictures_are_remembered_until_told_to_forget(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        assets = Assets([folder])
        assert assets.sprite("cat") is None
        self.picture(folder / "sprites" / "cat.png", (255, 0, 0))
        assert assets.sprite("cat") is None, "still remembered"
        assets.forget()
        assert assets.sprite("cat") is not None

    def test_a_damaged_picture_is_skipped(self, tmp_path, capsys):
        folder = self.folder(tmp_path, "mine")
        (folder / "sprites" / "cat.png").write_text("not a picture")
        assert Assets([folder]).sprite("cat") is None
        assert "Could not load" in capsys.readouterr().out

    def test_a_replacement_picture_is_drawn(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        self.picture(folder / "sprites" / "cat.png", (255, 0, 255))
        play = Playtest()
        cat = play.game.spawn("cat", play.sim.driver.x - 6.0)
        view = WorldView(play.sim, WORLD.size, assets=Assets([folder]))
        view.update(0.1)
        target = pygame.Surface(WORLD.size)
        view.draw(target)
        box = pygame.Rect(view.sx(cat.x) - 40, 0, 80, WORLD.height)
        assert (255, 0, 255) in colours(target, box.clip(target.get_rect()), step=2)

    def test_how_tall_a_picture_is_drawn(self, tmp_path):
        folder = self.folder(tmp_path, "mine")
        for kind in ("cat", "police", "unicorn"):
            self.picture(folder / "sprites" / f"{kind}.png", (255, 0, 255))
        play = Playtest()
        view = WorldView(play.sim, WORLD.size, assets=Assets([folder]))
        canvas = pygame.Surface((400, 400))

        def height(kind, **options):
            actor = play.game.spawn(kind, play.sim.driver.x - 6.0, **options)
            return 300 - view._paint_actor(canvas, actor, 200, 300, 1.0)

        ppm = view.g.ppm
        assert height("unicorn") == round(1.0 * ppm), "one metre unless told otherwise"
        assert height("unicorn", height=2.5) == round(2.5 * ppm)
        assert height("unicorn", size=2.0) == round(2.0 * ppm)
        assert height("police") == round(PERSON_HEIGHT * ppm), "as tall as the drawn people"
        assert height("cat") == round(0.8 * ppm), "a cat stays cat-sized"


class TestScenery:
    def test_style_of_a_station(self):
        line = load_line("budapest_m1")
        style = station_style(line, line.stations[0])
        assert style["power"] == "overhead" and style["header"] == "street"
        assert "wall" in station_style(make_line(), None), "defaults for a plain line"

    def test_the_line_is_cut_into_spans(self):
        line = load_line("budapest_m2")
        scenery = Scenery(line, Geometry(ZOOMS[0], WORLD.height, 240, 1.1))
        station = line.stations[1]
        assert scenery.span_at(station.center).kind == "station"
        assert scenery.span_at(station.center).station is station
        between = (line.stations[1].center + line.stations[2].center) / 2
        assert scenery.span_at(between).kind in ("tunnel", "surface", "open")
        spans = scenery.spans_between(line.origin.center, line.terminus.center)
        assert len(spans) >= 2 * len(line.stations) - 1
        assert all(a.end == pytest.approx(b.start) for a, b in zip(spans, spans[1:], strict=False))

    def test_a_bridge_is_painted_over_water(self):
        line = load_line("paris_m1")
        scenery = Scenery(line, Geometry(ZOOMS[0], WORLD.height, 240, 1.12))
        bridge = next(zone for zone in line.scenery if zone.kind == "bridge")
        middle = (bridge.start + bridge.end) / 2
        assert scenery.span_at(middle).kind == "bridge"
        assert scenery.span_at(bridge.start - 20).kind == "surface"

        def below_the_track(position: float) -> set:
            picture = scenery.foreground(int(position // CHUNK))
            strip = pygame.Rect(0, picture.get_height() - 30, picture.get_width(), 30)
            return colours(picture, strip, step=6)

        def blue(colour) -> bool:
            return colour[2] > colour[0] + 20 and colour[2] > colour[1]

        river = below_the_track(middle)
        assert sum(blue(colour) for colour in river) >= len(river) - 2, "but for a stone pier"
        assert not any(blue(colour) for colour in below_the_track(bridge.start - 30))

    @pytest.mark.parametrize(
        ("name", "lines"),
        [
            ("Opera", ["Opera"]),
            ("Vörösmarty tér", ["Vörösmarty tér"]),
            ("Bajcsy-Zsilinszky út", ["Bajcsy-Zsilinszky út"]),
            ("Charles de Gaulle – Étoile", ["Charles de Gaulle", "Étoile"]),
            ("Palais Royal - Musée du Louvre", ["Palais Royal", "Musée du Louvre"]),
            ("Franklin D. Roosevelt", ["Franklin D.", "Roosevelt"]),
            ("Esplanade de La Défense", ["Esplanade de", "La Défense"]),
            ("Supercalifragilistic", ["Supercalifragilistic"]),
        ],
    )
    def test_long_names_take_two_lines_on_a_plaque(self, name, lines):
        assert sign_lines(name) == lines

    @pytest.mark.parametrize("ppm", ZOOMS)
    def test_name_plaques_leave_room_for_each_other(self, ppm):
        geometry = Geometry(ppm, WORLD.height, 240, 1.12)
        for line_id in LINES:
            line = load_line(line_id)
            for station in line.stations:
                plaque = sign_plaque(geometry, station_style(line, station), station)
                if plaque is None:
                    continue
                width = plaque.get_width() / ppm
                assert width < BAY - 0.5, (station.name, width)
                assert SIGN_AT - width / 2 > -1.0, "it does not reach far into the bay before"
        m2 = load_line("budapest_m2")
        assert sign_plaque(geometry, station_style(m2, m2.origin), m2.origin) is None, "a band"
        short = load_line("paris_m1").station_named("Nation")
        long = load_line("paris_m1").station_named("Charles de Gaulle – Étoile")
        style = station_style(load_line("paris_m1"), None)
        one, two = sign_plaque(geometry, style, short), sign_plaque(geometry, style, long)
        assert two.get_height() >= one.get_height() + 8, "two lines of letters"
        assert tuple(one.get_at(one.get_rect().center))[:3] in {(24, 56, 132), (255, 255, 255)}

    def test_chunks_are_painted_once(self):
        line = make_line()
        scenery = Scenery(line, Geometry(ZOOMS[0], WORLD.height, 240, 1.1))
        first = scenery.background(3)
        assert first.get_width() == scenery.chunk_width == round(CHUNK * ZOOMS[0])
        assert scenery.background(3) is first
        assert scenery.foreground(3) is scenery.foreground(3)
        assert scenery.prepare(4) is True, "painted now"
        assert scenery.prepare(4) is False, "already there"


class TestTrainArt:
    @pytest.mark.parametrize("train_id", sorted(load_trains()))
    @pytest.mark.parametrize("ppm", ZOOMS)
    def test_every_train_can_be_drawn(self, train_id, ppm):
        spec = load_trains()[train_id]
        art = TrainArt(spec, Geometry(ppm, WORLD.height, 240, 1.1))
        target = pygame.Surface(WORLD.size)
        target.fill((1, 2, 3))
        for doors, dark in ((0.0, False), (0.5, True), (1.0, False)):
            art.draw(
                target,
                900,
                280,
                door_progress=doors,
                door_warning=dark,
                load=0.6,
                headlights=True,
                driver_in_cab=not dark,
                time=1.3,
                dark=dark,
            )
        assert len(colours(target, target.get_rect())) > 5
        assert art.height > art.floor > 0


class TestWorldView:
    @pytest.mark.parametrize("line_id", LINES)
    @pytest.mark.parametrize("ppm", ZOOMS)
    def test_every_part_of_every_line_can_be_drawn(self, line_id, ppm):
        sim = Simulation(load_line(line_id), seed=2)
        sim.start()
        view = WorldView(sim, WORLD.size, ppm=ppm)
        target = pygame.Surface(WORLD.size)
        line = sim.line
        position = line.origin.position
        while position < line.terminus.position + 60:
            sim.train.position = position
            view.update(0.5)
            view.draw(target)
            position += 55.0
        assert len(colours(target, target.get_rect())) > 10

    def test_the_camera_follows_the_cab(self):
        play = Playtest()
        view = WorldView(play.sim, WORLD.size)
        view.update(0.1)
        cab = view.sx(play.sim.train.position)
        assert 0.6 * WORLD.width < cab < 0.8 * WORLD.width
        assert view.is_visible(play.sim.train.position)
        assert not view.is_visible(play.sim.train.position + 500)
        assert view.width_m == pytest.approx(WORLD.width / ZOOMS[0])
        before = view.sx(play.sim.train.position)
        play.sim.train.position += 30.0
        for _ in range(240):
            view.update(1 / 60)
        assert abs(view.sx(play.sim.train.position) - before) < 40, "it caught up"

    def test_zooming(self):
        view = WorldView(Playtest().sim, WORLD.size)
        assert view.next_zoom() == ZOOMS[1]
        assert view.next_zoom() == ZOOMS[0]
        view.set_zoom(ZOOMS[1])
        assert view.width_m == pytest.approx(WORLD.width / ZOOMS[1])
        assert view.person_height() > 0 and view.platform_feet(0.5) > 0

    def test_everything_an_extension_can_put_on_the_stage(self):
        play = Playtest()
        game, sim = play.game, play.sim
        x = sim.driver.x
        kinds = ["cat", "fire", "police", "thief", "firefighter", "worker", "bomb", "ufo"]
        for number, kind in enumerate(kinds):
            actor = game.spawn(kind, x - 4.0 * number, label=kind.title())
            actor.say(f"I am a {kind}!")
        game.spawn("train", x + 60.0, lane="track", length=40.0)
        game.spawn("worker", x + 25.0, lane="track")
        for kind in ("smoke", "sparkle", "explosion", "water", "hearts", "confetti"):
            game.effect(kind, x - 3.0)
        game.effect("smoke", on_train=True)
        game.objective("Feed the cat", target=x - 8.0)
        game.speed_marker(40)
        game.add_signal(30.0, "red")
        game.shake(0.5)
        game.radio("Control here. Everything all right?", speaker="Control")
        game.announce("Mind the gap.")
        play.leave_cab()
        view = WorldView(sim, WORLD.size)
        target = pygame.Surface(WORLD.size)
        for _ in range(30):
            game.update(1 / 60)
            view.update(1 / 60)
            view.draw(target)
        assert not game.errors
        assert len(colours(target, target.get_rect())) > 30


class TestHud:
    @pytest.mark.parametrize("line_id", LINES)
    def test_the_line_diagram_keeps_the_order_and_a_minimum_gap(self, line_id):
        game = Playtest(line=load_line(line_id)).game
        hud = Hud(game)
        stations = game.sim.line.stations
        columns = [hud.diagram_x(station.position) for station in stations]
        assert columns[0] == DIAGRAM_LEFT
        assert columns[-1] == pytest.approx(DIAGRAM_RIGHT)
        gaps = [b - a for a, b in zip(columns, columns[1:], strict=False)]
        assert min(gaps) >= MIN_GAP - 0.01
        middle = (stations[0].position + stations[1].position) / 2
        assert columns[0] < hud.diagram_x(middle) < columns[1]
        assert hud.diagram_x(-100.0) == columns[0]
        assert hud.diagram_x(1e9) == columns[-1]

    def test_the_strip_shows_what_lies_ahead(self):
        play = Playtest()
        hud = Hud(play.game)
        train = play.sim.train.position
        assert STRIP.left < hud.strip_x(train) < STRIP.centerx, "the train is near the left"
        assert hud.strip_x(train + 100) > hud.strip_x(train)

    def test_everything_at_once(self, screen):
        play = Playtest()
        game = play.game
        hud = Hud(game, hint=lambda action: "X")
        game.radio("Control here.", speaker="Control")
        game.announce("Mind the gap.")
        game.objective("Call the police")
        game.sim.score.add(50, "Nice stop", "stopping")
        game.sim.score.add(-20, "Rough braking", "comfort")
        game.dialog("Where is the thief going?", ["Alfa", "Béta tér", "Gamma utca", "Delta"])
        hud.say("A hint")
        hud.update(0.1)
        hud.draw_top(screen)
        hud.draw_strip(screen, play.sim.train.position + 80.0)
        hud.draw_overlays(screen)
        hud.draw_debug(screen, 60.0, ["one more line"])
        assert len(hud.choice_rects) == 4
        assert hud.choice_at(hud.choice_rects[2].center) == 2
        assert hud.choice_at((1, 1)) is None
        assert len(hud.toasts) == 2, "one per change of the score"
        game.ask_button("call_police", "Call the police!", timeout=5.0)
        play.answer(2)  # the second dialog waited for the first one to be answered
        play.run(0.1)
        assert game.stage.dialog.kind == "button"
        hud.draw_overlays(screen)
        assert hud.choice_rects == [], "a dialog that waits for a desk button has no answers"

    def test_mistakes_of_extensions_are_shown(self, screen):
        play = Playtest(strict=False)
        hud = Hud(play.game)

        def broken(game):
            raise RuntimeError("oops")

        play.game.after(0.1, broken)
        play.run(0.5)
        assert len(hud.errors) == 1
        hud.draw_overlays(screen)


class TestDesk:
    def test_buttons_can_be_found(self):
        desk = Desk(Playtest().game)
        for name, rect in desk.buttons.items():
            assert desk.button_at(rect.center) == name
            assert DESK.contains(rect)
        assert desk.button_at((5, 5)) is None
        assert {"doors_open", "doors_close", "emergency_brake", "cab", "action"} <= set(
            desk.buttons
        )

    def test_the_lever_can_be_dragged(self):
        desk = Desk(Playtest().game)
        slot = desk.lever_slot
        assert desk.lever_at((5, 5)) is None
        assert desk.start_drag((5, 5)) is False
        assert desk.start_drag(slot.center) is True
        assert desk.lever_at((slot.centerx, slot.top)) > 0.8
        assert desk.lever_at((slot.centerx, slot.bottom)) < -0.8
        assert desk.lever_at((5, slot.bottom + 300)) == -1.0, "the mouse may leave the slot"
        desk.stop_drag()
        assert desk.dragging is False

    def test_the_display_says_what_to_do(self):
        play = Playtest()
        desk = Desk(play.game)
        assert desk.status()[0] == "AT THE PLATFORM - OPEN THE DOORS"
        play.press("doors_open")
        assert desk.status()[0] == "DOORS OPENING"
        play.run(4.0)
        assert desk.status()[0] in ("PASSENGERS BOARDING ...", "WAIT FOR THE DEPARTURE TIME")
        assert play.run_until(lambda: play.sim.ready_to_depart)
        assert desk.status()[0] == "READY - CLOSE THE DOORS"
        play.press("doors_close")
        play.run(0.3)
        assert desk.status()[0] == "DOOR SIGNAL - STAND CLEAR"
        assert play.run_until(lambda: play.sim.doors.is_closed, timeout=20.0)
        assert desk.status()[0] == "DOORS CLOSED - READY TO GO"
        play.run(3.0, lever=1.0)
        assert desk.status()[0] == "POWER"
        play.run(0.5, lever=0.0)
        assert desk.status()[0] == "COASTING"
        play.press("emergency_brake")
        assert desk.status()[0] == "EMERGENCY BRAKE"

    def test_drawing_in_every_state(self, screen):
        play = Playtest()
        desk = Desk(play.game, hint=lambda action: "K")
        desk.autopilot = True
        play.game.radio("Hello driver.", speaker="Control")
        play.game.speed_marker(30)
        for step in range(40):
            if step == 5:
                play.press("doors_open")
            if step == 20:
                play.press("horn")
            play.run(0.2)
            desk.update(0.2)
            desk.draw(screen)
        assert len(colours(screen, DESK)) > 30
