"""Command-line entry points.

``*_main`` returns a process exit code. ``*_entry`` is what the installed
commands call. The files in ``scripts/`` call ``*_main`` as well, so the same
code runs from a checkout and from the Scripts menu.
"""

from __future__ import annotations

import argparse
import builtins
import os
import sys
from pathlib import Path
from typing import Mapping, Sequence

from resolve_helpers.arguments import UsageError, import_folder, marker_target, render_target
from resolve_helpers.connection import connect_resolve
from resolve_helpers.csvio import read_markers_csv, read_render_csv, write_markers_csv
from resolve_helpers.errors import ResolveHelpersError
from resolve_helpers.resolve_calls import (
    ImportReport,
    MarkerExport,
    MarkerImportResult,
    RenderReport,
    current_project,
    describe_imports,
    export_markers,
    import_image_sequences,
    import_markers,
    queue_render_jobs,
)
from resolve_helpers.sequences import discover
from resolve_helpers.sidecars import find_sidecar


def import_sequences_entry() -> None:
    sys.exit(import_sequences_main())


def markers_entry() -> None:
    sys.exit(markers_main())


def render_entry() -> None:
    sys.exit(render_main())


def import_sequences_main(
    argv: Sequence[str] | None = None,
    *,
    script_dir: Path | None = None,
    environ: Mapping[str, str] | None = None,
    injected_resolve: object = None,
    resolve_factory=None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="import-sequences",
        description=(
            "Find numbered image sequences under a folder and import each one "
            "into the current Resolve project as a single media pool clip."
        ),
    )
    parser.add_argument(
        "folder",
        nargs="?",
        help=(
            "Folder to scan. If omitted, RESOLVE_HELPERS_SEQUENCE_DIR is used, "
            "then import-sequences.path next to the script."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the sequences. Does not connect to Resolve.",
    )
    try:
        namespace = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return _exit_code(exc)
    env = os.environ if environ is None else environ
    try:
        folder = import_folder(
            namespace.folder,
            env,
            _path_file_text(script_dir, "import-sequences.path"),
        )
        scan = discover(Path(folder))
    except UsageError as exc:
        print(exc, file=sys.stderr)
        return 2
    except ResolveHelpersError as exc:
        print(exc, file=sys.stderr)
        return 1
    for message in scan.errors:
        print(message, file=sys.stderr)
    for message in scan.skipped:
        print(message)
    if not scan.sequences:
        print("No numbered image sequences found.", file=sys.stderr)
        return 1
    sidecars = {sequence: find_sidecar(sequence) for sequence in scan.sequences}
    if namespace.dry_run:
        reports = describe_imports(scan.sequences, sidecars)
        for report in reports:
            _print_import(report, dry_run=True)
        return 1 if scan.errors or any(report.error for report in reports) else 0
    try:
        project = current_project(_connect(injected_resolve, resolve_factory))
        reports = import_image_sequences(project, scan.sequences, sidecars)
    except ResolveHelpersError as exc:
        print(exc, file=sys.stderr)
        return 1
    for report in reports:
        _print_import(report, dry_run=False)
    if scan.errors or any(report.error for report in reports):
        return 1
    return 0


def markers_main(
    argv: Sequence[str] | None = None,
    *,
    script_dir: Path | None = None,
    environ: Mapping[str, str] | None = None,
    injected_resolve: object = None,
    resolve_factory=None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="markers-to-csv",
        description=(
            "Export markers on the current timeline to CSV, or add markers "
            "from a CSV in the same format."
        ),
    )
    parser.add_argument("action", nargs="?", choices=("export", "import"))
    parser.add_argument("csv_path", nargs="?")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="For import, parse the CSV and print the rows. Export has no dry run.",
    )
    try:
        namespace = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return _exit_code(exc)
    env = os.environ if environ is None else environ
    try:
        action, csv_path = marker_target(
            namespace.action,
            namespace.csv_path,
            env,
            _path_file_text(script_dir, "markers-to-csv.path"),
        )
        if namespace.dry_run and action == "export":
            raise UsageError("export reads the current timeline and has no dry run.")
        path = Path(csv_path)
        if action == "import":
            rows = read_markers_csv(path)
    except UsageError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (ResolveHelpersError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if action == "import" and namespace.dry_run:
        noun = "row" if len(rows) == 1 else "rows"
        print(f"{len(rows)} marker {noun} in {path}")
        for row in rows:
            frame = "" if row.frame is None else str(row.frame)
            print(
                f"{row.timecode}\t{frame}\t{row.colour}\t{row.name}\t"
                f"{row.duration}\t{row.note}"
            )
        return 0
    try:
        project = current_project(_connect(injected_resolve, resolve_factory))
        if action == "export":
            exported = export_markers(project)
            write_markers_csv(path, exported.rows)
        else:
            results = import_markers(project, rows)
    except ResolveHelpersError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if action == "export":
        _print_export(exported, path)
        return 0
    return _print_marker_import(results)


def render_main(
    argv: Sequence[str] | None = None,
    *,
    script_dir: Path | None = None,
    environ: Mapping[str, str] | None = None,
    injected_resolve: object = None,
    resolve_factory=None,
) -> int:
    parser = argparse.ArgumentParser(
        prog="render-from-list",
        description=(
            "Add render jobs from a CSV. Jobs are not started unless --start "
            "is passed."
        ),
    )
    parser.add_argument(
        "csv_path",
        nargs="?",
        help=(
            "CSV of jobs. If omitted, RESOLVE_HELPERS_RENDER_CSV is used, "
            "then render-from-list.path next to the script."
        ),
    )
    parser.add_argument(
        "--start",
        action="store_true",
        help="Start the jobs added by this run. Other queued jobs are not named.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse the CSV and print the jobs. Does not connect to Resolve.",
    )
    try:
        namespace = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return _exit_code(exc)
    env = os.environ if environ is None else environ
    try:
        csv_path, start = render_target(
            namespace.csv_path,
            namespace.start,
            env,
            _path_file_text(script_dir, "render-from-list.path"),
        )
        jobs = read_render_csv(Path(csv_path))
    except UsageError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (ResolveHelpersError, ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    if not jobs:
        print("The CSV has no render jobs.", file=sys.stderr)
        return 1
    if namespace.dry_run:
        for job in jobs:
            print(
                f"dry-run: {job.timeline_name} | {job.preset_name} | "
                f"{job.output_folder} | {job.file_name}"
            )
        if start:
            print("Start was requested. Dry run does not queue or start renders.")
        else:
            print("Dry run does not queue or start renders.")
        return 0
    try:
        project = current_project(_connect(injected_resolve, resolve_factory))
        reports = queue_render_jobs(project, jobs, start=start)
    except ResolveHelpersError as exc:
        print(exc, file=sys.stderr)
        return 1
    for report in reports:
        _print_render(report, start)
    if any(report.error for report in reports):
        if start:
            print(
                "Nothing was started because at least one row failed. "
                "Jobs that were queued are still in the queue.",
                file=sys.stderr,
            )
        return 1
    noun = "job" if len(reports) == 1 else "jobs"
    if start:
        print(f"Started {len(reports)} {noun}.")
    else:
        print(f"Queued {len(reports)} {noun} without starting them.")
    return 0


def _connect(injected: object, factory) -> object:
    if factory is not None:
        return factory()
    if injected is None:
        injected = getattr(builtins, "resolve", None)
    return connect_resolve(injected)


def _path_file_text(script_dir: Path | None, name: str) -> str | None:
    if script_dir is None:
        return None
    path = Path(script_dir) / name
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ResolveHelpersError(f"{name} is not UTF-8.") from exc


def _print_import(report: ImportReport, *, dry_run: bool) -> None:
    if report.error and not dry_run:
        state = "error"
    elif report.error:
        state = "error"
    elif dry_run:
        state = "dry-run"
    else:
        state = "imported"
    extras = []
    if report.comments_file:
        extras.append(f"comments={report.comments_file}")
    if report.description_file:
        extras.append(f"description={report.description_file}")
    suffix = f" ({', '.join(extras)})" if extras else ""
    print(
        f"{state}: bin {report.bin_name}: {report.pattern} "
        f"[{report.start}-{report.end}]{suffix}"
    )
    if report.error:
        print(f"  {report.error}", file=sys.stderr)


def _print_export(exported: MarkerExport, path: Path) -> None:
    count = len(exported.rows)
    noun = "marker" if count == 1 else "markers"
    print(
        f"Wrote {count} {noun} from {exported.timeline_name!r} "
        f"(start {exported.start_timecode}, frame rate {exported.frame_rate}) to {path}"
    )


def _print_marker_import(results: list[MarkerImportResult]) -> int:
    failed = False
    for result in results:
        if result.warning:
            print(result.warning, file=sys.stderr)
        if result.error:
            failed = True
            print(
                f"error: frame {result.frame} {result.colour}: {result.error}",
                file=sys.stderr,
            )
        else:
            print(f"added: frame {result.frame} {result.colour}")
    if not results:
        print("No marker rows.")
    if failed:
        return 1
    added = sum(result.added for result in results)
    noun = "marker" if added == 1 else "markers"
    print(f"Added {added} {noun}.")
    return 0


def _print_render(report: RenderReport, start: bool) -> None:
    label = (
        f"{report.timeline_name} | {report.preset_name} | "
        f"{report.output_folder} | {report.file_name}"
    )
    if report.error:
        print(f"error: {label}", file=sys.stderr)
        print(f"  {report.error}", file=sys.stderr)
        return
    if report.started:
        print(f"started: {report.job_id}: {label}")
    elif start:
        print(f"queued, not started: {report.job_id}: {label}")
    else:
        print(f"queued: {report.job_id}: {label}")


def _exit_code(exc: SystemExit) -> int:
    if exc.code is None:
        return 0
    if isinstance(exc.code, int):
        return exc.code
    return 1
