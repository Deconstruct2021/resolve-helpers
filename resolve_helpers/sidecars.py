"""Read a ``.txt`` or ``.json`` file that sits next to a sequence.

The text is not interpreted. A ``.json`` file is still raw text. Newlines are
stored as ``\\n``, and one trailing newline is removed. The size cap is a
limit in this tool, not a documented Resolve limit.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from resolve_helpers.sequences import ImageSequence

MAX_SIDECAR_BYTES = 65536


@dataclass(frozen=True, slots=True)
class Sidecar:
    comments: str | None = None
    description: str | None = None
    comments_file: str | None = None
    description_file: str | None = None
    error: str | None = None


def find_sidecar(sequence: ImageSequence) -> Sidecar:
    """Match ``{prefix}.txt`` to Comments and ``{prefix}.json`` to Description.

    The prefix used for the file name has one trailing ``_``, ``.``, ``-``, or
    space removed when the sequence prefix ends with one of those. ``plate_``
    therefore matches ``plate.txt``. If that file is absent, ``plate_.txt`` is
    used. The same order applies to ``.json``.
    """

    comments, comments_file, comments_error = _load(sequence, ".txt")
    description, description_file, description_error = _load(sequence, ".json")
    errors = [item for item in (comments_error, description_error) if item]
    return Sidecar(
        comments=comments,
        description=description,
        comments_file=comments_file,
        description_file=description_file,
        error=" ".join(errors) or None,
    )


def _load(
    sequence: ImageSequence, extension: str
) -> tuple[str | None, str | None, str | None]:
    path = _match_file(sequence.directory, _candidate_names(sequence, extension))
    if path is None:
        return None, None, None
    try:
        text = _read(path)
    except ValueError as exc:
        return None, None, str(exc)
    if text is None:
        return None, None, None
    return text, path.name, None


def _candidate_names(sequence: ImageSequence, extension: str) -> list[str]:
    stripped = sequence.stripped_prefix
    raw = sequence.prefix
    names: list[str] = []
    if stripped:
        names.append(f"{stripped}{extension}")
    if raw and raw != stripped:
        names.append(f"{raw}{extension}")
    if not stripped:
        folder = sequence.directory.name
        if folder:
            names.append(f"{folder}{extension}")
    return names


def _match_file(directory: Path, names: list[str]) -> Path | None:
    """Match a sidecar by the name the directory actually lists.

    ``Path.is_file`` on Windows and macOS treats ``plate.txt`` and
    ``Plate.TXT`` as the same path, so the lookup uses ``iterdir`` and keeps
    the on-disk spelling.
    """

    if not names:
        return None
    entries = [path for path in directory.iterdir() if path.is_file()]
    by_name = {path.name: path for path in entries}
    for name in names:
        path = by_name.get(name)
        if path is not None:
            return path
    by_lower: dict[str, Path] = {}
    for path in sorted(entries, key=lambda item: item.name):
        by_lower.setdefault(path.name.lower(), path)
    for name in names:
        path = by_lower.get(name.lower())
        if path is not None:
            return path
    return None


def _read(path: Path) -> str | None:
    data = path.read_bytes()
    if len(data) > MAX_SIDECAR_BYTES:
        raise ValueError(
            f"{path.name} is {len(data)} bytes. Sidecars are limited to "
            f"{MAX_SIDECAR_BYTES} bytes."
        )
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name} is not UTF-8.") from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text.endswith("\n"):
        text = text[:-1]
    if text == "":
        return None
    return text
