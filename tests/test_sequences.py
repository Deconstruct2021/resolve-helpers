from pathlib import Path

import pytest

from resolve_helpers.errors import ResolveHelpersError
from resolve_helpers.sequences import (
    bin_names,
    discover,
    group_frame_paths,
    parse_frame_filename,
)


def _touch(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(b"frame")
    return path


def _sequence(directory: Path, prefix: str, frames, ext=".png", padding=4):
    for frame in frames:
        _touch(directory, f"{prefix}{frame:0{padding}d}{ext}")


def test_parse_frame_filename_extensions():
    assert parse_frame_filename("plate_0001.png").frame == 1
    assert parse_frame_filename("plate_0001.png").padding == 4
    assert parse_frame_filename("plate_0001.png").prefix == "plate_"
    assert parse_frame_filename("grade.1001.jpg").prefix == "grade."
    assert parse_frame_filename("grade.1001.jpeg").extension == ".jpeg"
    assert parse_frame_filename("wedge_001.tif").padding == 3
    assert parse_frame_filename("other_001.tiff").extension == ".tiff"
    assert parse_frame_filename("other_001.EXR").extension == ".EXR"
    assert parse_frame_filename("note.txt") is None
    assert parse_frame_filename("still.png") is None
    assert parse_frame_filename("clip_a1b2.png").frame == 2


def test_groups_a_contiguous_run_and_uses_absolute_pattern(tmp_path):
    folder = tmp_path / "plate"
    _sequence(folder, "plate_", [1, 2, 3])
    scan = discover(tmp_path)
    assert scan.errors == ()
    assert len(scan.sequences) == 1
    sequence = scan.sequences[0]
    assert sequence.start == 1
    assert sequence.end == 3
    assert sequence.frame_count == 3
    assert sequence.pattern().endswith(str(Path("plate") / "plate_%04d.png"))
    assert Path(sequence.pattern()).is_absolute()
    assert bin_names(scan.sequences)[sequence] == "plate"


def test_gap_splits_the_run_and_a_single_frame_is_skipped(tmp_path):
    folder = tmp_path / "gap"
    _sequence(folder, "gap_", [1, 2, 4, 5])
    _touch(folder, "gap_0008.png")
    scan = discover(folder)
    ranges = [(item.start, item.end) for item in scan.sequences]
    assert ranges == [(1, 2), (4, 5)]
    assert len(scan.skipped) == 1
    assert "gap_0008.png" in scan.skipped[0]


def test_several_sequences_in_one_folder_use_the_prefix(tmp_path):
    folder = tmp_path / "wedges"
    _sequence(folder, "wedge_", [1, 2], padding=3, ext=".tif")
    _sequence(folder, "other_", [1, 2], padding=3, ext=".exr")
    scan = discover(folder)
    names = bin_names(scan.sequences)
    by_prefix = {sequence.prefix: names[sequence] for sequence in scan.sequences}
    assert by_prefix == {"wedge_": "wedge", "other_": "other"}


def test_empty_prefix_uses_the_folder_or_the_extension(tmp_path):
    alone = tmp_path / "plates"
    _sequence(alone, "", [1, 2], ext=".exr")
    scan = discover(alone)
    assert bin_names(scan.sequences)[scan.sequences[0]] == "plates"

    mixed = tmp_path / "mixed"
    _sequence(mixed, "", [1, 2], ext=".exr")
    _sequence(mixed, "", [1, 2], ext=".png")
    scan = discover(mixed)
    labels = sorted(bin_names(scan.sequences).values())
    assert labels == ["exr", "png"]


def test_mixed_suffix_percent_prefix_and_repeated_listing(tmp_path):
    mixed = tmp_path / "mixed"
    _touch(mixed, "shot_0001.png")
    _touch(mixed, "shot_0002.PNG")
    percent = tmp_path / "percent"
    _touch(percent, "file%_0001.png")
    _touch(percent, "file%_0002.png")
    kept = tmp_path / "kept"
    _sequence(kept, "shot_", [1, 2])
    scan = discover(tmp_path)
    assert any("Mixed extension spelling" in message for message in scan.errors)
    assert any("%" in message for message in scan.errors)
    assert {sequence.prefix for sequence in scan.sequences} == {"shot_"}

    folder = Path("/shots/dup")
    repeated = group_frame_paths(
        [
            folder / "shot_0001.png",
            folder / "shot_0001.png",
            folder / "shot_0002.png",
        ]
    )
    assert repeated.sequences == ()
    assert "Duplicate frame 1" in repeated.errors[0]


def test_hidden_files_and_nested_folders_are_handled(tmp_path):
    _sequence(tmp_path / "a" / "nested", "nest_", [8, 9, 10])
    _touch(tmp_path / "a", ".hidden_0001.png")
    _touch(tmp_path / "a", ".hidden_0002.png")
    (tmp_path / "a" / ".ignored").mkdir()
    _sequence(tmp_path / "a" / ".ignored", "nope_", [1, 2])
    scan = discover(tmp_path)
    assert len(scan.sequences) == 1
    assert scan.sequences[0].start == 8
    assert scan.sequences[0].prefix == "nest_"


def test_padding_is_part_of_the_group(tmp_path):
    folder = tmp_path / "pad"
    _touch(folder, "shot_01.png")
    _touch(folder, "shot_02.png")
    _touch(folder, "shot_0003.png")
    _touch(folder, "shot_0004.png")
    scan = discover(folder)
    widths = sorted(sequence.padding for sequence in scan.sequences)
    assert widths == [2, 4]


def test_missing_folder(tmp_path):
    with pytest.raises(ResolveHelpersError):
        discover(tmp_path / "missing")
    file_path = tmp_path / "file.png"
    file_path.write_bytes(b"x")
    with pytest.raises(ResolveHelpersError):
        discover(file_path)


def test_non_sequence_files_are_ignored(tmp_path):
    folder = tmp_path / "bin"
    _sequence(folder, "plate_", [1, 2])
    _touch(folder, "plate.txt")
    _touch(folder, "plate.json")
    _touch(folder, "readme.md")
    scan = discover(folder)
    assert len(scan.sequences) == 1
    assert scan.errors == ()
