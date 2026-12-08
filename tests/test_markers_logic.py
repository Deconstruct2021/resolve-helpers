import pytest

from resolve_helpers.csvio import MarkerRow
from resolve_helpers.markers import as_frame_number, prepare_import, rows_from_markers
from resolve_helpers.timecode import Timebase


def test_api_float_keys_become_offsets_and_timecode():
    base = Timebase(24, False)
    rows = rows_from_markers(
        {
            96.0: {
                "color": "Green",
                "duration": 1.0,
                "note": "",
                "name": "Marker 1",
                "customData": "ignored",
            },
            0: {"color": "Blue", "duration": 1, "note": "Start", "name": "Open"},
        },
        "01:00:00:00",
        base,
    )
    assert [(row.frame, row.timecode, row.colour, row.name) for row in rows] == [
        (0, "01:00:00:00", "Blue", "Open"),
        (96, "01:00:04:00", "Green", "Marker 1"),
    ]
    assert rows[1].note == ""


def test_drop_frame_offset_uses_the_timeline_start():
    rows = rows_from_markers(
        {1800: {"color": "Red", "duration": 1, "note": "n", "name": "m"}},
        "00:00:00;00",
        Timebase(30, True),
    )
    assert rows[0].timecode == "00:01:00;02"


def test_import_uses_the_frame_column_and_warns_on_mismatch():
    base = Timebase(24, False)
    prepared = prepare_import(
        [
            MarkerRow("01:00:04:00", 96, "Green", "Ok", "", 1),
            MarkerRow("01:00:00:00", 96, "Yellow", "Wrong", "note", 2),
            MarkerRow("01:00:02:00", None, "Red", "From tc", "", 1),
        ],
        "01:00:00:00",
        base,
    )
    assert prepared[0].warning is None
    assert prepared[0].frame == 96
    assert prepared[1].frame == 96
    assert "does not match" in prepared[1].warning
    assert prepared[2].frame == 48


def test_import_rejects_a_timecode_before_the_start():
    with pytest.raises(ValueError, match="before"):
        prepare_import(
            [MarkerRow("00:59:00:00", None, "Red", "Early", "", 1)],
            "01:00:00:00",
            Timebase(24, False),
        )


def test_as_frame_number():
    assert as_frame_number(96.0, "frame") == 96
    assert as_frame_number("12.0", "frame") == 12
    with pytest.raises(ValueError):
        as_frame_number(1.5, "frame")
    with pytest.raises(ValueError):
        as_frame_number(True, "frame")
