"""Read and write the marker and render-job CSV files.

Files are written as UTF-8 with a BOM and CRLF line endings. The reader
accepts a BOM or no BOM, and accepts LF, CRLF, or CR line endings. Header
names are matched without regard to case, spaces, or underscores.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

MARKER_FIELDS = ("timecode", "frame", "colour", "name", "note", "duration")
RENDER_FIELDS = ("timeline_name", "preset_name", "output_folder", "file_name")

_MARKER_HEADERS = {
    "timecode": "timecode",
    "frame": "frame",
    "colour": "colour",
    "color": "colour",
    "name": "name",
    "note": "note",
    "duration": "duration",
}
_RENDER_HEADERS = {
    "timeline name": "timeline_name",
    "preset name": "preset_name",
    "output folder": "output_folder",
    "file name": "file_name",
    "filename": "file_name",
}


@dataclass(frozen=True, slots=True)
class MarkerRow:
    timecode: str
    frame: int | None
    colour: str
    name: str
    note: str
    duration: int


@dataclass(frozen=True, slots=True)
class RenderJob:
    timeline_name: str
    preset_name: str
    output_folder: str
    file_name: str


def write_markers_csv(path: Path, rows: list[MarkerRow]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = format_markers_csv(rows)
    path.write_bytes(text.encode("utf-8-sig"))


def format_markers_csv(rows: list[MarkerRow]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=MARKER_FIELDS, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        if row.frame is None:
            raise ValueError("Cannot write a marker row without a frame.")
        writer.writerow(
            {
                "timecode": row.timecode,
                "frame": str(row.frame),
                "colour": row.colour,
                "name": row.name,
                "note": row.note,
                "duration": str(row.duration),
            }
        )
    return buffer.getvalue()


def read_markers_csv(path: Path) -> list[MarkerRow]:
    return parse_markers_csv(_read_csv_text(path))


def parse_markers_csv(text: str) -> list[MarkerRow]:
    rows: list[MarkerRow] = []
    for index, raw in enumerate(_dict_rows(text, _MARKER_HEADERS, set(MARKER_FIELDS)), start=1):
        if _blank(raw):
            continue
        frame_text = _cell(raw, "frame")
        frame = None if frame_text == "" else _integer(frame_text, index, "frame")
        if frame is not None and frame < 0:
            raise ValueError(f"CSV data row {index}: frame is negative.")
        timecode = _cell(raw, "timecode")
        if frame is None and timecode == "":
            raise ValueError(f"CSV data row {index}: need a frame or a timecode.")
        colour = _cell(raw, "colour")
        if colour == "":
            raise ValueError(f"CSV data row {index}: colour is empty.")
        duration = _integer(_cell(raw, "duration"), index, "duration")
        if duration < 0:
            raise ValueError(f"CSV data row {index}: duration is negative.")
        rows.append(
            MarkerRow(
                timecode=timecode,
                frame=frame,
                colour=colour,
                name=_cell(raw, "name"),
                note=raw.get("note") or "",
                duration=duration,
            )
        )
    return rows


def write_render_csv(path: Path, jobs: list[RenderJob]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(format_render_csv(jobs).encode("utf-8-sig"))


def format_render_csv(jobs: list[RenderJob]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=RENDER_FIELDS, lineterminator="\r\n")
    writer.writeheader()
    for job in jobs:
        writer.writerow(
            {
                "timeline_name": job.timeline_name,
                "preset_name": job.preset_name,
                "output_folder": job.output_folder,
                "file_name": job.file_name,
            }
        )
    return buffer.getvalue()


def read_render_csv(path: Path) -> list[RenderJob]:
    return parse_render_csv(_read_csv_text(path))


def parse_render_csv(text: str) -> list[RenderJob]:
    jobs: list[RenderJob] = []
    required = set(RENDER_FIELDS)
    for index, raw in enumerate(_dict_rows(text, _RENDER_HEADERS, required), start=1):
        if _blank(raw):
            continue
        job = RenderJob(
            timeline_name=_required_cell(raw, "timeline_name", index, "timeline name"),
            preset_name=_required_cell(raw, "preset_name", index, "preset name"),
            output_folder=_required_cell(raw, "output_folder", index, "output folder"),
            file_name=_required_cell(raw, "file_name", index, "file name"),
        )
        jobs.append(job)
    return jobs


def _read_csv_text(path: Path) -> str:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return handle.read()


def _dict_rows(
    text: str,
    header_map: dict[str, str],
    required: set[str],
):
    if text.startswith("\ufeff"):
        text = text[1:]
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise ValueError("CSV has no header row.")
    normalised: list[str] = []
    seen: set[str] = set()
    for field in reader.fieldnames:
        key = _normalise_header(field)
        canonical = header_map.get(key)
        if canonical is None:
            normalised.append(key)
            continue
        if canonical in seen:
            raise ValueError(f"CSV header repeats {canonical!r}.")
        seen.add(canonical)
        normalised.append(canonical)
    missing = sorted(required - seen)
    if missing:
        raise ValueError("CSV header is missing " + ", ".join(missing) + ".")
    reader.fieldnames = normalised
    for raw in reader:
        if raw is None:
            continue
        yield {key: _newline(value) for key, value in raw.items() if key is not None}


def _normalise_header(field: str | None) -> str:
    if field is None:
        return ""
    text = field.strip().lower().replace("-", " ").replace("_", " ")
    text = " ".join(text.split())
    if text == "filename":
        return "file name"
    return text


def _newline(value: str | None) -> str:
    if value is None:
        return ""
    return value.replace("\r\n", "\n").replace("\r", "\n")


def _cell(raw: dict[str, str], key: str) -> str:
    return (raw.get(key) or "").strip()


def _required_cell(raw: dict[str, str], key: str, index: int, label: str) -> str:
    value = _cell(raw, key)
    if value == "":
        raise ValueError(f"CSV data row {index}: {label} is empty.")
    return value


def _integer(value: str, index: int, label: str) -> int:
    text = value.strip()
    if text.endswith(".0"):
        text = text[:-2]
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"CSV data row {index}: {label} is not a whole number ({value!r}).") from exc


def _blank(raw: dict[str, str]) -> bool:
    return all(not (value or "").strip() for value in raw.values())
