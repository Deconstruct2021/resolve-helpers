import re
from pathlib import Path

from resolve_helpers.sequences import discover
from resolve_helpers.sidecars import find_sidecar

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "sequences"

_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
# Pieces are joined so this file does not contain the private strings it looks for.
_FORBIDDEN = (
    "cursor" + "agent",
    "cursor" + ".com",
    "Deconstruct" + "2021",
    "/home/" + "ubuntu",
    "/Users/" + "ubuntu",
)


def test_example_sequences_match_the_documented_layout():
    scan = discover(EXAMPLES)
    assert scan.errors == ()
    found = {
        (sequence.directory.name, sequence.prefix, sequence.extension.lower(), sequence.start, sequence.end)
        for sequence in scan.sequences
    }
    assert found == {
        ("plate", "plate_", ".png", 1, 3),
        ("grade", "grade.", ".jpg", 1001, 1003),
        ("wedges", "wedge_", ".tif", 1, 3),
        ("wedges", "other_", ".exr", 1, 3),
    }
    by_dir = {}
    for sequence in scan.sequences:
        by_dir.setdefault(sequence.directory.name, []).append(sequence)
    plate = by_dir["plate"][0]
    grade = by_dir["grade"][0]
    assert find_sidecar(plate).comments == "Synthetic plate note."
    assert find_sidecar(grade).description.startswith("{")
    assert "grade" in find_sidecar(grade).description
    for sequence in by_dir["wedges"]:
        sidecar = find_sidecar(sequence)
        assert sidecar.comments is None
        assert sidecar.description is None
    for path in (EXAMPLES / "plate").glob("*.png"):
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for path in (EXAMPLES / "wedges").glob("*.tif"):
        header = path.read_bytes()[:4]
        assert header == b"II*\x00"
    for path in list((EXAMPLES / "grade").glob("*.jpg")) + list((EXAMPLES / "wedges").glob("*.exr")):
        assert path.read_bytes() == b""


def test_repository_text_has_no_private_details():
    checked = 0
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(
            part in {".git", ".pytest_cache", "__pycache__", "build", "dist"} or part.endswith(".egg-info")
            for part in path.parts
        ):
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr"}:
            continue
        text = path.read_text(encoding="utf-8")
        checked += 1
        for forbidden in _FORBIDDEN:
            assert forbidden not in text, f"{forbidden} in {path}"
        assert _EMAIL.search(text) is None, f"email-like text in {path}"
    assert checked > 10
