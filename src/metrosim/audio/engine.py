"""Plays the sounds: the motor, the doors, the horn and whatever extensions ask for.

The engine listens to the events of the game, so nothing else has to tell it
what to play.  Without a sound card (or with ``--mute``) it simply stays quiet.
"""

from __future__ import annotations

import pygame

from ..core.doors import DoorState
from ..core.events import Event
from ..core.sim import Simulation
from . import synth

#: Which event plays which sound.
EVENT_SOUNDS = {
    "doors_opening": "door_open",
    "horn": "horn",
    "radio_message": "radio",
    "dialog_opened": "attention",
    "doors_refused": "deny",
    "traction_refused": "deny",
    "cab_refused": "deny",
    "collision": "crash",
    "signal_passed_at_danger": "alarm",
    "emergency_brake": "brake_hiss",
    "train_stopped": "brake_hiss",
    "button_pressed": "click",
}

#: A rail joint every so many metres (steel wheels only).
RAIL_LENGTH = 24.0
#: A recorded announcement begins this long after its chime, seconds ...
VOICE_DELAY = 1.0
#: ... and this long after the recording before it.
VOICE_PAUSE = 0.3


def open_mixer() -> None:
    """Open the sound card in the format the synthesiser produces.

    ``pygame.init()`` may already have opened it at another speed - the
    sounds would then play too fast and too high.  In that case it is closed
    and opened again.
    """
    wanted = (synth.RATE, -16, 2)
    if pygame.mixer.get_init() == wanted:
        return
    pygame.mixer.quit()
    # allowedchanges=0: the sound card must not pick another speed by itself.
    pygame.mixer.init(*wanted, buffer=512, allowedchanges=0)


class AudioEngine:
    """All the sound of one drive."""

    def __init__(self, assets=None, volume: float = 0.8, enabled: bool = True) -> None:
        self.assets = assets
        self.volume = max(0.0, min(1.0, volume))
        self.enabled = False
        self._sounds: dict[str, pygame.mixer.Sound | None] = {}
        self._loops: dict[str, pygame.mixer.Channel] = {}
        self._loop_sounds: dict[str, pygame.mixer.Sound] = {}
        self.sim: Simulation | None = None
        self._door_state = DoorState.CLOSED
        self._next_joint = 0.0
        self._motor = "inverter"
        self._wheels = "steel"
        self._door_signal = "door_signal_beeps"
        #: Recorded announcements that wait for their turn, and the one being said.
        self._voice_queue: list = []
        self._voice_wait = 0.0
        self._voice: pygame.mixer.Channel | None = None
        #: Names of the sounds that were asked for, newest last (handy for tests).
        self.played: list[str] = []
        if enabled:
            try:
                open_mixer()
                pygame.mixer.set_num_channels(24)
                self.enabled = True
            except pygame.error as error:
                print(f"[metrosim] No sound: {error}")

    # ------------------------------------------------------------- one-shots
    def _load(self, name: str) -> pygame.mixer.Sound | None:
        """The sound called ``name``: from a file if there is one, else synthesised."""
        if name not in self._sounds:
            loaded = None
            path = self.assets.sound_file(name) if self.assets is not None else None
            try:
                if path is not None:
                    loaded = pygame.mixer.Sound(str(path))
                else:
                    wave = synth.make(name)
                    if wave is not None:
                        loaded = pygame.sndarray.make_sound(synth.as_samples(wave))
            except (pygame.error, OSError, ValueError) as error:
                print(f"[metrosim] Could not prepare the sound {name!r}: {error}")
            self._sounds[name] = loaded
        return self._sounds[name]

    def forget(self) -> None:
        """Prepare every sound again when it is next played (after files changed)."""
        self._sounds.clear()

    def play(self, name: str, volume: float = 1.0) -> bool:
        """Play a sound once.  Unknown names are ignored.  Returns ``True`` if it plays."""
        self.played.append(name)
        del self.played[:-50]
        if not self.enabled:
            return False
        loaded = self._load(name)
        if loaded is None:
            return False
        channel = loaded.play()
        if channel is not None:
            channel.set_volume(self.volume * volume)
        return True

    def play_file(self, path) -> bool:
        """Play a sound file once.  Returns ``True`` if it plays."""
        return self._play_file(path) is not None

    def _play_file(self, path) -> pygame.mixer.Channel | None:
        if not self.enabled:
            return None
        try:
            channel = pygame.mixer.Sound(str(path)).play()
        except (pygame.error, OSError) as error:
            print(f"[metrosim] Could not play {path}: {error}")
            return None
        if channel is not None:
            channel.set_volume(self.volume)
        return channel

    # ------------------------------------------------------------ the voice
    def say(self, path) -> None:
        """Play a recorded announcement after the chime, and after the one before it.

        Announcements never talk over each other: they wait in a queue.  If
        the driver is quicker than the voice, the oldest ones are dropped.
        """
        if not self._voice_queue:
            self._voice_wait = max(self._voice_wait, VOICE_DELAY)
        self._voice_queue.append(path)
        del self._voice_queue[:-3]

    def _update_voice(self, dt: float) -> None:
        self._voice_wait = max(0.0, self._voice_wait - dt)
        if not self._voice_queue or self._voice_wait > 0.0:
            return
        if self._voice is not None and self._voice.get_busy():
            return
        path = self._voice_queue.pop(0)
        self.played.append(f"voice:{getattr(path, 'stem', path)}")
        self._voice = self._play_file(path)
        self._voice_wait = VOICE_PAUSE

    # ----------------------------------------------------------------- loops
    def _start_loop(self, name: str, wave, files: tuple[str, ...] = ()) -> None:
        """Start a sound that repeats for ever.

        ``files`` are the names under which a sound file can replace it, the
        most exact one first.
        """
        if not self.enabled or name in self._loops:
            return
        try:
            path = None
            for file_name in files or (name,):
                if path is None and self.assets is not None:
                    path = self.assets.sound_file(file_name)
            if path is not None:
                loaded = pygame.mixer.Sound(str(path))
            else:
                loaded = pygame.sndarray.make_sound(synth.as_samples(wave))
            channel = pygame.mixer.find_channel()
            if channel is None:
                return
            channel.set_volume(0.0)
            channel.play(loaded, loops=-1)
        except (pygame.error, ValueError) as error:
            print(f"[metrosim] Could not start the sound {name!r}: {error}")
            return
        self._loops[name] = channel
        self._loop_sounds[name] = loaded

    def _loop_volume(self, name: str, volume: float) -> None:
        channel = self._loops.get(name)
        if channel is not None:
            channel.set_volume(max(0.0, min(1.0, volume)) * self.volume)

    # -------------------------------------------------------------- the game
    def attach(self, sim: Simulation) -> None:
        """Start making the sounds of this simulation."""
        self.detach()
        self.sim = sim
        self._door_state = sim.doors.state
        self._next_joint = sim.train.odometer + RAIL_LENGTH
        sounds = sim.line.sounds
        self._motor = sounds.get("motor", "inverter")
        self._wheels = sounds.get("wheels", "steel")
        self._door_signal = "door_signal_" + sounds.get("door_signal", "beeps")
        for name in EVENT_SOUNDS:
            sim.events.subscribe(name, self._on_event, owner=self)
        for name in ("sound", "doors_closing", "doors_closed", "announcement", "score_changed"):
            sim.events.subscribe(name, self._on_event, owner=self)
        if self.enabled:
            for level in range(synth.MOTOR_LEVELS):
                # motor_dc_0.ogg is for one kind of motor, motor_0.ogg for all.
                files = (f"motor_{self._motor}_{level}", f"motor_{level}")
                self._start_loop(f"motor_{level}", synth.motor(self._motor, level), files)
            rolling = "rolling_rubber" if self._wheels == "rubber" else "rolling_steel"
            self._start_loop("rolling", synth.LOOPS[rolling](), (rolling,))
            self._start_loop("station", synth.LOOPS["station"]())

    def detach(self) -> None:
        """Stop all sounds of the current simulation."""
        if self.sim is not None:
            self.sim.events.unsubscribe_owner(self)
            self.sim = None
        for channel in self._loops.values():
            channel.stop()
        self._loops.clear()
        self._loop_sounds.clear()
        self._voice_queue.clear()

    def _on_event(self, event: Event) -> None:
        name = event.name
        if name == "sound":
            self.play(str(event.get("sound", "")))
        elif name == "doors_closing":
            self.play(self._door_signal)
        elif name == "doors_closed":
            pass  # the thud is part of "door_close"
        elif name == "announcement":
            text = str(event.get("text", ""))
            recording = self.assets.announcement_file(text) if self.assets is not None else None
            self.play("chime")
            if recording is not None:
                self.say(recording)
        elif name == "score_changed":
            points = event.get("points", 0)
            if points:
                self.play("score_up" if points > 0 else "score_down", 0.7)
        elif name == "train_stopped":
            self.play("brake_hiss", 0.5)
        elif name == "button_pressed":
            self.play("click", 0.6)
        else:
            self.play(EVENT_SOUNDS[name])

    def update(self, dt: float, paused: bool = False) -> None:
        """Call once per frame: adjusts the motor and rolling noise."""
        self._update_voice(dt)
        sim = self.sim
        if sim is None:
            return
        doors = sim.doors
        if doors.state is DoorState.CLOSING and self._door_state is not DoorState.CLOSING:
            self.play("door_close")
        self._door_state = doors.state
        train = sim.train
        if self._wheels != "rubber" and train.odometer >= self._next_joint:
            self._next_joint = train.odometer + RAIL_LENGTH
            self.play("clack", min(1.0, 0.25 + train.speed / 25.0))
        if not self.enabled:
            return
        if paused:
            for name in self._loops:
                self._loop_volume(name, 0.0)
            return
        spec = train.spec
        share = min(1.0, train.speed / max(1.0, spec.max_speed))
        effort = min(1.0, abs(train.effort) / max(0.1, spec.max_acceleration))
        moving = min(1.0, train.speed / 2.0)
        strength = (0.12 + 0.6 * effort) * max(moving, 1.0 if train.effort > 0.05 else 0.0)
        position = share * (synth.MOTOR_LEVELS - 1)
        for level in range(synth.MOTOR_LEVELS):
            weight = max(0.0, 1.0 - abs(position - level))
            self._loop_volume(f"motor_{level}", strength * weight * 0.5)
        self._loop_volume("rolling", share**0.7 * 0.65)
        at_platform = sim.at_station is not None and not doors.is_closed
        self._loop_volume("station", 0.35 if at_platform else 0.0)

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, volume))

    def close(self) -> None:
        self.detach()
        if self.enabled:
            pygame.mixer.stop()
