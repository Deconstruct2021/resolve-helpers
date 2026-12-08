"""Convert frame counts and timecode strings.

Non-drop timecode counts a whole number of frames per second. 23.976 and 24
both use 24. 29.97 and 30 both use 30. 59.94 and 60 both use 60.

Drop-frame timecode applies when the project setting says so (the ``DF``
suffix on ``timelineFrameRate``). At 29.97 it skips frame numbers ``;00`` and
``;01`` at the start of every minute except every tenth minute. At 59.94 it
skips ``;00`` through ``;03``. Hours are not wrapped at 24.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TIMECODE = re.compile(r"^(\d+)[:;](\d+)[:;](\d+)[:;](\d+)$")
_RATE_SUFFIX = re.compile(r"^(?P<rate>.+?)\s*(?P<flag>DF|NDF)$", re.IGNORECASE)

# Closest match wins. The gap between 23.976 and 24 is large enough that a
# reading of 23.976 does not get classified as 24 by accident, and the same
# for 29.97 versus 30 and 59.94 versus 60.
_KNOWN_RATES: tuple[tuple[float, int], ...] = (
    (23.976, 24),
    (23.98, 24),
    (24.0, 24),
    (25.0, 25),
    (29.97, 30),
    (30.0, 30),
    (47.952, 48),
    (48.0, 48),
    (50.0, 50),
    (59.94, 60),
    (60.0, 60),
)


@dataclass(frozen=True, slots=True)
class Timebase:
    """Integer timecode count, plus whether frame numbers are drop-frame."""

    nominal_fps: int
    drop_frame: bool

    def separator(self) -> str:
        return ";" if self.drop_frame else ":"


def parse_frame_rate(value: str) -> Timebase:
    """Parse a Resolve ``timelineFrameRate`` value such as ``24`` or ``29.97 DF``."""

    text = value.strip()
    if not text:
        raise ValueError("Frame rate is empty.")
    drop = False
    suffix = _RATE_SUFFIX.match(text)
    if suffix:
        drop = suffix.group("flag").upper() == "DF"
        text = suffix.group("rate").strip()
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"Unrecognised frame rate: {value!r}.") from exc
    nominal = _nominal_fps(number, value)
    if drop and nominal not in (30, 60):
        raise ValueError(
            f"Drop frame is only used for 29.97 and 59.94, not {value!r}."
        )
    return Timebase(nominal_fps=nominal, drop_frame=drop)


def format_timecode(frames: int, timebase: Timebase) -> str:
    """Format a non-negative frame count. Hours may be larger than 23."""

    if frames < 0:
        raise ValueError(f"Frame count is negative: {frames}.")
    if timebase.drop_frame:
        hours, minutes, seconds, frame = _frames_to_drop_frame(
            frames, timebase.nominal_fps
        )
    else:
        hours, minutes, seconds, frame = _frames_to_non_drop(
            frames, timebase.nominal_fps
        )
    return _format(hours, minutes, seconds, frame, timebase.drop_frame)


def timecode_to_frames(timecode: str, timebase: Timebase) -> int:
    """Parse a timecode. A drop-frame value that is not a real label is rejected."""

    hours, minutes, seconds, frame = _parse_parts(timecode)
    if frame >= timebase.nominal_fps:
        raise ValueError(
            f"Frame {frame} is outside 0..{timebase.nominal_fps - 1} in {timecode!r}."
        )
    if timebase.drop_frame:
        frames = _drop_frame_to_frames(
            hours, minutes, seconds, frame, timebase.nominal_fps
        )
        rendered = format_timecode(frames, timebase)
        expected = _format(hours, minutes, seconds, frame, True)
        if rendered != expected:
            raise ValueError(f"{timecode!r} is not a valid drop-frame timecode.")
        return frames
    return ((hours * 3600 + minutes * 60 + seconds) * timebase.nominal_fps) + frame


def shift_timecode(start: str, offset: int, timebase: Timebase) -> str:
    """Return the timecode ``offset`` frames after ``start``."""

    frames = timecode_to_frames(start, timebase) + offset
    if frames < 0:
        raise ValueError(
            f"Offset {offset} from {start} lands before 00:00:00:00."
        )
    return format_timecode(frames, timebase)


def _nominal_fps(number: float, original: str) -> int:
    best_nominal: int | None = None
    best_delta = 0.02
    for candidate, nominal in _KNOWN_RATES:
        delta = abs(number - candidate)
        if delta < best_delta:
            best_nominal = nominal
            best_delta = delta
    if best_nominal is None:
        raise ValueError(f"Unrecognised frame rate: {original!r}.")
    return best_nominal


def _parse_parts(timecode: str) -> tuple[int, int, int, int]:
    match = _TIMECODE.match(timecode.strip())
    if match is None:
        raise ValueError(
            f"Timecode must look like hh:mm:ss:ff or hh:mm:ss;ff, not {timecode!r}."
        )
    hours, minutes, seconds, frame = (int(part) for part in match.groups())
    if minutes > 59 or seconds > 59:
        raise ValueError(f"Timecode has an out-of-range minute or second: {timecode!r}.")
    return hours, minutes, seconds, frame


def _format(hours: int, minutes: int, seconds: int, frame: int, drop: bool) -> str:
    separator = ";" if drop else ":"
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{frame:02d}"


def _frames_to_non_drop(frames: int, fps: int) -> tuple[int, int, int, int]:
    total_seconds, frame = divmod(frames, fps)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return hours, minutes, seconds, frame


def _frames_to_drop_frame(frame_number: int, fps: int) -> tuple[int, int, int, int]:
    drop_frames = 2 * (fps // 30)
    frames_per_10_minutes = fps * 60 * 10 - drop_frames * 9
    frames_per_minute = fps * 60 - drop_frames
    ten_minute_blocks, remainder = divmod(frame_number, frames_per_10_minutes)
    if remainder > drop_frames:
        frame_number += drop_frames * 9 * ten_minute_blocks + drop_frames * (
            (remainder - drop_frames) // frames_per_minute
        )
    else:
        frame_number += drop_frames * 9 * ten_minute_blocks
    total_seconds, frame = divmod(frame_number, fps)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return hours, minutes, seconds, frame


def _drop_frame_to_frames(
    hours: int, minutes: int, seconds: int, frame: int, fps: int
) -> int:
    drop_frames = 2 * (fps // 30)
    total_minutes = 60 * hours + minutes
    return (
        (hours * 3600 + minutes * 60 + seconds) * fps
        + frame
        - drop_frames * (total_minutes - total_minutes // 10)
    )
