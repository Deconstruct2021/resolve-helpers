"""Resolve method calls for the three scripts.

Sequence grouping, sidecar text, CSV, and timecode maths live in the other
modules. This file only walks the objects those calls return.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from resolve_helpers.csvio import MarkerRow, RenderJob
from resolve_helpers.errors import ResolveHelpersError
from resolve_helpers.markers import PreparedMarker, prepare_import, rows_from_markers
from resolve_helpers.sequences import ImageSequence, bin_names
from resolve_helpers.sidecars import Sidecar
from resolve_helpers.timecode import parse_frame_rate


@dataclass
class ImportReport:
    directory: str
    bin_name: str
    pattern: str
    start: int
    end: int
    frame_count: int
    comments_file: str | None
    description_file: str | None
    error: str | None = None


@dataclass
class MarkerExport:
    timeline_name: str
    start_timecode: str
    frame_rate: str
    rows: list[MarkerRow]


@dataclass
class MarkerImportResult:
    frame: int
    colour: str
    added: bool
    warning: str | None = None
    error: str | None = None


@dataclass
class RenderReport:
    timeline_name: str
    preset_name: str
    output_folder: str
    file_name: str
    job_id: str | None = None
    error: str | None = None
    started: bool = False


def current_project(resolve: object) -> object:
    manager = _call(resolve, "GetProjectManager")
    if manager is None:
        raise ResolveHelpersError("Resolve returned no project manager.")
    project = _call(manager, "GetCurrentProject")
    if project is None:
        raise ResolveHelpersError("No project is open in Resolve.")
    return project


def describe_imports(
    sequences: list[ImageSequence] | tuple[ImageSequence, ...],
    sidecars: dict[ImageSequence, Sidecar],
) -> list[ImportReport]:
    """Reports for a dry run. No Resolve object is used."""

    names = bin_names(sequences)
    reports: list[ImportReport] = []
    for sequence in sequences:
        sidecar = sidecars.get(sequence) or Sidecar()
        reports.append(
            ImportReport(
                directory=str(sequence.directory),
                bin_name=names[sequence],
                pattern=sequence.pattern(),
                start=sequence.start,
                end=sequence.end,
                frame_count=sequence.frame_count,
                comments_file=sidecar.comments_file,
                description_file=sidecar.description_file,
                error=sidecar.error,
            )
        )
    return reports


def import_image_sequences(
    project: object,
    sequences: list[ImageSequence] | tuple[ImageSequence, ...],
    sidecars: dict[ImageSequence, Sidecar],
) -> list[ImportReport]:
    pool = _call(project, "GetMediaPool")
    if pool is None:
        raise ResolveHelpersError("The project has no media pool.")
    root = _call(pool, "GetRootFolder")
    if root is None:
        raise ResolveHelpersError("The media pool has no root folder.")
    names = bin_names(sequences)
    reports: list[ImportReport] = []
    for sequence in sequences:
        sidecar = sidecars.get(sequence) or Sidecar()
        report = ImportReport(
            directory=str(sequence.directory),
            bin_name=names[sequence],
            pattern=sequence.pattern(),
            start=sequence.start,
            end=sequence.end,
            frame_count=sequence.frame_count,
            comments_file=sidecar.comments_file,
            description_file=sidecar.description_file,
        )
        try:
            folder = _ensure_folder(pool, root, report.bin_name)
            if not _call(pool, "SetCurrentFolder", folder):
                raise ResolveHelpersError(
                    f"SetCurrentFolder returned false for bin {report.bin_name!r}."
                )
            imported = _as_list(
                _call(
                    pool,
                    "ImportMedia",
                    [
                        {
                            "FilePath": sequence.pattern(),
                            "StartIndex": sequence.start,
                            "EndIndex": sequence.end,
                        }
                    ],
                )
            )
            if not imported:
                raise ResolveHelpersError("ImportMedia returned no clips.")
            clip = imported[0]
            if sidecar.comments is not None:
                _set_metadata(clip, "Comments", sidecar.comments)
            if sidecar.description is not None:
                _set_metadata(clip, "Description", sidecar.description)
        except ResolveHelpersError as exc:
            report.error = str(exc)
        if sidecar.error:
            report.error = f"{report.error} {sidecar.error}".strip() if report.error else sidecar.error
        reports.append(report)
    return reports


def export_markers(project: object) -> MarkerExport:
    timeline = _current_timeline(project)
    frame_rate = _frame_rate(timeline, project)
    timebase = _timebase(frame_rate)
    start = _call(timeline, "GetStartTimecode")
    if not isinstance(start, str) or not start.strip():
        raise ResolveHelpersError("The current timeline has no start timecode.")
    markers = _call(timeline, "GetMarkers") or {}
    if not isinstance(markers, dict):
        raise ResolveHelpersError(
            f"GetMarkers did not return a dictionary (got {type(markers).__name__})."
        )
    try:
        rows = rows_from_markers(markers, start, timebase)
    except ValueError as exc:
        raise ResolveHelpersError(str(exc)) from exc
    name = _call(timeline, "GetName")
    return MarkerExport(
        timeline_name="" if name is None else str(name),
        start_timecode=start,
        frame_rate=frame_rate,
        rows=rows,
    )


def import_markers(project: object, rows: list[MarkerRow]) -> list[MarkerImportResult]:
    timeline = _current_timeline(project)
    frame_rate = _frame_rate(timeline, project)
    timebase = _timebase(frame_rate)
    start = _call(timeline, "GetStartTimecode")
    if not isinstance(start, str) or not start.strip():
        raise ResolveHelpersError("The current timeline has no start timecode.")
    try:
        prepared = prepare_import(rows, start, timebase)
    except ValueError as exc:
        raise ResolveHelpersError(str(exc)) from exc
    results: list[MarkerImportResult] = []
    for marker in prepared:
        result = MarkerImportResult(
            frame=marker.frame,
            colour=marker.colour,
            added=False,
            warning=marker.warning,
        )
        try:
            added = _add_marker(timeline, marker)
        except ResolveHelpersError as exc:
            result.error = str(exc)
        else:
            result.added = added
            if not added:
                result.error = "AddMarker returned false."
        results.append(result)
    return results


def queue_render_jobs(
    project: object,
    jobs: list[RenderJob],
    *,
    start: bool,
) -> list[RenderReport]:
    reports: list[RenderReport] = []
    for job in jobs:
        reports.append(_queue_one(project, job))
    if not start or not reports:
        return reports
    if any(report.error for report in reports):
        return reports
    job_ids = [report.job_id for report in reports if report.job_id]
    if len(job_ids) != len(reports):
        raise ResolveHelpersError(
            "Not every queued job has an id, so StartRendering was not called. "
            "Calling it without ids is documented to start every job in the queue."
        )
    method = getattr(project, "StartRendering", None)
    if not callable(method):
        raise ResolveHelpersError(
            "The jobs were queued ("
            + ", ".join(job_ids)
            + "), but the project has no StartRendering method."
        )
    try:
        ok = method(job_ids, False)
    except Exception as exc:
        raise ResolveHelpersError(
            "The jobs were queued ("
            + ", ".join(job_ids)
            + f"), but StartRendering failed: {exc}"
        ) from exc
    if not ok:
        raise ResolveHelpersError(
            "The jobs were queued ("
            + ", ".join(job_ids)
            + "), but StartRendering returned false."
        )
    for report in reports:
        report.started = True
    return reports


def _queue_one(project: object, job: RenderJob) -> RenderReport:
    report = RenderReport(
        timeline_name=job.timeline_name,
        preset_name=job.preset_name,
        output_folder=job.output_folder,
        file_name=job.file_name,
    )
    try:
        timeline = _find_timeline(project, job.timeline_name)
        if not _call(project, "SetCurrentTimeline", timeline):
            raise ResolveHelpersError(
                f"Could not set the current timeline to {job.timeline_name!r}."
            )
        if not _call(project, "LoadRenderPreset", job.preset_name):
            known = _preset_names(project)
            suffix = f" GetRenderPresetList returned: {', '.join(known)}." if known else ""
            raise ResolveHelpersError(
                f"Could not load render preset {job.preset_name!r}.{suffix}"
            )
        settings = {"TargetDir": job.output_folder, "CustomName": job.file_name}
        if not _call(project, "SetRenderSettings", settings):
            raise ResolveHelpersError(
                "SetRenderSettings returned false for TargetDir and CustomName."
            )
        job_id = _call(project, "AddRenderJob")
        if not isinstance(job_id, str) or job_id == "":
            raise ResolveHelpersError(
                "AddRenderJob did not return a job id string. The scripting docs "
                f"say it returns a unique job id. The value was {job_id!r}."
            )
        report.job_id = job_id
    except ResolveHelpersError as exc:
        report.error = str(exc)
    return report


def _find_timeline(project: object, name: str) -> object:
    count = _call(project, "GetTimelineCount")
    try:
        total = int(count)
    except (TypeError, ValueError) as exc:
        raise ResolveHelpersError(f"GetTimelineCount returned {count!r}.") from exc
    matches = []
    for index in range(1, total + 1):
        timeline = _call(project, "GetTimelineByIndex", index)
        if timeline is None:
            continue
        if _call(timeline, "GetName") == name:
            matches.append(timeline)
    if not matches:
        raise ResolveHelpersError(f"No timeline named {name!r}.")
    if len(matches) > 1:
        raise ResolveHelpersError(f"More than one timeline is named {name!r}.")
    return matches[0]


def _preset_names(project: object) -> list[str]:
    getter = getattr(project, "GetRenderPresetList", None)
    if not callable(getter):
        return []
    try:
        raw = getter()
    except Exception:
        return []
    if not raw:
        return []
    names: list[str] = []
    for item in raw:
        if isinstance(item, str):
            names.append(item)
            continue
        if isinstance(item, dict):
            for key in ("Name", "name", "PresetName"):
                if item.get(key):
                    names.append(str(item[key]))
                    break
    return names


def _current_timeline(project: object) -> object:
    timeline = _call(project, "GetCurrentTimeline")
    if timeline is None:
        raise ResolveHelpersError("No timeline is open.")
    return timeline


def _frame_rate(timeline: object, project: object) -> str:
    value = _setting(timeline, "timelineFrameRate")
    if value:
        return value
    value = _setting(project, "timelineFrameRate")
    if value:
        return value
    raise ResolveHelpersError(
        "Could not read timelineFrameRate from the timeline or the project."
    )


def _setting(obj: object, name: str) -> str:
    getter = getattr(obj, "GetSetting", None)
    if not callable(getter):
        return ""
    try:
        value = getter(name)
    except Exception as exc:
        raise ResolveHelpersError(f"GetSetting({name!r}) failed: {exc}") from exc
    if value is None:
        return ""
    return str(value).strip()


def _timebase(frame_rate: str):
    try:
        return parse_frame_rate(frame_rate)
    except ValueError as exc:
        raise ResolveHelpersError(str(exc)) from exc


def _ensure_folder(pool: object, parent: object, name: str) -> object:
    for folder in _subfolders(parent):
        if _call(folder, "GetName") == name:
            return folder
    created = _call(pool, "AddSubFolder", parent, name)
    if created is None:
        raise ResolveHelpersError(f"AddSubFolder returned nothing for {name!r}.")
    return created


def _subfolders(folder: object) -> list[object]:
    getter = getattr(folder, "GetSubFolderList", None)
    if not callable(getter):
        raise ResolveHelpersError("The media pool folder has no GetSubFolderList method.")
    try:
        listing = getter()
    except Exception as exc:
        raise ResolveHelpersError(f"GetSubFolderList failed: {exc}") from exc
    if listing is None:
        return []
    if isinstance(listing, dict):
        return list(listing.values())
    return list(listing)


def _set_metadata(clip: object, key: str, value: str) -> None:
    result = _call(clip, "SetMetadata", key, value)
    if result is False or result is None:
        raise ResolveHelpersError(
            f"SetMetadata({key!r}) did not return true (got {result!r}). "
            "The scripting docs describe the call but do not list the legal keys."
        )


def _add_marker(timeline: object, marker: PreparedMarker) -> bool:
    result = _call(
        timeline,
        "AddMarker",
        marker.frame,
        marker.colour,
        marker.name,
        marker.note,
        marker.duration,
        "",
    )
    if result is True:
        return True
    if result is False:
        return False
    raise ResolveHelpersError(f"AddMarker returned {result!r}.")


def _as_list(value: object) -> list[object]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _call(obj: object, name: str, *args: object) -> object:
    method: Callable[..., object] | None = getattr(obj, name, None)
    if not callable(method):
        raise ResolveHelpersError(f"{type(obj).__name__} has no {name} method.")
    try:
        return method(*args)
    except ResolveHelpersError:
        raise
    except Exception as exc:
        raise ResolveHelpersError(f"{name} failed: {exc}") from exc
