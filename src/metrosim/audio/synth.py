"""Every sound of the game, made from sine waves and noise.

No sound files are needed: each function below *computes* a sound as a numpy
array of numbers between -1 and +1 (:data:`RATE` numbers per second).  They
are simple on purpose - and easy to play with if you want to learn how
sound synthesis works.  Try changing a frequency and listen!

A sound file with the same name in ``assets/sounds`` replaces any of them.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

#: Samples per second.
RATE = 22050

Wave = np.ndarray
SOUNDS: dict[str, Callable[[], Wave]] = {}
LOOPS: dict[str, Callable[[], Wave]] = {}


def sound(name: str) -> Callable:
    """Register a function as the maker of the sound ``name``."""

    def register(maker: Callable[[], Wave]) -> Callable[[], Wave]:
        SOUNDS[name] = maker
        return maker

    return register


def loop(name: str) -> Callable:
    """Register a sound that is played over and over without a gap."""

    def register(maker: Callable[[], Wave]) -> Callable[[], Wave]:
        LOOPS[name] = maker
        return maker

    return register


# ------------------------------------------------------------ building blocks
def clock(seconds: float) -> Wave:
    """The time of every sample: 0, 1/RATE, 2/RATE ..."""
    return np.arange(int(RATE * seconds)) / RATE


def sine(frequency: float, seconds: float) -> Wave:
    return np.sin(2 * np.pi * frequency * clock(seconds))


def rich(
    frequency: float, seconds: float, harmonics: tuple[float, ...] = (1.0, 0.5, 0.33, 0.25)
) -> Wave:
    """A tone with overtones - it sounds buzzier than a pure sine."""
    t = clock(seconds)
    wave = np.zeros_like(t)
    for number, strength in enumerate(harmonics, start=1):
        wave += strength * np.sin(2 * np.pi * frequency * number * t)
    return wave / sum(harmonics)


def sweep(start: float, end: float, seconds: float) -> Wave:
    """A tone that glides from one frequency to another."""
    t = clock(seconds)
    frequency = start + (end - start) * t / max(seconds, 1e-6)
    return np.sin(2 * np.pi * np.cumsum(frequency) / RATE)


def glide(frequencies: list[float], seconds: float) -> Wave:
    """A tone that follows a list of frequencies, e.g. a "meow"."""
    t = clock(seconds)
    points = np.linspace(0.0, seconds, len(frequencies))
    frequency = np.interp(t, points, frequencies)
    return np.sin(2 * np.pi * np.cumsum(frequency) / RATE)


def noise(seconds: float, seed: int = 1) -> Wave:
    """Hiss.  The same ``seed`` always gives the same hiss."""
    return np.random.default_rng(seed).uniform(-1.0, 1.0, int(RATE * seconds))


def band(wave: Wave, low: float = 0.0, high: float = RATE / 2) -> Wave:
    """Keep only the frequencies between ``low`` and ``high`` (Hz)."""
    spectrum = np.fft.rfft(wave)
    frequencies = np.fft.rfftfreq(len(wave), 1.0 / RATE)
    # Soft edges sound more natural than a sharp cut.
    gain = 1.0 / (1.0 + (frequencies / max(high, 1.0)) ** 6)
    if low > 0:
        gain *= 1.0 - 1.0 / (1.0 + (frequencies / low) ** 6)
    return np.fft.irfft(spectrum * gain, len(wave))


def shape(wave: Wave, attack: float = 0.005, release: float = 0.05) -> Wave:
    """Fade in during ``attack`` seconds and out during ``release`` seconds."""
    wave = wave.copy()
    rise = min(len(wave), max(1, int(RATE * attack)))
    fall = min(len(wave), max(1, int(RATE * release)))
    wave[:rise] *= np.linspace(0.0, 1.0, rise)
    wave[-fall:] *= np.linspace(1.0, 0.0, fall)
    return wave


def decay(wave: Wave, half_life: float) -> Wave:
    """Let a sound die away; after ``half_life`` seconds it is half as loud."""
    return wave * 0.5 ** (clock(len(wave) / RATE) / half_life)


def pulse(wave: Wave, rate: float, duty: float = 0.5) -> Wave:
    """Switch a sound on and off ``rate`` times per second."""
    t = clock(len(wave) / RATE)
    return wave * ((t * rate) % 1.0 < duty)


def tremolo(wave: Wave, rate: float, depth: float = 0.5) -> Wave:
    """Make a sound wobble in loudness ``rate`` times per second."""
    t = clock(len(wave) / RATE)
    return wave * (1.0 - depth * 0.5 * (1.0 + np.sin(2 * np.pi * rate * t)))


def silence(seconds: float) -> Wave:
    return np.zeros(int(RATE * seconds))


def join(*parts: Wave) -> Wave:
    """Play one sound after the other."""
    return np.concatenate(parts)


def mix(*parts: Wave) -> Wave:
    """Play sounds at the same time."""
    length = max(len(part) for part in parts)
    total = np.zeros(length)
    for part in parts:
        total[: len(part)] += part
    return total


def loud(wave: Wave, peak: float = 0.8) -> Wave:
    """Scale a sound so that its loudest point is ``peak``."""
    top = float(np.max(np.abs(wave))) if len(wave) else 0.0
    return wave * (peak / top) if top > 0 else wave


def seamless(wave: Wave, overlap: float = 0.12) -> Wave:
    """Blend the end of a sound into its start, so it can repeat without a click."""
    size = int(RATE * overlap)
    if size <= 0 or len(wave) < size * 3:
        return wave
    fade = np.linspace(0.0, 1.0, size)
    body = wave[:-size].copy()
    body[:size] = body[:size] * fade + wave[-size:] * (1.0 - fade)
    return body


# ------------------------------------------------------------------ the train
MOTOR_LEVELS = 5
#: Pitch of the motor at each level - whole numbers, so the loops close without a click.
MOTOR_PITCH = {"inverter": (58, 96, 150, 228, 330), "dc": (46, 70, 102, 148, 206)}


def motor(kind: str, level: int) -> Wave:
    """One second of motor sound; higher levels are for higher speeds."""
    pitch = MOTOR_PITCH.get(kind, MOTOR_PITCH["inverter"])[level]
    t = clock(1.0)
    if kind == "dc":
        # An old motor with gears: a growl with a whine on top.
        wave = rich(pitch, 1.0, (1.0, 0.7, 0.45, 0.3, 0.2))
        wave = wave + 0.25 * np.sin(2 * np.pi * pitch * 9 * t)
        return loud(tremolo(wave, 7.0, 0.25), 0.7)
    # Modern electronics: a singing tone with a slight wobble.
    wobble = 1.0 + 0.004 * np.sin(2 * np.pi * 5 * t)
    wave = np.sin(2 * np.pi * pitch * t * wobble)
    wave += 0.5 * np.sin(2 * np.pi * pitch * 2 * t)
    wave += 0.35 * np.sin(2 * np.pi * pitch * 6 * t * wobble)
    wave += 0.15 * np.sin(2 * np.pi * pitch * 12 * t)
    return loud(wave, 0.7)


@loop("rolling_steel")
def rolling_steel() -> Wave:
    """Steel wheels on steel rails: a deep rumble."""
    rumble = band(noise(2.4, 11), 30, 420) + 0.35 * band(noise(2.4, 12), 900, 2600)
    return loud(seamless(tremolo(rumble, 3.0, 0.2)), 0.8)


@loop("rolling_rubber")
def rolling_rubber() -> Wave:
    """Rubber tyres: more of a hum than a rumble."""
    hum = band(noise(2.4, 13), 60, 300) + 0.5 * rich(84, 2.4, (1.0, 0.4, 0.2))
    return loud(seamless(hum), 0.7)


@loop("station")
def station() -> Wave:
    """People on a platform: murmur and far-away steps."""
    murmur = band(noise(3.0, 21), 180, 900)
    murmur = murmur * (0.6 + 0.4 * np.sin(2 * np.pi * 0.7 * clock(3.0)) ** 2)
    return loud(seamless(murmur, 0.3), 0.5)


@sound("clack")
def clack() -> Wave:
    """A wheel set crossing a rail joint: ta-dam."""
    knock = decay(band(noise(0.05, 31), 200, 1800), 0.008)
    return loud(join(knock, silence(0.06), knock * 0.8, silence(0.05)), 0.7)


@sound("brake_hiss")
def brake_hiss() -> Wave:
    """Air leaving the brakes when the train has stopped."""
    return loud(shape(decay(band(noise(0.9, 41), 1800, 7000), 0.22), 0.02, 0.3), 0.5)


@sound("brake_squeal")
def brake_squeal() -> Wave:
    squeal = sweep(2350, 2100, 0.7) + 0.5 * sweep(3500, 3150, 0.7)
    return loud(shape(tremolo(squeal, 31.0, 0.4), 0.15, 0.3), 0.25)


@sound("horn")
def horn() -> Wave:
    """Two notes at once, like the horn of an electric train."""
    wave = rich(370, 0.9, (1.0, 0.8, 0.6, 0.4, 0.3)) + rich(466, 0.9, (1.0, 0.7, 0.5, 0.3))
    return loud(shape(wave, 0.03, 0.12), 0.85)


# ---------------------------------------------------------------------- doors
@sound("door_signal_beeps")
def door_signal_beeps() -> Wave:
    """Quick high beeps (modern trains)."""
    return loud(shape(pulse(sine(2350, 1.6), 5.5, 0.5), 0.002, 0.02), 0.5)


@sound("door_signal_buzzer")
def door_signal_buzzer() -> Wave:
    """A rattling buzzer (old trains)."""
    wave = rich(310, 1.3, (1.0, 0.9, 0.8, 0.7, 0.6, 0.5))
    return loud(shape(tremolo(wave, 48.0, 0.8), 0.01, 0.05), 0.55)


@sound("door_signal_tone")
def door_signal_tone() -> Wave:
    """One long note - the classic sound of the Paris metro."""
    wave = rich(440, 1.6, (1.0, 0.55, 0.4, 0.2, 0.1))
    return loud(shape(wave, 0.01, 0.06), 0.5)


@sound("door_open")
def door_open() -> Wave:
    hiss = shape(decay(band(noise(0.5, 51), 1500, 6000), 0.12), 0.01, 0.2)
    slide = shape(band(noise(1.3, 52), 120, 700), 0.2, 0.3) * 0.5
    clunk = decay(rich(92, 0.25, (1.0, 0.6, 0.3)), 0.04)
    return loud(mix(hiss, slide, join(silence(1.2), clunk)), 0.6)


@sound("door_close")
def door_close() -> Wave:
    slide = shape(band(noise(1.9, 53), 120, 700), 0.2, 0.2) * 0.5
    thud = decay(rich(70, 0.35, (1.0, 0.7, 0.4)), 0.05) + decay(
        band(noise(0.35, 54), 200, 1500), 0.02
    )
    return loud(mix(slide, join(silence(1.9), thud)), 0.7)


# ------------------------------------------------------------- the driver's desk
@sound("click")
def click() -> Wave:
    return loud(decay(band(noise(0.04, 61), 800, 5000), 0.006), 0.35)


@sound("deny")
def deny() -> Wave:
    """A low buzz: that does not work right now."""
    return loud(shape(rich(150, 0.22, (1.0, 0.8, 0.6, 0.5)), 0.005, 0.05), 0.45)


@sound("attention")
def attention() -> Wave:
    """Something needs the driver's attention."""
    beep = shape(sine(1250, 0.11), 0.004, 0.03)
    return loud(join(beep, silence(0.07), beep, silence(0.07), beep), 0.5)


@sound("chime")
def chime() -> Wave:
    """Ding-dong before an announcement."""
    ding = decay(rich(660, 0.7, (1.0, 0.3, 0.15)), 0.18)
    dong = decay(rich(523, 0.9, (1.0, 0.3, 0.15)), 0.22)
    return loud(shape(mix(ding, join(silence(0.38), dong)), 0.004, 0.2), 0.5)


@sound("radio")
def radio() -> Wave:
    """The cab radio comes alive."""
    crackle = shape(band(noise(0.16, 71), 900, 3500), 0.005, 0.03) * 0.6
    beep = shape(sine(980, 0.12), 0.005, 0.03)
    return loud(join(crackle, beep, silence(0.03), crackle * 0.5), 0.45)


@sound("score_up")
def score_up() -> Wave:
    first = decay(rich(784, 0.14, (1.0, 0.3)), 0.06)
    second = decay(rich(1175, 0.3, (1.0, 0.3)), 0.09)
    return loud(join(first, second), 0.4)


@sound("score_down")
def score_down() -> Wave:
    return loud(shape(sweep(330, 196, 0.32) + 0.4 * sweep(660, 392, 0.32), 0.005, 0.1), 0.45)


# -------------------------------------------------------- sounds for extensions
@sound("alarm")
def alarm() -> Wave:
    high = shape(rich(880, 0.25, (1.0, 0.5, 0.3)), 0.01, 0.02)
    low = shape(rich(660, 0.25, (1.0, 0.5, 0.3)), 0.01, 0.02)
    return loud(join(high, low, high, low, high, low), 0.55)


@sound("meow")
def meow() -> Wave:
    voice = glide([620, 980, 1080, 900, 560], 0.55)
    voice += 0.5 * glide([1240, 1960, 2160, 1800, 1120], 0.55)
    voice += 0.25 * glide([1860, 2940, 3240, 2700, 1680], 0.55)
    return loud(shape(voice, 0.06, 0.2), 0.6)


@sound("purr")
def purr() -> Wave:
    return loud(shape(pulse(band(noise(1.6, 81), 60, 420), 26.0, 0.55), 0.2, 0.4), 0.5)


@sound("phone")
def phone() -> Wave:
    ring = tremolo(sine(1330, 0.42) + sine(1560, 0.42), 22.0, 1.0)
    ring = shape(ring, 0.01, 0.03)
    return loud(join(ring, silence(0.18), ring, silence(0.1)), 0.5)


@sound("explosion")
def explosion() -> Wave:
    boom = decay(band(noise(1.5, 91), 20, 500), 0.2)
    thump = decay(sweep(110, 32, 1.5), 0.22)
    crack = decay(band(noise(1.5, 92), 800, 5000), 0.05) * 0.6
    return loud(shape(mix(boom, thump, crack), 0.002, 0.4), 0.95)


@sound("crash")
def crash() -> Wave:
    bang = decay(band(noise(1.1, 93), 60, 3000), 0.12)
    ring = decay(rich(523, 1.1, (1.0, 0.0, 0.6, 0.0, 0.5)) + rich(811, 1.1, (1.0, 0.4)), 0.2) * 0.3
    return loud(shape(mix(bang, ring), 0.002, 0.3), 0.9)


@sound("siren")
def siren() -> Wave:
    up = sweep(640, 960, 0.55)
    down = sweep(960, 640, 0.55)
    wave = join(up, down, up, down)
    return loud(shape(wave + 0.3 * np.sign(wave), 0.05, 0.25), 0.45)


@sound("whistle")
def whistle() -> Wave:
    trill = tremolo(sine(2850, 0.75) + 0.6 * sine(3050, 0.75), 38.0, 0.9)
    return loud(shape(trill, 0.01, 0.08), 0.5)


@sound("cheer")
def cheer() -> Wave:
    crowd = band(noise(1.8, 95), 500, 3200)
    swell = np.sin(np.pi * clock(1.8) / 1.8) ** 0.6
    whoop = shape(glide([500, 1000, 800], 0.5), 0.05, 0.2) * 0.3
    return loud(
        mix(crowd * swell, join(silence(0.25), whoop), join(silence(0.7), whoop * 0.8)), 0.6
    )


def make(name: str) -> Wave | None:
    """Compute the sound called ``name`` (``None`` if there is no such sound)."""
    maker = SOUNDS.get(name) or LOOPS.get(name)
    return maker() if maker is not None else None


def as_samples(wave: Wave, volume: float = 1.0) -> np.ndarray:
    """Turn a sound into the 16-bit stereo numbers a sound card wants."""
    limited = np.clip(wave * volume, -1.0, 1.0)
    mono = (limited * 32767).astype(np.int16)
    return np.ascontiguousarray(np.column_stack((mono, mono)))
