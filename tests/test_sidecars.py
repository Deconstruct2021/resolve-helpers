from pathlib import Path

from resolve_helpers.sequences import discover
from resolve_helpers.sidecars import MAX_SIDECAR_BYTES, find_sidecar


def _sequence(tmp_path: Path):
    folder = tmp_path / "plate"
    folder.mkdir()
    for frame in (1, 2):
        (folder / f"plate_{frame:04d}.png").write_bytes(b"x")
    return discover(folder).sequences[0]


def test_txt_and_json_go_to_different_fields(tmp_path):
    sequence = _sequence(tmp_path)
    (tmp_path / "plate" / "plate.txt").write_text("line one\r\nline two\r\n", encoding="utf-8")
    (tmp_path / "plate" / "plate.json").write_bytes(b'\xef\xbb\xbf{"shot": "plate"}\n')
    sidecar = find_sidecar(sequence)
    assert sidecar.comments == "line one\nline two"
    assert sidecar.comments_file == "plate.txt"
    assert sidecar.description == '{"shot": "plate"}'
    assert sidecar.description_file == "plate.json"
    assert sidecar.error is None


def test_prefix_fallback_and_preferred_stripped_name(tmp_path):
    sequence = _sequence(tmp_path)
    folder = tmp_path / "plate"
    (folder / "plate_.txt").write_text("fallback\n", encoding="utf-8")
    sidecar = find_sidecar(sequence)
    assert sidecar.comments == "fallback"
    assert sidecar.comments_file == "plate_.txt"

    (folder / "plate.txt").write_text("preferred\n", encoding="utf-8")
    sidecar = find_sidecar(sequence)
    assert sidecar.comments == "preferred"
    assert sidecar.comments_file == "plate.txt"


def test_case_insensitive_name(tmp_path):
    sequence = _sequence(tmp_path)
    (tmp_path / "plate" / "Plate.TXT").write_text("Note\n", encoding="utf-8")
    sidecar = find_sidecar(sequence)
    assert sidecar.comments == "Note"
    assert sidecar.comments_file == "Plate.TXT"


def test_unrelated_text_file_is_ignored(tmp_path):
    sequence = _sequence(tmp_path)
    (tmp_path / "plate" / "readme.txt").write_text("nope\n", encoding="utf-8")
    (tmp_path / "plate" / "plate_0001.txt").write_text("nope\n", encoding="utf-8")
    sidecar = find_sidecar(sequence)
    assert sidecar.comments is None
    assert sidecar.description is None
    assert sidecar.error is None


def test_empty_file_is_ignored_and_bad_files_are_errors(tmp_path):
    sequence = _sequence(tmp_path)
    folder = tmp_path / "plate"
    (folder / "plate.txt").write_bytes(b"\n")
    (folder / "plate.json").write_bytes(b"\xff\xfe not utf-8")
    sidecar = find_sidecar(sequence)
    assert sidecar.comments is None
    assert sidecar.description is None
    assert sidecar.error is not None
    assert "not UTF-8" in sidecar.error

    (folder / "plate.json").write_bytes(b"x" * (MAX_SIDECAR_BYTES + 1))
    sidecar = find_sidecar(sequence)
    assert "65536" in sidecar.error


def test_empty_prefix_uses_the_folder_name(tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    (folder / "0001.exr").write_bytes(b"x")
    (folder / "0002.exr").write_bytes(b"x")
    (folder / "plates.txt").write_text("folder note\n", encoding="utf-8")
    sequence = discover(folder).sequences[0]
    assert sequence.prefix == ""
    sidecar = find_sidecar(sequence)
    assert sidecar.comments == "folder note"
