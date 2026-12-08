"""Find numbered image sequences on disk.

A sequence is a run of at least two files in one directory that share a
prefix, an extension, and a digit width, with no gaps in the frame numbers.
The pixels are not opened. ``ImportMedia`` is given one continuous
``StartIndex``/``EndIndex`` range, so a gap becomes two sequences rather than
a request for a file that is not there.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from resolve_helpers.errors import ResolveHelpersError

IMAGE_EXTENSIONS = frozenset({".png", ".exr", ".jpg", ".jpeg", ".tif", ".tiff"})
_FRAME_NAME = re.compile(r"^(?P<prefix>.*?)(?P<digits>\d+)$")
_SEPARATORS = "._- "


@dataclass(frozen=True, slots=True)
class FrameName:
    prefix: str
    frame: int
    padding: int
    extension: str


@dataclass(frozen=True, slots=True)
class ImageSequence:
    directory: Path
    prefix: str
    extension: str
    padding: int
    start: int
    end: int

    @property
    def frame_count(self) -> int:
        return self.end - self.start + 1

    @property
    def stripped_prefix(self) -> str:
        return self.prefix.rstrip(_SEPARATORS)

    def pattern(self) -> str:
        """Path Resolve's ``ImportMedia`` example uses, with a ``%0Nd`` frame."""

        filename = f"{self.prefix}%0{self.padding}d{self.extension}"
        return str(self.directory / filename)


@dataclass(frozen=True, slots=True)
class Scan:
    sequences: tuple[ImageSequence, ...]
    errors: tuple[str, ...]
    skipped: tuple[str, ...]


def parse_frame_filename(name: str) -> FrameName | None:
    """Return the trailing frame number, or None if this is not a sequence frame."""

    extension = Path(name).suffix
    if extension.lower() not in IMAGE_EXTENSIONS:
        return None
    stem = name[: -len(extension)] if extension else name
    match = _FRAME_NAME.fullmatch(stem)
    if match is None:
        return None
    digits = match.group("digits")
    return FrameName(
        prefix=match.group("prefix"),
        frame=int(digits),
        padding=len(digits),
        extension=extension,
    )


def discover(root: Path) -> Scan:
    """Walk ``root`` and group sequence frames. ``root`` must be a directory."""

    folder = Path(root).expanduser()
    if not folder.exists():
        raise ResolveHelpersError(f"Folder does not exist: {folder}")
    if not folder.is_dir():
        raise ResolveHelpersError(f"Not a folder: {folder}")
    folder = folder.resolve()

    paths: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(name for name in dirnames if not name.startswith("."))
        directory = Path(dirpath)
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            path = directory / name
            if path.is_file():
                paths.append(path)
    return group_frame_paths(paths)


def group_frame_paths(paths: list[Path]) -> Scan:
    """Group frame paths. ``discover`` uses this after it has listed real files."""

    grouped: dict[tuple[Path, str, str, int], list[tuple[int, Path, str]]] = {}
    for path in paths:
        parsed = parse_frame_filename(path.name)
        if parsed is None:
            continue
        key = (path.parent, parsed.prefix, parsed.extension.lower(), parsed.padding)
        grouped.setdefault(key, []).append((parsed.frame, path, parsed.extension))

    sequences: list[ImageSequence] = []
    errors: list[str] = []
    skipped: list[str] = []
    for (directory, prefix, _extension, padding), items in sorted(
        grouped.items(),
        key=lambda item: (str(item[0][0]), item[0][1], item[0][2], item[0][3]),
    ):
        spellings = sorted({extension for _frame, _path, extension in items})
        if len(spellings) > 1:
            errors.append(
                f"Mixed extension spelling in {directory} for prefix {prefix!r}: "
                + ", ".join(spellings)
            )
            continue
        by_frame: dict[int, list[Path]] = {}
        for frame, path, _extension in items:
            by_frame.setdefault(frame, []).append(path)
        duplicates = [frame for frame, paths in by_frame.items() if len(paths) > 1]
        if duplicates:
            frame = min(duplicates)
            names = ", ".join(path.name for path in by_frame[frame])
            errors.append(
                f"Duplicate frame {frame} in {directory} for prefix {prefix!r}: {names}"
            )
            continue
        ordered = sorted(items, key=lambda item: item[0])
        for run in _contiguous_runs(ordered):
            if len(run) < 2:
                skipped.append(
                    f"Skipped {run[0][1]} (a single numbered frame is not a sequence)"
                )
                continue
            if "%" in prefix:
                errors.append(
                    f"Skipped frames in {directory} with prefix {prefix!r} because "
                    "'%' would clash with the ImportMedia %0Nd pattern."
                )
                continue
            sequences.append(
                ImageSequence(
                    directory=directory,
                    prefix=prefix,
                    extension=spellings[0],
                    padding=padding,
                    start=run[0][0],
                    end=run[-1][0],
                )
            )
    sequences.sort(
        key=lambda sequence: (
            str(sequence.directory),
            sequence.prefix,
            sequence.extension,
            sequence.start,
        )
    )
    return Scan(tuple(sequences), tuple(errors), tuple(skipped))


def bin_name_for(sequence: ImageSequence, sequences_in_directory: int) -> str:
    """Folder name when the directory holds one sequence, otherwise the prefix."""

    if sequences_in_directory <= 1:
        return sequence.directory.name or sequence.stripped_prefix or _extension_label(sequence)
    if sequence.stripped_prefix:
        return sequence.stripped_prefix
    return _extension_label(sequence)


def bin_names(sequences: tuple[ImageSequence, ...] | list[ImageSequence]) -> dict[ImageSequence, str]:
    counts: dict[Path, int] = {}
    for sequence in sequences:
        counts[sequence.directory] = counts.get(sequence.directory, 0) + 1
    return {
        sequence: bin_name_for(sequence, counts[sequence.directory])
        for sequence in sequences
    }


def _extension_label(sequence: ImageSequence) -> str:
    return sequence.extension.lstrip(".") or "sequences"


def _contiguous_runs(
    ordered: list[tuple[int, Path, str]],
) -> list[list[tuple[int, Path, str]]]:
    runs: list[list[tuple[int, Path, str]]] = []
    run: list[tuple[int, Path, str]] = []
    for item in ordered:
        if run and item[0] != run[-1][0] + 1:
            runs.append(run)
            run = []
        run.append(item)
    if run:
        runs.append(run)
    return runs
