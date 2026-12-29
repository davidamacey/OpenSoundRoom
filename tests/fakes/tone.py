"""A WAV file with a quiet tone, for the fakes."""

from __future__ import annotations

import math
import struct
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 48_000
CHANNELS = 2
_LEVEL = 3277  # a tenth of full scale


def write_tone(path: Path, seconds: float, pitch_hz: float = 220.0) -> None:
    """Write ``seconds`` of a stereo sine, 48 kHz, 16 bit. One second is made and repeated."""
    frames = round(seconds * SAMPLE_RATE)
    one = array("h")
    for index in range(SAMPLE_RATE):
        sample = round(_LEVEL * math.sin(2 * math.pi * round(pitch_hz) * index / SAMPLE_RATE))
        one.extend([sample] * CHANNELS)
    second = one.tobytes()
    frame_bytes = 2 * CHANNELS
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(CHANNELS)
        file.setsampwidth(2)
        file.setframerate(SAMPLE_RATE)
        for _ in range(frames // SAMPLE_RATE):
            file.writeframes(second)
        file.writeframes(second[: (frames % SAMPLE_RATE) * frame_bytes])


def write_float_tone(path: Path, seconds: float, peak: float, click: float = 0.0) -> None:
    """A mono 48 kHz sine in 32 bit float, whose peak may be above full scale; with ``click``, one
    millisecond of that level after a second."""
    frames = round(seconds * SAMPLE_RATE)
    samples = array(
        "f", (peak * math.sin(2 * math.pi * 440 * i / SAMPLE_RATE) for i in range(frames))
    )
    if click:
        for i in range(SAMPLE_RATE, SAMPLE_RATE + SAMPLE_RATE // 1000):
            samples[i] = click if i % 2 else -click
    _write_float(path, samples)


def write_bursts(path: Path, every_s: float, decay_s: float, seconds: float = 6) -> None:
    """Short decaying 1.5 kHz bursts near full scale over a faint hum, like a creak or a knock."""
    period, length = round(every_s * SAMPLE_RATE), round(min(every_s, 0.02) * SAMPLE_RATE)
    samples = array("f")
    for i in range(round(seconds * SAMPLE_RATE)):
        since = i % period
        burst = 0.9 * math.exp(-since / (decay_s * SAMPLE_RATE)) if since < length else 0.0
        hum = 0.003 * math.sin(2 * math.pi * 200 * i / SAMPLE_RATE)
        samples.append(burst * math.sin(2 * math.pi * 1500 * i / SAMPLE_RATE) + hum)
    _write_float(path, samples)


def _write_float(path: Path, samples: array[float]) -> None:
    """A mono 48 kHz WAV of 32 bit floats."""
    data = samples.tobytes()
    # WAVE_FORMAT_IEEE_FLOAT (3): the wave module writes integers only.
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(data),
        b"WAVE",
        b"fmt ",
        16,
        3,
        1,
        SAMPLE_RATE,
        SAMPLE_RATE * 4,
        4,
        32,
        b"data",
        len(data),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + data)
