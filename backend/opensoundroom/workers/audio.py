"""FFmpeg: the file in the format that was asked for, and what is really in it.

Everything in ``measured`` is read from the finished file. Loudness and true peak come from the
``loudnorm`` filter's first pass (https://ffmpeg.org/ffmpeg-filters.html#loudnorm), EBU R 128.
"""

from __future__ import annotations

import asyncio
import json
import math
import shutil
from pathlib import Path
from typing import Any

from ..schemas.jobs import AudioFormat, Measured
from .engine import EngineError

TIMEOUT_S = 300
# The true peak a generated file is limited to, under the -1 dBTP that EBU R 128 allows
# (https://tech.ebu.ch/docs/r/r128.pdf). A model can reach or pass full scale; it is never clipped.
TRUE_PEAK_DBTP = -1.5
# The loudness range asked of loudnorm is never under that of the sound: it then scales the whole
# sound, and only reshapes it when the peak would pass the ceiling.
MIN_RANGE_LU, MAX_RANGE_LU = 11.0, 50.0
FRAME_SAMPLES = 4096
# Where loudnorm falls this far short (sparse sounds with sharp peaks) or lets a peak pass -1 dBTP,
# gain goes into FFmpeg's alimiter (https://ffmpeg.org/ffmpeg-filters.html#alimiter) at four times
# the rate, so that it holds the peaks between samples too, with room left for the way back.
TOLERANCE_LU = 2.0
HIGHEST_PEAK_DBTP = -1.0
LIMITER_DBTP, LIMITER_RATE = -2.0, 192_000
LIMITER_ROUNDS, MAX_GAIN_DB = 3, 30.0
# What the second pass is told of the first: the option, the first pass's name for it, its bounds.
_MEASURED = (
    ("measured_I", "input_i", -99.0, 0.0),
    ("measured_TP", "input_tp", -99.0, 99.0),
    ("measured_LRA", "input_lra", 0.0, 99.0),
    ("measured_thresh", "input_thresh", -99.0, 0.0),
    ("offset", "target_offset", -99.0, 99.0),
)
_ENCODERS = {"flac": ["-c:a", "flac"], "wav": ["-c:a", "pcm_s16le"]}
_MEDIA_TYPES = {
    "flac": "audio/flac",
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
}
# Only these are read. A fetched file could be a playlist, which names other files and addresses.
_INPUT = ["-format_whitelist", ",".join(_MEDIA_TYPES)]


async def _run(*argv: str) -> tuple[bytes, bytes]:
    """Output and messages of a program that must succeed."""
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(TIMEOUT_S):
            out, messages = await process.communicate()
    except TimeoutError:
        raise EngineError("The sound file could not be read in time.") from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode != 0:
        raise EngineError("The sound file cannot be read.")
    return out, messages


async def encode(source: Path, target: Path, wanted: AudioFormat, filters: str = "") -> None:
    """Write the first sound track of ``source`` in the format that was asked for."""
    await _run(
        *("ffmpeg", "-nostdin", "-v", "error", "-y", *_INPUT, "-i", str(source)),
        *("-map", "0:a:0", "-map_metadata", "-1", *(["-af", filters] if filters else [])),
        *(*_ENCODERS[wanted], str(target)),
    )


async def _levels(path: Path, goal: str) -> dict[str, str]:
    """What loudnorm's measuring pass reads, given the goal a second pass would have."""
    _, messages = await _run(
        *("ffmpeg", "-nostdin", "-hide_banner", "-nostats", *_INPUT, "-i", str(path)),
        *("-map", "0:a:0", "-af", f"loudnorm={goal}print_format=json", "-f", "null", "-"),
    )
    text = messages.decode(errors="replace")
    # The last thing the filter writes is one flat JSON object.
    levels: dict[str, str] = json.loads(text[text.rindex("{") : text.rindex("}") + 1])
    return levels


async def normalise(source: Path, target: Path, wanted: AudioFormat, loudness_lufs: float) -> None:
    """Write a sound at the asked loudness with the two passes of FFmpeg's loudnorm
    (https://ffmpeg.org/ffmpeg-filters.html#loudnorm), at its own sample rate. One that is
    silent, or too short to have a loudness, keeps its level."""
    goal = f"I={loudness_lufs}:TP={TRUE_PEAK_DBTP}:"
    first = await _levels(source, goal)
    if _level(first["input_i"]) is None:
        await encode(source, target, wanted)
        return
    _, made = await measure(source)
    measured = ":".join(
        f"{option}={min(high, max(low, float(first[name])))}"
        for option, name, low, high in _MEASURED
    )
    spread = min(MAX_RANGE_LU, max(MIN_RANGE_LU, float(first["input_lra"])))
    # loudnorm works at 192 kHz, so the result is brought back. A sound under 3 s leaves it as one
    # frame, larger than the FLAC encoder takes, so the frames are cut again.
    chain = (
        f"loudnorm={goal}LRA={spread}:{measured}:linear=true,"
        f"aresample={made.sample_rate},asetnsamples=n={FRAME_SAMPLES}:p=0"
    )
    await encode(source, target, wanted, chain)
    await _limit_up(target, wanted, loudness_lufs, made.sample_rate)


async def _limit_up(path: Path, wanted: AudioFormat, loudness_lufs: float, rate: int) -> None:
    """Raise a file that is still too quiet, or lower one whose peak is too high, in place. Every
    round starts from the same draft, so nothing is limited twice."""
    draft = path.with_name(f"draft-{path.name}")
    gain = 0.0
    for _ in range(LIMITER_ROUNDS):
        _, now = await measure(path)
        short = 0.0 if now.loudness_lufs is None else loudness_lufs - now.loudness_lufs
        peak_ok = now.peak_dbtp is None or now.peak_dbtp <= HIGHEST_PEAK_DBTP
        if short <= TOLERANCE_LU and peak_ok:
            break
        if not draft.exists():
            await asyncio.to_thread(shutil.copy, path, draft)
        gain = min(MAX_GAIN_DB, gain + max(0.0, short))
        chain = (
            f"volume={gain:.2f}dB,aresample={LIMITER_RATE},"
            f"alimiter=limit={LIMITER_DBTP}dB:level=false:latency=true,aresample={rate}"
        )
        await encode(draft, path, wanted, chain)
    await asyncio.to_thread(draft.unlink, missing_ok=True)


def _level(value: str) -> float | None:
    """A loudness, or nothing for silence (`-inf`)."""
    number = float(value)
    return number if math.isfinite(number) else None


async def measure(path: Path) -> tuple[str, Measured]:
    """The media type and the measured values of a file."""
    out, _ = await _run(
        *("ffprobe", "-v", "error", *_INPUT, "-select_streams", "a:0", "-of", "json"),
        *("-show_entries", "format=format_name,duration:stream=sample_rate,channels", str(path)),
    )
    found: dict[str, Any] = json.loads(out)
    media_type = _MEDIA_TYPES.get(found["format"]["format_name"])
    if media_type is None or not found["streams"] or "duration" not in found["format"]:
        raise EngineError("The file is not a sound file of a known kind.")
    levels = await _levels(path, "")
    stream = found["streams"][0]
    return media_type, Measured(
        seconds=round(float(found["format"]["duration"]), 3),
        sample_rate=int(stream["sample_rate"]),
        channels=stream["channels"],
        loudness_lufs=_level(levels["input_i"]),
        peak_dbtp=_level(levels["input_tp"]),
    )
