"""Tests for the synthesised sounds and the sound engine."""

import numpy as np
import pytest

from metrosim.audio import synth
from metrosim.audio.engine import EVENT_SOUNDS, AudioEngine
from metrosim.core.line import load_line
from metrosim.core.sim import Simulation
from metrosim.testing import STEP


class TestSynth:
    @pytest.mark.parametrize("name", sorted(synth.SOUNDS) + sorted(synth.LOOPS))
    def test_every_sound_is_a_proper_wave(self, name):
        wave = synth.make(name)
        assert isinstance(wave, np.ndarray) and wave.ndim == 1
        assert 0.02 * synth.RATE < len(wave) < 6 * synth.RATE, "between 20 ms and 6 s"
        assert np.isfinite(wave).all()
        assert np.abs(wave).max() <= 1.0 + 1e-9, "louder than the sound card can play"
        assert np.abs(wave).max() > 0.05, "silence"

    def test_unknown_sounds(self):
        assert synth.make("vuvuzela") is None

    def test_the_sounds_the_engine_needs_exist(self):
        needed = set(EVENT_SOUNDS.values()) | {"door_close", "clack", "chime", "score_up"}
        needed |= {"score_down", "door_signal_beeps", "door_signal_buzzer", "door_signal_tone"}
        assert needed <= set(synth.SOUNDS)
        assert {"rolling_steel", "rolling_rubber", "station"} <= set(synth.LOOPS)

    @pytest.mark.parametrize("kind", ["inverter", "dc", "something else"])
    def test_motor_loops(self, kind):
        for level in range(synth.MOTOR_LEVELS):
            wave = synth.motor(kind, level)
            assert len(wave) == synth.RATE, "exactly one second, so the loop closes"
            assert np.isfinite(wave).all() and np.abs(wave).max() <= 1.0 + 1e-9

    def test_the_motor_sings_higher_at_speed(self):
        for pitches in synth.MOTOR_PITCH.values():
            assert len(pitches) == synth.MOTOR_LEVELS
            assert list(pitches) == sorted(pitches)

    def test_samples_for_the_sound_card(self):
        samples = synth.as_samples(np.array([0.0, 1.0, -1.0, 2.5]))
        assert samples.dtype == np.int16 and samples.shape == (4, 2)
        assert samples[:, 0].tolist() == [0, 32767, -32767, 32767], "too loud is clipped"
        assert (samples[:, 0] == samples[:, 1]).all(), "the same on both ears"
        assert synth.as_samples(np.array([1.0]), 0.5)[0, 0] == 16383

    def test_building_blocks(self):
        assert len(synth.clock(0.5)) == synth.RATE // 2
        assert len(synth.sine(440, 0.1)) == len(synth.clock(0.1))
        loop = synth.seamless(synth.noise(1.0, 1))
        assert len(loop) < synth.RATE, "the overlap is cut off"
        assert len(synth.seamless(synth.noise(0.1, 1))) == len(synth.noise(0.1, 1)), "too short"


@pytest.fixture
def silent():
    """An engine that only remembers what it was asked to play."""
    return AudioEngine(enabled=False)


def simulation(line_id: str = "budapest_m2") -> Simulation:
    sim = Simulation(load_line(line_id), seed=1)
    sim.start()
    return sim


def run(sim, engine, seconds, lever=None):
    if lever is not None:
        sim.controls.lever = lever
    for _ in range(round(seconds / STEP)):
        sim.update(STEP)
        engine.update(STEP)


def serve_station(sim, engine):
    """Open the doors, let everybody board and close them again."""
    if sim.doors.is_closed:
        sim.press("doors_open")
    run(sim, engine, 3.0, lever=-0.5)
    while not sim.passengers.boarding_done:
        run(sim, engine, 0.5)
    run(sim, engine, max(0.0, sim.at_station.min_dwell - sim.doors.open_duration + 0.1))
    for _ in range(3):
        sim.press("doors_close")
        run(sim, engine, sim.doors.warning_time + sim.doors.close_time + 0.5)
        if sim.doors.is_closed:
            return
    raise AssertionError("the doors did not close")


class TestEngineWithoutSoundCard:
    def test_playing_is_remembered_but_silent(self, silent):
        assert silent.play("horn") is False
        assert silent.played == ["horn"]
        assert silent.play_file("nowhere.ogg") is False

    def test_the_list_of_played_sounds_stays_short(self, silent):
        for _ in range(500):
            silent.play("click")
        assert len(silent.played) == 50

    def test_events_become_sounds(self, silent):
        sim = simulation()
        silent.attach(sim)
        sim.press("horn")
        assert "horn" in silent.played
        sim.press("doors_open")
        assert "door_open" in silent.played
        silent.played.clear()
        sim.events.emit("sound", sound="meow")
        sim.events.emit("score_changed", points=-20, reason="test", category="other", total=0)
        sim.events.emit("score_changed", points=0, reason="test", category="other", total=0)
        sim.events.emit("announcement", text="Hello")
        assert silent.played == ["meow", "score_down", "chime"]

    def test_a_recorded_announcement_follows_its_chime(self, silent, tmp_path):
        from metrosim.ui.assets import Assets

        (tmp_path / "announcements").mkdir()
        for name in ("az_opera_kovetkezik", "opera", "one", "two", "three", "four"):
            (tmp_path / "announcements" / f"{name}.wav").write_bytes(b"")
        silent.assets = Assets([tmp_path])
        sim = simulation("budapest_m1")
        silent.attach(sim)
        silent.played.clear()

        sim.events.emit("announcement", text="Az Opera következik.")
        sim.events.emit("announcement", text="Opera.")
        sim.events.emit("announcement", text="Nobody recorded this one.")
        assert silent.played == ["chime", "chime", "chime"], "the chime comes at once"
        silent.update(0.5)
        assert silent.played[-1] == "chime", "the voice waits for the chime to fade"
        silent.update(0.6)
        assert silent.played[-1] == "voice:az_opera_kovetkezik"
        silent.update(0.1)
        assert silent.played[-1] == "voice:az_opera_kovetkezik", "a short breath in between"
        silent.update(0.3)
        assert silent.played[-1] == "voice:opera"

        # A driver who is quicker than the voice: the oldest announcements are dropped.
        for word in ("One", "Two", "Three", "Four"):
            sim.events.emit("announcement", text=word)
        assert [path.stem for path in silent._voice_queue] == ["two", "three", "four"]
        silent.detach()
        assert silent._voice_queue == []

    def test_the_door_signal_of_the_line(self, silent):
        signals = (("budapest_m2", "beeps"), ("budapest_m1", "buzzer"), ("paris_m1", "tone"))
        for line_id, signal in signals:
            sim = simulation(line_id)
            silent.attach(sim)
            silent.played.clear()
            sim.events.emit("doors_closing")
            assert silent.played == [f"door_signal_{signal}"]

    def test_closing_doors_and_rail_joints(self, silent):
        sim = simulation()
        silent.attach(sim)
        serve_station(sim, silent)
        assert "door_close" in silent.played
        silent.played.clear()
        run(sim, silent, 12.0, lever=1.0)
        assert silent.played.count("clack") >= 2, "steel wheels click over the rail joints"

    def test_rubber_tyres_do_not_click(self, silent):
        sim = simulation("paris_m1")
        silent.attach(sim)
        serve_station(sim, silent)
        silent.played.clear()
        run(sim, silent, 12.0, lever=1.0)
        assert sim.train.speed > 5.0 and "clack" not in silent.played

    def test_detach_stops_listening(self, silent):
        sim = simulation()
        silent.attach(sim)
        silent.detach()
        silent.played.clear()
        sim.press("horn")
        silent.update(STEP)
        assert silent.played == [] and silent.sim is None

    def test_update_without_a_game(self, silent):
        silent.update(STEP)
        silent.update(STEP, paused=True)
        silent.close()


@pytest.mark.ui
class TestEngineWithSoundCard:
    """These use SDL's "dummy" sound card: everything runs, nothing is heard."""

    @pytest.fixture
    def engine(self):
        import pygame

        engine = AudioEngine(volume=0.5)
        if not engine.enabled:
            pytest.skip("no sound device, not even a dummy one")
        yield engine
        engine.close()
        pygame.mixer.quit()

    def test_the_sound_card_runs_at_the_speed_of_the_synthesiser(self, engine):
        import pygame

        assert pygame.mixer.get_init() == (synth.RATE, -16, 2)
        horn = engine._load("horn")
        assert horn.get_length() == pytest.approx(len(synth.make("horn")) / synth.RATE, abs=0.01)

    def test_a_sound_card_opened_at_another_speed_is_opened_again(self):
        import pygame

        pygame.mixer.quit()
        pygame.mixer.init(44100, -16, 2)
        engine = AudioEngine()
        try:
            assert engine.enabled and pygame.mixer.get_init()[0] == synth.RATE
        finally:
            engine.close()
            pygame.mixer.quit()

    def test_one_shot_sounds(self, engine):
        assert engine.play("horn") is True
        assert engine.play("vuvuzela") is False, "unknown names are ignored"
        assert engine.play("horn", volume=0.2) is True, "the second time it comes from memory"

    def test_the_loops_follow_the_train(self, engine):
        sim = simulation()
        engine.attach(sim)
        assert set(engine._loops) == {f"motor_{n}" for n in range(5)} | {"rolling", "station"}
        assert engine._loops["rolling"].get_volume() == 0.0, "standing still"
        sim.press("doors_open")
        run(sim, engine, 3.0, lever=-0.5)
        assert engine._loops["station"].get_volume() > 0.0, "doors open: the station is heard"
        serve_station(sim, engine)
        run(sim, engine, 10.0, lever=1.0)
        assert sim.train.speed > 5.0
        assert engine._loops["rolling"].get_volume() > 0.0
        assert sum(engine._loops[f"motor_{n}"].get_volume() for n in range(5)) > 0.0
        engine.update(STEP, paused=True)
        assert all(channel.get_volume() == 0.0 for channel in engine._loops.values())
        engine.detach()
        assert engine._loops == {}

    def test_volume(self, engine):
        engine.set_volume(7.0)
        assert engine.volume == 1.0
        engine.set_volume(-1.0)
        assert engine.volume == 0.0

    def test_a_sound_file_replaces_the_built_in_sound(self, engine, tmp_path):
        import wave

        from metrosim.ui.assets import Assets

        folder = tmp_path / "sounds"
        folder.mkdir()
        samples = synth.as_samples(synth.sine(440, 0.1))
        with wave.open(str(folder / "horn.wav"), "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(synth.RATE)
            file.writeframes(samples.tobytes())
        engine.assets = Assets([tmp_path])
        assert engine.play("horn") is True
        assert engine._sounds["horn"].get_length() == pytest.approx(0.1, abs=0.02)
        assert engine.play_file(folder / "horn.wav") is True
        assert engine.play_file(folder / "missing.wav") is False

    def test_a_new_sound_file_is_heard_after_forgetting(self, engine, tmp_path):
        import wave

        from metrosim.ui.assets import Assets

        engine.assets = Assets([tmp_path])
        assert engine.play("quack") is False, "no such sound yet"
        (tmp_path / "sounds").mkdir()
        with wave.open(str(tmp_path / "sounds" / "quack.wav"), "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(synth.RATE)
            file.writeframes(synth.as_samples(synth.sine(660, 0.1)).tobytes())
        assert engine.play("quack") is False, "the engine remembers that there was none"
        engine.forget()
        assert engine.play("quack") is True

    def test_recorded_announcements_do_not_talk_over_each_other(self, engine, tmp_path):
        import wave

        files = []
        for name in ("first", "second"):
            files.append(tmp_path / f"{name}.wav")
            with wave.open(str(files[-1]), "wb") as file:
                file.setnchannels(2)
                file.setsampwidth(2)
                file.setframerate(synth.RATE)
                file.writeframes(synth.as_samples(synth.sine(440, 0.5)).tobytes())
        engine.say(files[0])
        engine.say(files[1])
        engine.update(1.1)
        assert engine.played[-1] == "voice:first" and engine._voice.get_busy()
        engine.update(5.0)
        assert engine.played[-1] == "voice:first", "the second one waits for the first to end"
        engine._voice.stop()
        engine.update(0.1)
        assert engine.played[-1] == "voice:second"

    def test_sound_files_replace_the_loops(self, engine, tmp_path):
        import wave

        from metrosim.ui.assets import Assets

        (tmp_path / "sounds").mkdir()
        lengths = {"rolling_rubber": 0.2, "station": 0.3, "motor_0": 0.4, "motor_inverter_1": 0.5}
        for name, seconds in {**lengths, "motor_1": 0.9, "rolling_steel": 0.9}.items():
            with wave.open(str(tmp_path / "sounds" / f"{name}.wav"), "wb") as file:
                file.setnchannels(2)
                file.setsampwidth(2)
                file.setframerate(synth.RATE)
                file.writeframes(synth.as_samples(synth.sine(220, seconds)).tobytes())
        engine.assets = Assets([tmp_path])
        engine.attach(simulation("paris_m1"))  # rubber tyres, inverter motors

        def length(loop):
            return engine._loop_sounds[loop].get_length()

        assert length("rolling") == pytest.approx(0.2, abs=0.02), "the file for rubber tyres"
        assert length("station") == pytest.approx(0.3, abs=0.02)
        assert length("motor_0") == pytest.approx(0.4, abs=0.02), "one file for every motor"
        assert length("motor_1") == pytest.approx(0.5, abs=0.02), "the file for this motor wins"
        built_in = len(synth.motor("inverter", 2)) / synth.RATE
        assert length("motor_2") == pytest.approx(built_in, abs=0.02), "no file: synthesised"
