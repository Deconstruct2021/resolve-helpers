"""Build marker rows from ``GetMarkers`` data, and the reverse.

``GetMarkers`` is documented with an example of a marker at timeline offset
96. The frame column is that offset. Timecode is the timeline start timecode
plus the offset. On import, a filled frame column is the value passed to
``AddMarker``. The timecode is not used to place the marker when the frame
is present.
"""

from __future__ import annotations

from dataclasses import dataclass

from resolve_helpers.csvio import MarkerRow
from resolve_helpers.timecode import Timebase, shift_timecode, timecode_to_frames


@dataclass(frozen=True, slots=True)
class PreparedMarker:
    frame: int
    colour: str
    name: str
    note: str
    duration: int
    warning: str | None = None


def rows_from_markers(
    markers: dict[object, object],
    start_timecode: str,
    timebase: Timebase,
) -> list[MarkerRow]:
    rows: list[MarkerRow] = []
    for key, info in markers.items():
        if not isinstance(info, dict):
            raise ValueError(f"Marker at {key!r} is not a dictionary.")
        frame = as_frame_number(key, f"marker frame {key!r}")
        colour = "" if info.get("color") is None else str(info.get("color"))
        name = "" if info.get("name") is None else str(info.get("name"))
        note = "" if info.get("note") is None else str(info.get("note"))
        duration = as_frame_number(info.get("duration", 0), f"duration at frame {frame}")
        rows.append(
            MarkerRow(
                timecode=shift_timecode(start_timecode, frame, timebase),
                frame=frame,
                colour=colour,
                name=name,
                note=note,
                duration=duration,
            )
        )
    rows.sort(key=lambda row: (row.frame if row.frame is not None else 0, row.name))
    return rows


def prepare_import(
    rows: list[MarkerRow],
    start_timecode: str,
    timebase: Timebase,
) -> list[PreparedMarker]:
    prepared: list[PreparedMarker] = []
    start_frame = timecode_to_frames(start_timecode, timebase)
    for index, row in enumerate(rows, start=1):
        warning = None
        if row.frame is not None:
            frame = row.frame
            if row.timecode:
                expected = shift_timecode(start_timecode, frame, timebase)
                if expected != row.timecode:
                    warning = (
                        f"CSV data row {index}: timecode {row.timecode} does not match "
                        f"frame {frame} (expected {expected}). The frame column is used."
                    )
        else:
            if not row.timecode:
                raise ValueError(f"CSV data row {index}: need a frame or a timecode.")
            absolute = timecode_to_frames(row.timecode, timebase)
            frame = absolute - start_frame
            if frame < 0:
                raise ValueError(
                    f"CSV data row {index}: timecode {row.timecode} is before "
                    f"the timeline start {start_timecode}."
                )
        if frame < 0:
            raise ValueError(f"CSV data row {index}: frame is negative.")
        if row.colour == "":
            raise ValueError(f"CSV data row {index}: colour is empty.")
        if row.duration < 0:
            raise ValueError(f"CSV data row {index}: duration is negative.")
        prepared.append(
            PreparedMarker(
                frame=frame,
                colour=row.colour,
                name=row.name,
                note=row.note,
                duration=row.duration,
                warning=warning,
            )
        )
    return prepared


def as_frame_number(value: object, label: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} is not a whole number ({value!r}).")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{label} is not a whole number ({value!r}).")
        return int(value)
    text = str(value).strip()
    if text.endswith(".0"):
        text = text[:-2]
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"{label} is not a whole number ({value!r}).") from exc
