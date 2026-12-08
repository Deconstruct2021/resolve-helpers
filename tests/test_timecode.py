import pytest

from resolve_helpers.timecode import (
    Timebase,
    format_timecode,
    parse_frame_rate,
    shift_timecode,
    timecode_to_frames,
)


def test_non_drop_known_values():
    base = Timebase(24, False)
    assert format_timecode(0, base) == "00:00:00:00"
    assert timecode_to_frames("01:00:00:00", base) == 24 * 3600
    assert format_timecode(24 * 3600 + 240, base) == "01:00:10:00"
    assert format_timecode(24 * 3600 * 24, base) == "24:00:00:00"
    assert format_timecode(1800, Timebase(30, False)) == "00:01:00:00"


def test_drop_frame_known_values():
    base = Timebase(30, True)
    assert format_timecode(0, base) == "00:00:00;00"
    assert timecode_to_frames("00:00:00;00", base) == 0
    assert format_timecode(1799, base) == "00:00:59;29"
    assert format_timecode(1800, base) == "00:01:00;02"
    assert timecode_to_frames("00:01:00;02", base) == 1800
    assert format_timecode(17982, base) == "00:10:00;00"
    assert timecode_to_frames("00:10:00;00", base) == 17982
    assert shift_timecode("00:00:59;29", 1, base) == "00:01:00;02"


def test_drop_frame_59_94_one_minute():
    base = Timebase(60, True)
    assert format_timecode(0, base) == "00:00:00;00"
    assert timecode_to_frames("00:01:00;04", base) == 3600
    assert format_timecode(3600, base) == "00:01:00;04"


def test_roundtrip_every_frame_in_the_first_stretch():
    cases = (
        (Timebase(24, False), 5000),
        (Timebase(30, False), 5000),
        (Timebase(30, True), 20000),
        (Timebase(60, True), 8000),
    )
    for timebase, count in cases:
        for frame in range(count):
            text = format_timecode(frame, timebase)
            assert timecode_to_frames(text, timebase) == frame


def test_dropped_labels_are_rejected():
    base = Timebase(30, True)
    with pytest.raises(ValueError):
        timecode_to_frames("00:01:00;00", base)
    with pytest.raises(ValueError):
        timecode_to_frames("00:01:00;01", base)


def test_loose_timecode_spelling_is_accepted():
    base = Timebase(24, False)
    assert timecode_to_frames("1:2:3:4", base) == ((1 * 3600 + 2 * 60 + 3) * 24) + 4
    assert timecode_to_frames("01:00:00;00", base) == 24 * 3600


def test_bad_timecode():
    base = Timebase(24, False)
    with pytest.raises(ValueError):
        timecode_to_frames("01:00:00", base)
    with pytest.raises(ValueError):
        timecode_to_frames("01:60:00:00", base)
    with pytest.raises(ValueError):
        timecode_to_frames("01:00:00:24", base)
    with pytest.raises(ValueError):
        format_timecode(-1, base)


def test_parse_frame_rate():
    assert parse_frame_rate("24") == Timebase(24, False)
    assert parse_frame_rate("23.976") == Timebase(24, False)
    assert parse_frame_rate("23.98") == Timebase(24, False)
    assert parse_frame_rate("25") == Timebase(25, False)
    assert parse_frame_rate("29.97") == Timebase(30, False)
    assert parse_frame_rate("29.97 DF") == Timebase(30, True)
    assert parse_frame_rate("29.97DF") == Timebase(30, True)
    assert parse_frame_rate("59.94 df") == Timebase(60, True)
    assert parse_frame_rate("30 NDF") == Timebase(30, False)
    with pytest.raises(ValueError):
        parse_frame_rate("24 DF")
    with pytest.raises(ValueError):
        parse_frame_rate("12")
    with pytest.raises(ValueError):
        parse_frame_rate("")
