"""Makes the music for the film from nothing but arithmetic, so nobody else owns any of it.

uv run --no-project --with numpy musik.py musik.wav
"""

import sys
import wave

import numpy as np

RATE, LENGTH, BEAT = 44100, 38, 0.5
rng = np.random.default_rng(7)
left, right = np.zeros(RATE * LENGTH), np.zeros(RATE * LENGTH)


def put(at: float, sound: np.ndarray, level: float, pan: float = 0) -> None:
    i = round(at * RATE)
    sound = sound[: len(left) - i]
    left[i : i + len(sound)] += sound * level * (1 - max(0, pan))
    right[i : i + len(sound)] += sound * level * (1 + min(0, pan))


def time(seconds: float) -> np.ndarray:
    return np.arange(round(seconds * RATE)) / RATE


def band(x: np.ndarray, low: float, high: float) -> np.ndarray:
    spectrum, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / RATE)
    keep = 1 / (1 + (f / high) ** 4)
    if low:
        keep *= 1 - 1 / (1 + (f / low) ** 4)
    return np.fft.irfft(spectrum * keep, len(x))


def note(n: int) -> float:
    return 440 * 2 ** ((n - 69) / 12)


def saw(n: int, seconds: float, spread: float = 0.006) -> np.ndarray:
    t = time(seconds)
    tunings = np.linspace(-spread, spread, 5)
    return sum(2 * ((t * note(n) * (1 + d) + rng.random()) % 1) - 1 for d in tunings) / 5


t = time(0.35)
kick = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 9)
t = time(0.22)
clap = band(rng.normal(size=len(t)), 900, 7000) * np.exp(-t * 22)
t = time(0.06)
hat = band(rng.normal(size=len(t)), 7000, 16000) * np.exp(-t * 70)
t = time(2.2)
crash = band(rng.normal(size=len(t)), 3000, 14000) * np.exp(-t * 2.4)
boom = np.sin(2 * np.pi * (34 * t + 14 * (1 - np.exp(-t * 6)))) * np.exp(-t * 2.2)

CHORDS = [(57, 60, 64), (53, 57, 60), (60, 64, 67), (55, 59, 62)]  # Am F C G

# Opening: one hit for each line of text, and a riser up to the entrance.
for at in (0, 1, 2, 3):
    put(at, boom, 0.6)
    put(at, clap, 0.25)
t = time(2.3)
put(2, band(rng.normal(size=len(t)), 500, 9000) * (t / 2.3) ** 3, 0.22)
put(2, np.sin(2 * np.pi * np.cumsum(200 + 900 * (t / 2.3) ** 2) / RATE) * (t / 2.3) ** 2, 0.12)
for i in range(8):
    put(3 + i / 8, clap, 0.05 + i * 0.02)

# From the entrance to the end card. The beat rests while the promises are made (24 to 27).
for bar in range(14):
    start, chord = 4 + bar * 2, CHORDS[bar % 4]
    calm = bar in (10, 11)
    duck = np.clip((time(2) % BEAT) / 0.22, 0.12, 1)
    put(start, band(sum(saw(n, 2) for n in chord), 180, 1800 if calm else 4200) * duck, 0.13)
    put(start, band(saw(chord[0] - 24, 2, 0.002), 0, 420) * duck, 0.55)
    for step in range(16):
        at = start + step * BEAT / 4
        n = (*chord, chord[0] + 12)[(step * 3) % 4] + 12
        t = time(0.28)
        pluck = band(saw(n, 0.28, 0.003), 300, 5200) * np.exp(-t * 14)
        put(at, pluck, 0.17, 0.5 if step % 2 else -0.5)
        put(at + 0.375, pluck, 0.06, -0.6 if step % 2 else 0.6)
        if not calm and step % 4 == 2:
            put(at, hat, 0.35, 0.2)
        elif not calm:
            put(at, hat, 0.12, -0.2)
    for beat in range(4):
        at = start + beat * BEAT
        if not calm:
            put(at, kick, 0.85)
            if beat % 2:
                put(at, clap, 0.42)
for at in (4.35, 12, 20, 28, 32):
    put(at, crash, 0.2)
for at in (4.35, 24, 25, 26, 32):
    put(at, boom, 0.75)
for i in range(8):
    put(27 + i / 8, clap, 0.08 + i * 0.035)
# Swish at every cut.
t = time(0.5)
for at in (8, 12, 16, 20, 24, 28, 32):
    put(at - 0.28, band(rng.normal(size=len(t)), 1200, 8000) * np.sin(np.pi * t / 0.5) ** 2, 0.2)
# Last chord.
t = time(4)
for n in (45, 57, 60, 64, 69, 72):
    put(34 if n > 60 else 32, band(saw(n, 4), 80, 2600) * np.exp(-t * 0.9), 0.09)

mix = np.tanh(np.stack([left, right], 1) * 1.05)
mix *= 0.89 / np.abs(mix).max()
mix[-RATE:] *= np.linspace(1, 0, RATE)[:, None]
with wave.open(sys.argv[1], "wb") as f:
    f.setnchannels(2)
    f.setsampwidth(2)
    f.setframerate(RATE)
    f.writeframes((mix * 32767).astype("<i2").tobytes())
