"""Command arguments, environment variables, and the optional path files.

Precedence for a path is the command line, then the environment variable,
then the path file next to the script. ``--start`` on the command line is the
only way to start renders when the CSV path also came from the command line.
The environment variable and the path file can request a start only when they
also supplied the CSV path. That keeps a leftover environment variable from
starting renders for a one-off command.
"""

from __future__ import annotations

from typing import Mapping

from resolve_helpers.errors import ResolveHelpersError


class UsageError(ResolveHelpersError):
    """The command line, environment, or path file does not say what to do."""


def import_folder(
    folder_arg: str | None,
    environ: Mapping[str, str],
    path_file_text: str | None,
) -> str:
    if folder_arg:
        return folder_arg
    env = (environ.get("RESOLVE_HELPERS_SEQUENCE_DIR") or "").strip()
    if env:
        return env
    lines = _lines(path_file_text)
    if len(lines) > 1:
        raise UsageError("import-sequences.path should contain one folder path.")
    if lines:
        return lines[0]
    raise UsageError(
        "Give a folder, set RESOLVE_HELPERS_SEQUENCE_DIR, or write the folder "
        "on one line in import-sequences.path next to the script."
    )


def marker_target(
    action_arg: str | None,
    path_arg: str | None,
    environ: Mapping[str, str],
    path_file_text: str | None,
) -> tuple[str, str]:
    env_action = (environ.get("RESOLVE_HELPERS_MARKERS_ACTION") or "").strip().lower()
    env_path = (environ.get("RESOLVE_HELPERS_MARKERS_CSV") or "").strip()
    action = action_arg or env_action or None
    path = path_arg or env_path or None
    if action is None or not path:
        file_action, file_path = _marker_file(path_file_text)
        if action is None:
            action = file_action
        if not path:
            path = file_path
    action = (action or "").lower()
    path = path or ""
    if action not in {"export", "import"}:
        raise UsageError(
            "Give export or import, set RESOLVE_HELPERS_MARKERS_ACTION, or put "
            "the action on the first content line of markers-to-csv.path."
        )
    if not path:
        raise UsageError(
            "Give a CSV path, set RESOLVE_HELPERS_MARKERS_CSV, or put the path "
            "in markers-to-csv.path."
        )
    return action, path


def render_target(
    path_arg: str | None,
    start_flag: bool,
    environ: Mapping[str, str],
    path_file_text: str | None,
) -> tuple[str, bool]:
    env_path = (environ.get("RESOLVE_HELPERS_RENDER_CSV") or "").strip()
    file_start = False
    if path_arg:
        path = path_arg
        source = "argv"
    elif env_path:
        path = env_path
        source = "env"
    else:
        file_path, file_start = _render_file(path_file_text)
        if not file_path:
            raise UsageError(
                "Give a CSV path, set RESOLVE_HELPERS_RENDER_CSV, or put the path "
                "in render-from-list.path."
            )
        path = file_path
        source = "file"
    if start_flag:
        start = True
    elif source == "env":
        start = _start_flag(environ.get("RESOLVE_HELPERS_RENDER_START"))
    elif source == "file":
        start = file_start
    else:
        start = False
    return path, start


def _lines(text: str | None) -> list[str]:
    if not text:
        return []
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append(stripped)
    return lines


def _marker_file(text: str | None) -> tuple[str | None, str | None]:
    action = None
    path = None
    for line in _lines(text):
        lower = line.lower()
        if lower in {"export", "import"} and action is None:
            action = lower
            continue
        if path is None:
            path = line
            continue
        raise UsageError("markers-to-csv.path should contain an action and one path.")
    return action, path


def _render_file(text: str | None) -> tuple[str | None, bool]:
    path = None
    start = False
    seen_flag = False
    for line in _lines(text):
        lower = line.lower()
        if lower in {"start", "nostart"}:
            if seen_flag:
                raise UsageError("render-from-list.path repeats start or nostart.")
            seen_flag = True
            start = lower == "start"
            continue
        if path is None:
            path = line
            continue
        raise UsageError("render-from-list.path should contain one CSV path.")
    return path, start


def _start_flag(value: str | None) -> bool:
    if value is None or value.strip() == "":
        return False
    text = value.strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    raise UsageError(
        "RESOLVE_HELPERS_RENDER_START must be 1, true, yes, on, 0, false, no, or off."
    )
