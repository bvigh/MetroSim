"""Tests that run the real game window - invisibly and without sound."""

import pygame
import pytest

from metrosim.core.doors import DoorState
from metrosim.input.bindings import AxisBinding
from metrosim.ui.drive import DriveScene
from metrosim.ui.layout import SIZE
from metrosim.ui.menu import ControlsScene, MenuScene
from metrosim.ui.world import ZOOMS

from .conftest import HOTAS, FakeJoystick, advance, click, key_down, press

pytestmark = pytest.mark.ui

FIRST_HOP = {"line": "budapest_m1", "end": "Deák Ferenc tér", "level": "off", "seed": 1}


def not_blank(surface: pygame.Surface) -> bool:
    """Has something been drawn?  (Looks at a grid of pixels.)"""
    colours = {
        tuple(surface.get_at((x, y)))[:3]
        for x in range(20, SIZE[0], 60)
        for y in range(20, SIZE[1], 40)
    }
    return len(colours) > 20


class TestMenu:
    def test_the_game_starts_with_the_menu(self, start):
        app = start()
        assert isinstance(app.scene, MenuScene)
        app.run_frames(20)
        assert not_blank(app.screen)
        assert app.scene.sim.time > 0.2, "a train runs behind the menu"

    def test_choosing_a_line_and_the_direction(self, start):
        app = start()
        menu = app.scene
        assert menu.options.line == "budapest_m2"
        press(app, pygame.K_DOWN, pygame.K_RIGHT)
        assert menu.options.line == "paris_m1"
        assert menu.line_text() == "Paris line 1"
        assert menu.sim.line.train.id == "mp89", "the backdrop follows"
        press(app, pygame.K_LEFT, pygame.K_LEFT)
        assert menu.options.line == "budapest_m1"
        assert menu.line_text() == "Budapest M1"
        assert menu.direction_text() == "Mexikói út"
        press(app, pygame.K_DOWN, pygame.K_RIGHT)
        assert menu.options.reverse is True
        assert menu.direction_text() == "Vörösmarty tér"
        assert menu.sim.line.origin.name == "Mexikói út", "the backdrop follows"

    def test_choosing_a_part_of_the_line(self, start):
        menu = start().scene
        last = len(menu.names()) - 1
        assert menu.trip() == (0, last)
        menu.change_start(+1)
        menu.change_start(+1)
        assert menu.trip() == (2, last) and menu.options.start == menu.names()[2]
        menu.change_end(-1)
        assert menu.trip() == (2, last - 1)
        assert menu.sim.line.terminus.name == menu.names()[last - 1]
        menu.change_end(+1)
        assert menu.options.end is None, "the real end of the line"
        menu.change_end(+1)
        assert menu.trip() == (2, 3), "after the last one comes the nearest one"
        menu.change_start(+1)
        assert menu.trip() == (3, last), "the start moved past the end: to the end of the line"
        menu.change_start(-4)
        assert menu.trip()[0] == last - 1, "before the first comes the last possible start"
        menu.change_direction(+1)
        assert menu.trip() == (0, last)

    def test_the_other_settings(self, start):
        app = start()
        menu = app.scene
        assert [menu.options.level, menu.options.autopilot] == ["normal", False]
        menu.change_level(+1)
        assert menu.options.level == "chaos"
        menu.change_level(+1)
        assert menu.options.level == "off", "round and round"
        menu.change_driver(+1)
        assert menu.options.autopilot is True
        menu.change_volume(-1)
        assert app.settings.volume == pytest.approx(0.7)
        for _ in range(12):
            menu.change_volume(+1)
        assert app.settings.volume == 1.0
        assert menu.volume_text() == "no sound", "the tests run mute"

    def test_drive_starts_the_chosen_trip(self, start):
        app = start()
        menu = app.scene
        menu.change_line(-1)
        menu.change_end(+1)
        press(app, pygame.K_RETURN)
        assert isinstance(app.scene, DriveScene)
        line = app.scene.sim.line
        assert [line.id, len(line.stations)] == ["budapest_m1", 2]
        assert app.settings.line == "budapest_m1", "remembered for the next start"
        assert app.scene.options is not menu.options

    def test_escape_points_at_quit(self, start):
        app = start()
        press(app, pygame.K_ESCAPE)
        assert app.running is True
        press(app, pygame.K_RETURN)
        assert app.running is False

    def test_a_line_file_with_a_mistake_does_not_break_the_menu(self, start, tmp_path):
        folder = tmp_path / "my_lines"
        folder.mkdir()
        (folder / "one_stop.toml").write_text(
            'name = "X1"\ntrain = "ganz_mfav"\n[[stations]]\nname = "Lonely"\n', encoding="utf-8"
        )
        app = start(menu=True, line="one_stop", line_folders=[folder])
        menu = app.scene
        assert menu.sim is None and "at least two stations" in menu.problem
        app.run_frames(3)
        press(app, pygame.K_RETURN)
        assert isinstance(app.scene, MenuScene), "it cannot be driven"
        menu.change_line(+1)
        assert menu.sim is not None and menu.problem == ""

    def test_an_unknown_line_falls_back_to_the_first_one(self, start):
        app = start(menu=True, line="atlantis_m9")
        assert app.scene.options.line == "budapest_m1"

    def test_the_mouse_works_in_the_menu(self, start):
        app = start()
        app.run_frames(2)
        menu = app.scene.menu
        row = menu._rects[5]  # "Surprises"
        click(app, (row.right - 20, row.centery))
        assert app.scene.options.level == "chaos"
        click(app, (row.left + 20, row.centery))
        assert app.scene.options.level == "normal"


class TestDrive:
    def test_straight_to_the_cab(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        assert isinstance(scene, DriveScene)
        assert scene.sim.started and scene.overlay is None
        app.run_frames(10)
        assert not_blank(app.screen)

    def test_keys_reach_the_train(self, start):
        app = start(**FIRST_HOP)
        sim = app.scene.sim
        press(app, pygame.K_o)
        assert sim.doors.state is DoorState.OPENING
        press(app, pygame.K_UP, pygame.K_UP)
        advance(app, 0.1)
        assert sim.controls.lever == pytest.approx(0.5)
        assert sim.train.speed == 0.0, "the doors are open: no power"

    def test_the_mouse_reaches_the_desk(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        app.run_frames(2)
        click(app, scene.desk.buttons["doors_open"].center)
        assert scene.sim.doors.state is DoorState.OPENING
        slot = scene.desk.lever_slot
        scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=slot.center, button=1))
        scene.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(slot.centerx, slot.bottom)))
        assert scene.input.lever.value < -0.8, "dragged down: braking hard"
        scene.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=slot.midbottom, button=1))
        assert scene.desk.dragging is False

    def test_pause_stops_the_clock(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        advance(app, 1.0)
        press(app, pygame.K_ESCAPE)
        assert scene.overlay == "pause"
        before = scene.sim.time
        advance(app, 1.0, draw_every=20)
        assert scene.sim.time == before
        press(app, pygame.K_ESCAPE)
        assert scene.overlay is None
        advance(app, 0.5)
        assert scene.sim.time > before

    def test_the_pause_menu(self, start):
        app = start(**FIRST_HOP)
        first = app.scene
        press(app, pygame.K_ESCAPE, pygame.K_DOWN, pygame.K_RETURN)
        assert first.overlay == "help"
        press(app, pygame.K_x)
        assert first.overlay is None and first.input.lever.value == 0.0
        press(app, pygame.K_ESCAPE, pygame.K_DOWN, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN)
        assert isinstance(app.scene, DriveScene) and app.scene is not first, "started again"
        press(app, pygame.K_ESCAPE, pygame.K_UP, pygame.K_UP, pygame.K_RETURN)
        assert isinstance(app.scene, MenuScene)
        assert app.scene.options.line == "budapest_m1", "the menu remembers the trip"

    def test_the_scenario_menu(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        press(app, pygame.K_F2)
        assert scene.overlay == "scenarios"
        labels = [item.label for item in scene.menu.items]
        assert labels == [
            "Bomb on the train",
            "Emergency in the tunnel",
            "Fire at the station",
            "Hungry cat",
            "Police chase",
            "Train ahead",
            "Close",
        ]
        app.run_frames(2)
        press(app, pygame.K_DOWN, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN)
        assert scene.overlay is None
        director = scene.game.director
        assert director.active.scenario_name() == "hungry_cat", "at a station: it starts"
        assert app.notice == 'Started "Hungry cat".'

    def test_a_scenario_from_the_menu_waits_for_its_moment(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        director = scene.game.director
        find = director.find
        scene.start_scenario(find("police_chase"))
        assert director.active is None, "it begins with the door buzzer, not before"
        assert [scenario.scenario_name() for scenario in director.queue] == ["police_chase"]
        assert app.notice == '"Police chase" will start at its next opportunity.'
        scene.start_scenario(find("tunnel_emergency"))
        assert director.active is None and len(director.queue) == 2, "not in a station"
        assert scene.fits_now(find("hungry_cat")) is True
        scene.game.press("doors_open")
        advance(app, 4.0)
        scene.game.press("doors_close")
        advance(app, 0.5)
        assert director.active is not None and director.active.scenario_name() == "police_chase"

    def test_the_small_keys(self, start, tmp_path):
        app = start(**FIRST_HOP)
        scene = app.scene
        press(app, pygame.K_F3)
        assert scene.debug is True
        app.run_frames(2)
        press(app, pygame.K_z)
        assert scene.world.g.ppm == ZOOMS[1] and app.settings.zoom == ZOOMS[1]
        press(app, pygame.K_F5)
        assert "Loaded 8 extensions again" in app.notice
        press(app, pygame.K_F12)
        assert len(list(tmp_path.glob("metrosim-*.png"))) == 1
        press(app, pygame.K_F11)  # no window: nothing happens, nothing breaks
        press(app, pygame.K_F1)
        assert scene.overlay == "help"
        app.run_frames(2)

    def test_f5_also_finds_new_pictures_and_sounds(self, start, tmp_path):
        app = start(**FIRST_HOP)
        assert app.assets.sprite("teddy") is None
        app.audio._sounds["quack"] = None  # remembered as "there is no such sound"

        # The player makes an assets folder while the game is running ...
        folder = tmp_path / "assets"
        (folder / "sprites").mkdir(parents=True)
        (folder / "sounds").mkdir()
        pygame.image.save(pygame.Surface((8, 8)), str(folder / "sprites" / "teddy.png"))
        (folder / "sounds" / "quack.wav").write_bytes(b"")
        assert app.assets.sprite("teddy") is None, "not before F5"

        press(app, pygame.K_F5)
        assert app.assets.sprite("teddy") is not None
        assert app.assets.sound_file("quack").name == "quack.wav"
        assert "quack" not in app.audio._sounds

    def test_the_autopilot_can_take_over_and_hand_back(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        press(app, pygame.K_F9)
        assert scene.autodriver is not None and scene.desk.autopilot is True
        advance(app, 30.0)
        assert scene.sim.doors.is_open or scene.sim.train.speed > 0.0
        scene.sim.controls.lever = 0.5
        press(app, pygame.K_F9)
        assert scene.autodriver is None
        assert scene.input.lever.value == pytest.approx(scene.sim.controls.lever), "no jolt"

    def test_a_whole_trip_ends_with_the_summary(self, start):
        app = start(autopilot=True, **FIRST_HOP)
        scene = app.scene
        advance(app, 110.0)
        assert scene.sim.finished and scene.sim.finish_reason == "terminus"
        assert scene.overlay == "summary"
        app.run_frames(2)
        assert scene.sim.score.total == scene.sim.score.possible > 0
        assert scene.score_lines()[0] == ("Perfect stop", 1, 100)
        press(app, pygame.K_RETURN)
        assert isinstance(app.scene, DriveScene) and app.scene is not scene, "drive again"
        assert app.scene.sim.time < 1.0

    def test_escape_on_the_summary_goes_to_the_menu(self, start):
        app = start(autopilot=True, **FIRST_HOP)
        advance(app, 110.0)
        press(app, pygame.K_ESCAPE)
        assert isinstance(app.scene, MenuScene)

    def test_the_sound_follows_a_restart(self, start):
        app = start(mute=False, **FIRST_HOP)
        if not app.audio.enabled:
            pytest.skip("no sound device, not even a dummy one")
        first = app.scene
        assert app.audio.sim is first.sim
        first.restart()
        assert app.scene is not first
        assert app.audio.sim is app.scene.sim, "the new drive must not be silent"
        app.scene._to_menu()
        assert app.audio.sim is None

    def test_a_dialog_can_be_answered_with_the_mouse(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        answers = []
        scene.game.dialog(
            "Tea or coffee?",
            ["Tea", "Coffee"],
            on_choice=lambda game, choice: answers.append(choice),
        )
        app.run_frames(2)
        assert scene.input.choosing is True
        click(app, scene.hud.choice_rects[1].center)
        assert len(answers) == 1 and scene.sim.stage.dialog is None

    def test_extension_mistakes_are_shown_not_fatal(self, start, tmp_path):
        bad = tmp_path / "bad.py"
        bad.write_text("this is not python\n", encoding="utf-8")
        app = start(extensions=[bad], **FIRST_HOP)
        scene = app.scene
        assert len(scene.game.errors) == 1
        assert len(scene.hud.errors) == 1, "the player is told"
        app.run_frames(5)


class TestControls:
    def open(self, start) -> tuple:
        app = start()
        menu = app.scene
        menu.controls()
        app.run_frames(2)
        return app, menu, app.scene

    def select(self, scene: ControlsScene, kind: str, name: str) -> None:
        scene.selected = scene.rows.index((kind, name))

    def test_every_action_is_listed_once(self, start):
        app, _menu, scene = self.open(start)
        assert isinstance(scene, ControlsScene)
        actions = [name for kind, name in scene.rows if kind == "action"]
        assert sorted(actions) == sorted(set(actions))
        assert len(actions) == 29
        assert not_blank(app.screen)

    def test_a_new_key(self, start):
        app, _menu, scene = self.open(start)
        self.select(scene, "action", "horn")
        press(app, pygame.K_RETURN)
        assert scene.capturing is True
        press(app, pygame.K_q)
        assert scene.capturing is False
        assert app.bindings.keys["horn"] == ["q"]

    def test_escape_cancels(self, start):
        app, _menu, scene = self.open(start)
        self.select(scene, "action", "horn")
        press(app, pygame.K_RETURN, pygame.K_ESCAPE)
        assert scene.capturing is False and app.bindings.keys["horn"] == ["h"]
        assert app.scene is scene, "still on the controls screen"

    def test_escape_always_pauses(self, start):
        app, _menu, scene = self.open(start)
        self.select(scene, "action", "pause")
        press(app, pygame.K_RETURN, pygame.K_q)
        assert app.bindings.keys["pause"] == ["escape"]
        assert "Esc" in scene.message and scene.capturing is True

    def test_a_new_joystick_button(self, start):
        app, _menu, scene = self.open(start)
        scene.input._connect(FakeJoystick())
        self.select(scene, "action", "zoom")
        press(app, pygame.K_RETURN)
        scene.handle(pygame.event.Event(pygame.JOYBUTTONDOWN, button=9, instance_id=7))
        assert app.bindings.action_for_button(9) == "zoom"
        app.run_frames(2)  # draws the joystick monitor

    def test_choosing_the_throttle(self, start):
        app, _menu, scene = self.open(start)
        stick = FakeJoystick(name="Unknown stick", axes=4)
        scene.input._connect(stick)
        assert app.bindings.profile.lever_axis.axis == 1
        self.select(scene, "axis", "lever")
        press(app, pygame.K_RETURN)
        assert scene.capturing is True
        stick.axes[3] = 0.2
        app.run_frames(5)
        stick.axes[3] = -1.0
        app.run_frames(70)
        assert scene.capturing is False
        assert app.bindings.profile.lever_axis == AxisBinding(axis=3, invert=True, deadzone=0.12)
        assert scene.lever_text() == "100 % power"
        self.select(scene, "flip", "lever")
        press(app, pygame.K_RETURN)
        assert scene.lever_text() == "100 % brake"
        stick.axes[3] = 0.0
        assert scene.lever_text() == "neutral"

    def test_the_throttle_needs_a_joystick(self, start):
        app, _menu, scene = self.open(start)
        self.select(scene, "axis", "lever")
        press(app, pygame.K_RETURN)
        assert scene.capturing is False and "joystick" in scene.message
        assert scene.lever_text() == "no lever axis" and scene.walk_text() == ""

    def test_moving_around(self, start):
        app, _menu, scene = self.open(start)
        press(app, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RIGHT)
        assert scene.selected == 2 + scene.FIRST_COLUMN
        press(app, pygame.K_LEFT, pygame.K_UP, pygame.K_UP, pygame.K_UP)
        assert scene.rows[scene.selected] == ("command", "back"), "up from the top: the bottom"
        press(app, pygame.K_LEFT)
        assert scene.selected == scene.FIRST_COLUMN - 1

    def test_reset_and_back(self, start):
        app, menu, scene = self.open(start)
        scene.input._connect(FakeJoystick())
        app.bindings.bind_key("horn", "q")
        app.bindings.bind_button("zoom", 9)
        self.select(scene, "command", "reset")
        press(app, pygame.K_RETURN)
        assert app.bindings.keys["horn"] == ["h"]
        assert app.bindings.action_for_button(9) == "announce"
        app.bindings.bind_key("horn", "j")
        self.select(scene, "command", "back")
        press(app, pygame.K_RETURN)
        assert app.scene is menu
        assert app.settings.bindings["keys"]["horn"] == ["j"], "kept for the settings file"

    def test_from_a_drive_and_back_again(self, start):
        app = start(**FIRST_HOP)
        drive = app.scene
        press(app, pygame.K_ESCAPE, pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN)
        assert isinstance(app.scene, ControlsScene)
        before = drive.sim.time
        app.run_frames(10)
        assert drive.sim.time == before, "the drive waits"
        press(app, pygame.K_ESCAPE)
        assert app.scene is drive and drive.overlay == "pause"

    def test_the_mouse_picks_a_line(self, start):
        app, _menu, scene = self.open(start)
        row = scene._rects[scene.rows.index(("action", "doors_close"))]
        click(app, row.center)
        assert scene.capturing is True
        assert scene.rows[scene.selected] == ("action", "doors_close")


class TestJoystickInTheCab:
    def test_a_parked_throttle_is_explained(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        scene.input._connect(FakeJoystick())
        scene.handle(pygame.event.Event(pygame.JOYAXISMOTION, axis=2, value=-1.0, instance_id=7))
        advance(app, 0.5)
        assert scene.sim.controls.lever == 0.0
        assert any("throttle" in toast.text for toast in scene.hud.hints)
        scene.handle(pygame.event.Event(pygame.JOYAXISMOTION, axis=2, value=0.0, instance_id=7))
        scene.handle(pygame.event.Event(pygame.JOYAXISMOTION, axis=2, value=-1.0, instance_id=7))
        advance(app, 0.1)
        assert scene.sim.controls.lever == pytest.approx(1.0)

    def test_the_help_shows_the_joystick_buttons(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        scene.input._connect(FakeJoystick())
        press(app, pygame.K_F1)
        app.run_frames(2)
        scene.handle(pygame.event.Event(pygame.JOYBUTTONDOWN, button=3, instance_id=7))
        assert scene.overlay is None
        assert scene.sim.doors.is_closed, "the press only closed the help"

    def test_the_stick_moves_through_the_pause_menu(self, start):
        app = start(**FIRST_HOP)
        scene = app.scene
        scene.input._connect(FakeJoystick())
        scene.handle(pygame.event.Event(pygame.JOYBUTTONDOWN, button=10, instance_id=7))
        assert scene.overlay == "pause"
        scene.handle(pygame.event.Event(pygame.JOYHATMOTION, hat=0, value=(0, -1), instance_id=7))
        assert scene.menu.selected == 1
        scene.handle(pygame.event.Event(pygame.JOYAXISMOTION, axis=1, value=1.0, instance_id=7))
        assert scene.menu.selected == 2
        scene.handle(pygame.event.Event(pygame.JOYBUTTONDOWN, button=10, instance_id=7))
        assert scene.overlay is None


class TestWindow:
    def test_the_sound_card_is_opened_for_the_synthesiser(self, start):
        from metrosim.audio import synth

        app = start(mute=False)
        if not app.audio.enabled:
            pytest.skip("no sound device, not even a dummy one")
        assert pygame.mixer.get_init() == (synth.RATE, -16, 2)

    def test_mute_leaves_the_sound_card_alone(self, start):
        app = start()
        assert app.audio.enabled is False and pygame.mixer.get_init() is None

    def test_full_screen_falls_back_to_a_new_window(self, start, monkeypatch):
        app = start()
        app.headless = False  # pretend there is a real window
        asked = []

        def refuse():
            raise pygame.error("That operation is not supported")

        def new_window(size, flags=0):
            asked.append(bool(flags & pygame.FULLSCREEN))
            return pygame.Surface(size)

        monkeypatch.setattr(pygame.display, "toggle_fullscreen", refuse)
        monkeypatch.setattr(pygame.display, "set_mode", new_window)
        app.toggle_fullscreen()
        assert app.settings.fullscreen is True
        app.toggle_fullscreen()
        assert app.settings.fullscreen is False
        assert asked == [True, False]
        app.headless = True

    def test_full_screen_that_is_impossible_is_only_reported(self, start, monkeypatch):
        app = start()
        app.headless = False

        def refuse(*arguments):
            raise pygame.error("no")

        monkeypatch.setattr(pygame.display, "toggle_fullscreen", refuse)
        monkeypatch.setattr(pygame.display, "set_mode", refuse)
        app.toggle_fullscreen()
        assert app.settings.fullscreen is False and "not possible" in app.notice
        app.headless = True

    def test_a_notice_disappears_again(self, start):
        app = start()
        app.say("Hello", seconds=0.1)
        app.run_frames(3)
        assert app._notice_left > 0
        app.run_frames(10)
        assert app._notice_left <= 0

    def test_settings_are_saved_when_the_game_ends(self, tmp_path, monkeypatch):
        from metrosim.config import Settings
        from metrosim.ui.app import App, AppOptions

        monkeypatch.chdir(tmp_path)
        app = App(AppOptions(headless=True, mute=True))
        app.bindings.bind_key("horn", "q")
        app.settings.volume = 0.4
        app.run_frames(2)
        app.shutdown()
        saved = Settings.load()
        assert saved.volume == 0.4
        assert saved.bindings["keys"] == {"horn": ["q"]}


def test_key_events_reach_the_scene_through_the_event_queue(start):
    app = start(**FIRST_HOP)
    pygame.event.post(key_down(pygame.K_o))
    app.frame(1 / 60)
    assert app.scene.sim.doors.state is DoorState.OPENING
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    app.frame(1 / 60)
    assert app.running is False
    assert HOTAS  # (keeps the import used: the name of the joystick the tests pretend to have)
